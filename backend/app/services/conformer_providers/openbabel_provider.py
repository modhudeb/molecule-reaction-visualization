"""Open Babel 3D conformer generator provider.

Uses local openbabel/pybel Python bindings.
Workflows: OBBuilder 3D construction -> MMFF94 force field geometry cleanup -> UFF fallback.
Docs: https://openbabel.org/docs/3DStructureGen/SingleConformer.html
"""

import datetime
import math
import uuid
from typing import Optional, List
from rdkit import Chem

from app.core.config import settings
from app.schemas.molecular import (
    MolecularStructurePayload,
    StructureProvenance,
    ValidationMetadata,
    AtomRecord,
    BondRecord,
    ConformerRequest,
)
from app.services.chemistry.rdkit_engine import (
    check_atom_clashes,
    is_multi_component_smiles,
)
from app.services.conformer_providers.base import ConformerResult

try:
    from openbabel import openbabel, pybel
    OPENBABEL_INSTALLED = True
    OPENBABEL_VERSION = openbabel.OBReleaseVersion()
    OPENBABEL_HAS_LBFGS = hasattr(openbabel.OBForceField, "LBFGS")
except ImportError:
    OPENBABEL_INSTALLED = False
    OPENBABEL_VERSION = "none"
    OPENBABEL_HAS_LBFGS = False


class OpenBabelConformerProvider:
    name: str = "openbabel"

    async def is_available(self) -> bool:
        return settings.OPENBABEL_ENABLED and OPENBABEL_INSTALLED

    async def can_handle(self, request: ConformerRequest) -> bool:
        if not await self.is_available():
            return False
        if not request.smiles:
            return False
        clean = request.smiles.strip()
        # OpenBabel handles standard covalent SMILES
        return bool(clean and not is_multi_component_smiles(clean))

    async def generate_conformer(self, request: ConformerRequest) -> ConformerResult:
        if not await self.is_available():
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel OBBuilder",
                error="Open Babel is not installed or disabled in settings.",
            )

        smiles = request.smiles.strip() if request.smiles else ""
        if not smiles:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel OBBuilder",
                error="No valid SMILES provided.",
            )

        if is_multi_component_smiles(smiles):
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel",
                error="Multi-component / ionic structure cannot be represented as a single covalent 3D conformer.",
            )

        try:
            mol = pybel.readstring("smi", smiles)
        except Exception as e:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel SMILES reader",
                error=f"Open Babel could not parse SMILES '{smiles}': {e}",
            )

        if mol.OBMol.NumAtoms() == 0:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel SMILES reader",
                error=f"Open Babel parsed an empty molecule for SMILES '{smiles}'.",
            )

        if len(mol.OBMol.Separate()) > 1:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel",
                error="Multi-component / ionic structure cannot be represented as a single covalent 3D conformer.",
            )

        # Always add explicit hydrogens before 3D building & force-field optimization
        mol.addh()

        ob_mol = mol.OBMol
        builder = openbabel.OBBuilder()
        if not builder.Build(ob_mol):
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel OBBuilder",
                error="Open Babel OBBuilder failed to build initial 3D coordinates.",
            )

        # Step 1: Run force-field optimization only when request.optimize is True
        requested_ff = settings.OPENBABEL_FORCEFIELD.lower()
        ff_candidates = [requested_ff]
        if requested_ff != "uff":
            ff_candidates.append("uff")

        steps = settings.OPENBABEL_STEPS
        optimizer_used = "L-BFGS" if OPENBABEL_HAS_LBFGS else "Conjugate Gradient"
        forcefield_used: Optional[str] = None
        optimization_status = "unoptimized"
        warnings: List[str] = []

        if request.optimize:
            for ff_name in ff_candidates:
                try:
                    ff = openbabel.OBForceField.FindForceField(ff_name)
                    if ff is None or not ff.Setup(ob_mol):
                        continue
                    e_before = float(ff.Energy()) if math.isfinite(float(ff.Energy())) else None
                    if OPENBABEL_HAS_LBFGS:
                        ff.LBFGS(steps)
                    else:
                        ff.ConjugateGradients(steps)
                    if not ff.GetCoordinates(ob_mol):
                        continue
                    e_after = float(ff.Energy()) if math.isfinite(float(ff.Energy())) else None
                    forcefield_used = ff_name
                    if e_before is not None and e_after is not None and e_after <= e_before:
                        optimization_status = "locally_optimized"
                    else:
                        optimization_status = "optimization_attempted"
                        warnings.append(
                            f"Open Babel {ff_name.upper()} optimization finished without confirming energy reduction."
                        )
                    break
                except Exception:
                    continue

            if forcefield_used is None:
                tried = ", ".join(name.upper() for name in ff_candidates)
                return ConformerResult(
                    success=False,
                    provider=self.name,
                    method="Open Babel OBBuilder + Force Field",
                    error=f"Open Babel force field setup/optimization failed for: {tried}.",
                )

        # Convert to SDF and parse through RDKit for unified atom/bond schema
        try:
            # Respect request.addHs: if False, strip explicit hydrogens from SDF
            if not request.addHs:
                try:
                    mol.removeh()
                except Exception:
                    pass
            sdf_str = mol.write("sdf")
            rdmol = Chem.MolFromMolBlock(sdf_str, removeHs=False)
            if rdmol is None or rdmol.GetNumConformers() == 0:
                return ConformerResult(
                    success=False,
                    provider=self.name,
                    method="Open Babel SDF conversion",
                    error="Failed to convert Open Babel 3D output to validated conformer.",
                )

            conf = rdmol.GetConformer()
            num_atoms = rdmol.GetNumAtoms()
            atoms: List[AtomRecord] = []
            xs, ys, zs = [], [], []

            for i in range(num_atoms):
                pos = conf.GetAtomPosition(i)
                if not (math.isfinite(pos.x) and math.isfinite(pos.y) and math.isfinite(pos.z)):
                    return ConformerResult(
                        success=False,
                        provider=self.name,
                        method="Open Babel",
                        error="Non-finite coordinates encountered in Open Babel conformer.",
                    )
                xs.append(pos.x)
                ys.append(pos.y)
                zs.append(pos.z)
                atom = rdmol.GetAtomWithIdx(i)
                atoms.append(
                    AtomRecord(
                        atomId=f"a{i + 1}",
                        element=atom.GetSymbol(),
                        x=round(pos.x, 4),
                        y=round(pos.y, 4),
                        z=round(pos.z, 4),
                        formalCharge=atom.GetFormalCharge(),
                        isotope=atom.GetIsotope(),
                        aromatic=atom.GetIsAromatic(),
                    )
                )

            # Center coordinates
            cx = sum(xs) / num_atoms if num_atoms > 0 else 0.0
            cy = sum(ys) / num_atoms if num_atoms > 0 else 0.0
            cz = sum(zs) / num_atoms if num_atoms > 0 else 0.0
            for a in atoms:
                a.x = round(a.x - cx, 4)
                a.y = round(a.y - cy, 4)
                a.z = round(a.z - cz, 4)

            # Reject disconnected ionic salts & severe atomic overlaps
            num_frags = len(Chem.GetMolFrags(rdmol))
            clash_err = check_atom_clashes(atoms, min_dist=0.5)
            if clash_err:
                return ConformerResult(
                    success=False,
                    provider=self.name,
                    method="Open Babel",
                    error=f"Open Babel conformer failed geometry validation: {clash_err}",
                )
            if num_frags > 1:
                return ConformerResult(
                    success=False,
                    provider=self.name,
                    method="Open Babel",
                    error="Multi-component / ionic structure cannot be represented as a single covalent 3D conformer.",
                )

            try:
                Chem.AssignStereochemistryFrom3D(rdmol, replaceExistingTags=True)
                stereo_checked = True
            except Exception:
                stereo_checked = False

            bonds: List[BondRecord] = []
            for b in rdmol.GetBonds():
                b_type = b.GetBondType()
                order = 1.0
                if b_type == Chem.BondType.DOUBLE:
                    order = 2.0
                elif b_type == Chem.BondType.TRIPLE:
                    order = 3.0
                elif b_type == Chem.BondType.AROMATIC:
                    order = 1.5
                st = b.GetStereo()
                stereo_label = "E" if st == Chem.BondStereo.STEREOE else ("Z" if st == Chem.BondStereo.STEREOZ else None)
                bonds.append(
                    BondRecord(
                        bondId=f"b{b.GetBeginAtomIdx() + 1}-{b.GetEndAtomIdx() + 1}",
                        atomId1=f"a{b.GetBeginAtomIdx() + 1}",
                        atomId2=f"a{b.GetEndAtomIdx() + 1}",
                        order=order,
                        aromatic=b.GetIsAromatic(),
                        stereo=stereo_label,
                    )
                )

            clean_rdmol = Chem.RemoveHs(rdmol) if not request.addHs else rdmol
            canonical_smiles = Chem.MolToSmiles(clean_rdmol, canonical=True)

            if forcefield_used:
                method_used = f"Open Babel OBBuilder + {forcefield_used.upper()} {optimizer_used}"
                ff_label = forcefield_used.upper()
                geom_status = "locally_generated_conformer"
                limitation_line = f"Generated locally using Open Babel {ff_label}."
            else:
                method_used = "Open Babel OBBuilder (unoptimized initial geometry)"
                ff_label = "none"
                geom_status = "unoptimized_initial_geometry"
                limitation_line = "Optimization disabled; coordinates are raw OBBuilder geometry."

            payload = MolecularStructurePayload(
                structureId=f"struct-obabel-{uuid.uuid4().hex[:8]}",
                format="sdf",
                atoms=atoms,
                bonds=bonds,
                content=sdf_str,
                canonicalSmiles=canonical_smiles,
                formula=Chem.rdMolDescriptors.CalcMolFormula(clean_rdmol),
                molecularWeight=round(Chem.Descriptors.MolWt(clean_rdmol), 3),
                charge=Chem.GetFormalCharge(rdmol),
                coordinateUnits="angstrom",
                provenance=StructureProvenance(
                    source="openbabel",
                    software=f"Open Babel {OPENBABEL_VERSION}",
                    force_field=ff_label,
                    toolVersion=OPENBABEL_VERSION,
                    createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    method=method_used,
                    optimization_status=optimization_status,
                    geometry_status=geom_status,
                ),
                validation=ValidationMetadata(
                    identity_resolved=True,
                    coordinates_finite=True,
                    stereochemistry_checked=stereo_checked,
                    warnings=warnings,
                ),
                limitations=[
                    limitation_line,
                    "Does not guarantee global minimum energy conformation.",
                ],
            )

            return ConformerResult(
                success=True,
                structure=payload,
                provider=self.name,
                method=method_used,
                force_field=ff_label,
                optimization_status=optimization_status,
            )
        except Exception as e:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel",
                error=f"Error extracting Open Babel conformer: {e}",
            )

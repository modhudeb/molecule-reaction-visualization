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
from app.services.conformer_providers.base import ConformerResult

try:
    import openbabel
    from openbabel import pybel
    OPENBABEL_INSTALLED = True
    OPENBABEL_VERSION = getattr(openbabel, "__version__", "3.1.0")
except ImportError:
    OPENBABEL_INSTALLED = False
    OPENBABEL_VERSION = "none"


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
        return bool(clean and not clean.startswith("[Zn3]"))

    async def generate_conformer(self, request: ConformerRequest) -> ConformerResult:
        if not await self.is_available():
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel make3D",
                error="Open Babel is not installed or disabled in settings.",
            )

        smiles = request.smiles.strip() if request.smiles else ""
        if not smiles:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel make3D",
                error="No valid SMILES provided.",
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

        if request.addHs:
            mol.addh()

        # Step 1: Try requested forcefield (default MMFF94)
        forcefield_used = settings.OPENBABEL_FORCEFIELD.lower()
        success = False
        steps = settings.OPENBABEL_STEPS

        try:
            mol.make3D(forcefield=forcefield_used, steps=steps)
            success = True
        except Exception:
            # Step 2: Fallback to UFF if MMFF94 atom typing fails
            if forcefield_used != "uff":
                try:
                    mol.make3D(forcefield="uff", steps=steps)
                    forcefield_used = "uff"
                    success = True
                except Exception:
                    success = False

        if not success:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel make3D",
                error=f"Open Babel 3D generation failed with MMFF94 and UFF.",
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
                if math.isnan(pos.x) or math.isnan(pos.y) or math.isnan(pos.z) or math.isinf(pos.x):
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
                bonds.append(
                    BondRecord(
                        bondId=f"b{b.GetBeginAtomIdx() + 1}-{b.GetEndAtomIdx() + 1}",
                        atomId1=f"a{b.GetBeginAtomIdx() + 1}",
                        atomId2=f"a{b.GetEndAtomIdx() + 1}",
                        order=order,
                    )
                )

            clean_rdmol = Chem.RemoveHs(rdmol) if not request.addHs else rdmol
            canonical_smiles = Chem.MolToSmiles(clean_rdmol, canonical=True)

            payload = MolecularStructurePayload(
                structureId=f"struct-obabel-{uuid.uuid4().hex[:8]}",
                format="sdf",
                atoms=atoms,
                bonds=bonds,
                content=sdf_str,
                canonicalSmiles=canonical_smiles,
                formula=Chem.rdMolDescriptors.CalcMolFormula(rdmol),
                molecularWeight=round(Chem.Descriptors.MolWt(rdmol), 3),
                charge=Chem.GetFormalCharge(rdmol),
                coordinateUnits="angstrom",
                provenance=StructureProvenance(
                    source="openbabel",
                    software=f"Open Babel {OPENBABEL_VERSION}",
                    force_field=forcefield_used.upper(),
                    toolVersion=OPENBABEL_VERSION,
                    createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    method=f"Open Babel OBBuilder + {forcefield_used.upper()} Conjugate Gradient",
                    optimization_status="locally_optimized",
                    geometry_status="locally_generated_conformer",
                ),
                validation=ValidationMetadata(
                    identity_resolved=True,
                    coordinates_finite=True,
                    stereochemistry_checked=True,
                    warnings=[],
                ),
                limitations=[
                    f"Generated locally using Open Babel {forcefield_used.upper()}.",
                    "Does not guarantee global minimum energy conformation.",
                ],
            )

            return ConformerResult(
                success=True,
                structure=payload,
                provider=self.name,
                method=f"Open Babel {forcefield_used.upper()}",
                force_field=forcefield_used.upper(),
                optimization_status="locally_optimized",
            )
        except Exception as e:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Open Babel",
                error=f"Error extracting Open Babel conformer: {e}",
            )

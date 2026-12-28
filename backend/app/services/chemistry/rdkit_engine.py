"""Chemistry operations using RDKit with fallback support."""

import datetime
import math
import uuid
from typing import Optional, Tuple, List, Dict, Any

import rdkit
from rdkit import Chem
from rdkit.Chem import AllChem, Descriptors, rdMolDescriptors, rdDepictor
from rdkit.Chem.Draw import rdMolDraw2D

RDKIT_VERSION = getattr(rdkit, "__version__", "unknown")

# Enable Schrödinger's CoordGen algorithm for publication-grade 2D layouts
try:
    rdDepictor.SetPreferCoordGen(True)
except Exception:
    pass

from app.schemas.molecular import (
    AtomRecord,
    BondRecord,
    MolecularStructurePayload,
    StructureProvenance,
    ValidateResponse,
    ValidationMetadata,
)


def validate_and_parse_smiles(smiles: str) -> ValidateResponse:
    """Parse and validate a SMILES string."""
    clean_smiles = smiles.strip()
    if not clean_smiles:
        return ValidateResponse(
            valid=False,
            errorMessage="Please provide a non-empty chemical SMILES string.",
        )

    mol = Chem.MolFromSmiles(clean_smiles)
    if mol is None:
        return ValidateResponse(
            valid=False,
            errorMessage=f"Could not parse '{clean_smiles}'. Ensure valid chemical syntax (e.g. CCO, c1ccccc1, CC(=O)O).",
        )

    try:
        Chem.SanitizeMol(mol)
        can_smiles = Chem.MolToSmiles(mol, canonical=True)
        formula = rdMolDescriptors.CalcMolFormula(mol)
        mw = round(Descriptors.MolWt(mol), 3)
        heavy_atoms = mol.GetNumHeavyAtoms()

        return ValidateResponse(
            valid=True,
            canonicalSmiles=can_smiles,
            formula=formula,
            molecularWeight=mw,
            heavyAtomCount=heavy_atoms,
        )
    except Exception as exc:
        return ValidateResponse(
            valid=False,
            errorMessage=f"Chemical validation failed: {str(exc)}",
        )


def check_atom_clashes(atoms: List[AtomRecord], min_dist: float = 0.5) -> Optional[str]:
    """Return an error reason if any atoms have non-finite coordinates or overlap closer than min_dist (Å)."""
    n = len(atoms)
    min_dist_sq = min_dist * min_dist
    for i in range(n):
        a = atoms[i]
        if not (math.isfinite(a.x) and math.isfinite(a.y) and math.isfinite(a.z)):
            return f"Non-finite coordinates on atom {a.element}{i + 1}."
        for j in range(i + 1, n):
            b = atoms[j]
            dx = a.x - b.x
            dy = a.y - b.y
            dz = a.z - b.z
            if dx * dx + dy * dy + dz * dz < min_dist_sq:
                dist = math.sqrt(dx * dx + dy * dy + dz * dz)
                return f"Severe atomic overlap ({a.element}{i + 1}–{b.element}{j + 1}: {dist:.2f} Å)."
    return None


def is_multi_component_smiles(smiles: str) -> bool:
    """Return True when a SMILES string represents multiple disconnected fragments (e.g. ionic salt or mixture)."""
    try:
        mol = Chem.MolFromSmiles(smiles.strip())
        if mol is None:
            return False
        return len(Chem.GetMolFrags(mol)) > 1
    except Exception:
        return False


def generate_3d_structure_from_smiles(
    smiles: str,
    add_hs: bool = False,
    optimize: bool = True,
    seed: int = 42,
    structure_id: Optional[str] = None,
) -> MolecularStructurePayload:
    """Generate a validated, clash-free 3D conformer and atom/bond records from SMILES."""
    clean_smiles = smiles.strip()
    mol = Chem.MolFromSmiles(clean_smiles)
    if mol is None:
        raise ValueError(f"Invalid SMILES string: '{clean_smiles}'")

    Chem.SanitizeMol(mol)
    num_frags = len(Chem.GetMolFrags(mol))
    if num_frags > 1:
        raise ValueError(
            "Multi-component / ionic structure cannot be represented as a single covalent 3D conformer."
        )

    warnings: List[str] = []
    if add_hs:
        mol = Chem.AddHs(mol)
    else:
        warnings.append(
            "Generated without explicit hydrogens (addHs=False); explicit hydrogens are recommended for ETKDGv3 and force-field optimization."
        )

    # Conformer embedding parameters using ETKDGv3
    embed_method = "RDKit ETKDGv3"
    params = AllChem.ETKDGv3()
    params.randomSeed = seed
    params.clearConfs = True
    params.enforceChirality = True

    embed_result = AllChem.EmbedMolecule(mol, params)
    if embed_result < 0:
        # Retry once with a fresh ETKDGv3 instance using random coordinates
        retry_params = AllChem.ETKDGv3()
        retry_params.randomSeed = seed
        retry_params.clearConfs = True
        retry_params.enforceChirality = True
        retry_params.useRandomCoords = True
        embed_result = AllChem.EmbedMolecule(mol, retry_params)
        embed_method = "RDKit ETKDGv3 (useRandomCoords)"
        warnings.append(
            "Standard ETKDGv3 embedding failed; retried with useRandomCoords=True."
        )

    if embed_result < 0 or mol.GetNumConformers() == 0:
        raise ValueError(f"RDKit 3D embedding failed for '{clean_smiles}'.")

    conf_id = embed_result
    force_field = "none"
    optimization_status = "unoptimized"

    if optimize:
        optimization_status = "failed"
        has_mmff = False
        try:
            has_mmff = AllChem.MMFFHasAllMoleculeParams(mol)
            if has_mmff:
                props = AllChem.MMFFGetMoleculeProperties(mol, mmffVariant="MMFF94")
                if props is not None:
                    rc = AllChem.MMFFOptimizeMolecule(
                        mol, maxIters=500, mmffVariant="MMFF94", confId=conf_id
                    )
                    if rc == 0:
                        force_field = "MMFF94"
                        optimization_status = "converged"
                    elif rc == 1:
                        force_field = "MMFF94"
                        optimization_status = "unconverged"
                        warnings.append(
                            "MMFF94 optimization did not converge within 500 iterations."
                        )
                    else:
                        warnings.append(
                            f"MMFF94 optimization returned status code {rc}; force-field setup failed."
                        )
                else:
                    warnings.append(
                        "MMFF94 force-field properties could not be initialized for this molecule."
                    )
        except Exception as exc:
            warnings.append(f"MMFF94 optimization failed: {exc}")

        if force_field == "none":
            try:
                has_uff = AllChem.UFFHasAllMoleculeParams(mol)
                if has_uff:
                    rc = AllChem.UFFOptimizeMolecule(mol, maxIters=500, confId=conf_id)
                    if rc == 0:
                        force_field = "UFF"
                        optimization_status = "converged"
                    elif rc == 1:
                        force_field = "UFF"
                        optimization_status = "unconverged"
                        warnings.append(
                            "UFF optimization did not converge within 500 iterations."
                        )
                    else:
                        warnings.append(
                            f"UFF optimization returned status code {rc}."
                        )
                elif not has_mmff:
                    warnings.append(
                        "Neither MMFF94 nor UFF parameters are available for this molecule; keeping unoptimized conformer."
                    )
            except Exception as exc:
                warnings.append(f"UFF optimization failed: {exc}")

    conf = mol.GetConformer(conf_id)

    # Center coordinates at centroid
    atoms: List[AtomRecord] = []
    bonds: List[BondRecord] = []

    num_atoms = mol.GetNumAtoms()
    xs = [conf.GetAtomPosition(i).x for i in range(num_atoms)]
    ys = [conf.GetAtomPosition(i).y for i in range(num_atoms)]
    zs = [conf.GetAtomPosition(i).z for i in range(num_atoms)]

    if not all(math.isfinite(v) for v in xs + ys + zs):
        raise ValueError(f"RDKit produced non-finite 3D coordinates for '{clean_smiles}'.")

    cx = sum(xs) / num_atoms if num_atoms > 0 else 0.0
    cy = sum(ys) / num_atoms if num_atoms > 0 else 0.0
    cz = sum(zs) / num_atoms if num_atoms > 0 else 0.0

    for i in range(num_atoms):
        atom = mol.GetAtomWithIdx(i)
        pos = conf.GetAtomPosition(i)
        atoms.append(
            AtomRecord(
                atomId=f"a{i + 1}",
                element=atom.GetSymbol(),
                x=round(pos.x - cx, 4),
                y=round(pos.y - cy, 4),
                z=round(pos.z - cz, 4),
                formalCharge=atom.GetFormalCharge(),
                isotope=atom.GetIsotope(),
                aromatic=atom.GetIsAromatic(),
                mapNumber=atom.GetAtomMapNum() if atom.GetAtomMapNum() > 0 else None,
            )
        )

    # Reject clashing / overlapping conformers
    clash_err = check_atom_clashes(atoms, min_dist=0.5)
    if clash_err:
        raise ValueError(f"Generated 3D conformer failed geometry check: {clash_err}")

    # Extract bonds (with stereo after AssignStereochemistryFrom3D)
    try:
        Chem.AssignStereochemistryFrom3D(mol, confId=conf_id, replaceExistingTags=True)
        stereo_checked = True
    except Exception:
        stereo_checked = False

    for bond in mol.GetBonds():
        b_type = bond.GetBondType()
        order = 1.0
        if b_type == Chem.BondType.DOUBLE:
            order = 2.0
        elif b_type == Chem.BondType.TRIPLE:
            order = 3.0
        elif b_type == Chem.BondType.AROMATIC:
            order = 1.5
        st = bond.GetStereo()
        stereo_label = None
        if st == Chem.BondStereo.STEREOE:
            stereo_label = "E"
        elif st == Chem.BondStereo.STEREOZ:
            stereo_label = "Z"

        bonds.append(
            BondRecord(
                bondId=f"b{bond.GetBeginAtomIdx() + 1}-{bond.GetEndAtomIdx() + 1}",
                atomId1=f"a{bond.GetBeginAtomIdx() + 1}",
                atomId2=f"a{bond.GetEndAtomIdx() + 1}",
                order=order,
                aromatic=bond.GetIsAromatic(),
                stereo=stereo_label,
            )
        )

    clean_for_smiles = Chem.RemoveHs(mol) if mol.GetNumAtoms() > 1 and not all(a.GetAtomicNum() == 1 for a in mol.GetAtoms()) else mol
    can_smiles = Chem.MolToSmiles(clean_for_smiles, canonical=True)
    formula = rdMolDescriptors.CalcMolFormula(clean_for_smiles)
    mw = round(Descriptors.MolWt(clean_for_smiles), 3)

    # Generate SDF block
    sdf_content = Chem.MolToMolBlock(mol)

    # Generate 2D depiction SVG
    svg2d_content = None
    try:
        svg2d_content = generate_2d_depiction_svg(can_smiles)
    except Exception:
        pass

    method = f"{embed_method} + {force_field}" if force_field != "none" else embed_method
    geometry_status = (
        "locally_generated_conformer"
        if optimization_status in ("converged", "unconverged")
        else "unoptimized_initial_geometry"
    )

    return MolecularStructurePayload(
        structureId=structure_id or f"struct-{uuid.uuid4().hex[:8]}",
        format="json-atoms-bonds",
        atoms=atoms,
        bonds=bonds,
        content=sdf_content,
        canonicalSmiles=can_smiles,
        formula=formula,
        charge=Chem.GetFormalCharge(mol),
        molecularWeight=mw,
        coordinateUnits="angstrom",
        is2dOnly=False,
        svg2d=svg2d_content,
        provenance=StructureProvenance(
            source="rdkit",
            toolVersion=RDKIT_VERSION,
            createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            method=method,
            force_field=force_field,
            optimization_status=optimization_status,
            geometry_status=geometry_status,
        ),
        validation=ValidationMetadata(
            identity_resolved=True,
            coordinates_finite=True,
            stereochemistry_checked=stereo_checked,
            warnings=warnings,
        ),
    )


def generate_2d_depiction_svg(
    smiles: Optional[str] = None,
    mol: Optional[Chem.Mol] = None,
    mol_block: Optional[str] = None,
    width: int = 400,
    height: int = 320,
) -> str:
    """Generate standard, high-quality, theme-adaptive 2D chemical structural diagram SVG using RDKit CoordGen."""
    target: Optional[Chem.Mol] = None
    if mol is not None:
        target = Chem.Mol(mol)
    elif mol_block:
        target = Chem.MolFromMolBlock(mol_block, removeHs=True)
        if target is None:
            target = Chem.MolFromMolBlock(mol_block, removeHs=False)
    elif smiles:
        clean_smiles = smiles.strip()
        if clean_smiles:
            target = Chem.MolFromSmiles(clean_smiles)

    if target is None:
        return ""

    # Strip explicit hydrogens for clean skeletal 2D diagrams (keep pure H2 / H atoms)
    if target.GetNumAtoms() > 1 and not all(a.GetAtomicNum() == 1 for a in target.GetAtoms()):
        try:
            target = Chem.RemoveHs(target, implicitOnly=False)
        except Exception:
            pass

    try:
        Chem.SanitizeMol(target)
    except Exception:
        pass

    # Ensure 2D coordinates exist and are generated via CoordGen
    try:
        rdDepictor.Compute2DCoords(target)
    except Exception:
        pass

    # Standard preparation for drawing: stereochemistry wedges, chiral annotations, kekulization
    try:
        rdMolDraw2D.PrepareMolForDrawing(target, kekulize=True)
    except Exception:
        try:
            rdMolDraw2D.PrepareMolForDrawing(target, kekulize=False)
        except Exception:
            pass

    drawer = rdMolDraw2D.MolDraw2DSVG(width, height)
    opts = drawer.drawOptions()
    opts.clearBackground = False
    opts.bondLineWidth = 2.0
    # Prevent small molecules from blowing up to extreme zoom
    opts.fixedBondLength = 32.0
    # Provide comfortable breathing margins
    opts.padding = 0.15
    # Constrain font sizes for crisp proportionality
    opts.maxFontSize = 22
    opts.minFontSize = 11
    opts.addStereoAnnotation = True
    opts.prepareMolsBeforeDrawing = False

    drawer.DrawMolecule(target)
    drawer.FinishDrawing()
    raw_svg = drawer.GetDrawingText()

    # Post-process for theme adaptation and crisp responsive rendering
    import re

    # Remove XML processing instruction
    svg = re.sub(r"<\?xml.*?\?>", "", raw_svg, flags=re.DOTALL).strip()
    # Strip any opaque white background rect if drawn
    svg = re.sub(r"<rect style=['\"]opacity:1\.0;fill:#FFFFFF;.*?<\/rect>", "", svg, flags=re.DOTALL)
    # Convert pure black strokes and fills (both XML attributes and CSS style declarations) to currentColor
    svg = re.sub(r"stroke:#000000\b", "stroke:currentColor", svg)
    svg = re.sub(r"stroke:#000\b", "stroke:currentColor", svg)
    svg = re.sub(r"fill:#000000\b", "fill:currentColor", svg)
    svg = re.sub(r"fill:#000\b", "fill:currentColor", svg)
    svg = re.sub(r"fill=[\x27\"]#000000[\x27\"]", 'fill="currentColor"', svg)
    svg = re.sub(r"fill=[\x27\"]#000[\x27\"]", 'fill="currentColor"', svg)
    # Responsive sizing
    svg = re.sub(r"width=[\x27\"][0-9]+px[\x27\"]", 'width="100%"', svg)
    svg = re.sub(r"height=[\x27\"][0-9]+px[\x27\"]", 'height="100%"', svg)
    if "preserveAspectRatio" not in svg:
        svg = svg.replace("<svg ", '<svg preserveAspectRatio="xMidYMid meet" ', 1)

    return svg


def generate_2d_structure_from_smiles(
    smiles: str,
    structure_id: Optional[str] = None,
) -> MolecularStructurePayload:
    """Generate a validated 2D chemical structural representation when 3D conformer generation fails."""
    clean_smiles = smiles.strip()
    mol = Chem.MolFromSmiles(clean_smiles)
    if mol is None:
        raise ValueError(f"Invalid SMILES string: '{clean_smiles}'")

    Chem.SanitizeMol(mol)
    AllChem.Compute2DCoords(mol)

    conf = mol.GetConformer()
    num_atoms = mol.GetNumAtoms()
    atoms: List[AtomRecord] = []
    bonds: List[BondRecord] = []

    for i in range(num_atoms):
        atom = mol.GetAtomWithIdx(i)
        pos = conf.GetAtomPosition(i)
        atoms.append(
            AtomRecord(
                atomId=f"a{i + 1}",
                element=atom.GetSymbol(),
                x=round(pos.x, 4),
                y=round(pos.y, 4),
                z=0.0,
                formalCharge=atom.GetFormalCharge(),
                isotope=atom.GetIsotope(),
                aromatic=atom.GetIsAromatic(),
                mapNumber=atom.GetAtomMapNum() if atom.GetAtomMapNum() > 0 else None,
            )
        )

    for bond in mol.GetBonds():
        b_type = bond.GetBondType()
        order = 1.0
        if b_type == Chem.BondType.DOUBLE:
            order = 2.0
        elif b_type == Chem.BondType.TRIPLE:
            order = 3.0
        elif b_type == Chem.BondType.AROMATIC:
            order = 1.5

        bonds.append(
            BondRecord(
                bondId=f"b{bond.GetBeginAtomIdx() + 1}-{bond.GetEndAtomIdx() + 1}",
                atomId1=f"a{bond.GetBeginAtomIdx() + 1}",
                atomId2=f"a{bond.GetEndAtomIdx() + 1}",
                order=order,
                aromatic=bond.GetIsAromatic(),
            )
        )

    can_smiles = Chem.MolToSmiles(mol, canonical=True)
    formula = rdMolDescriptors.CalcMolFormula(mol)
    mw = round(Descriptors.MolWt(mol), 3)

    svg = generate_2d_depiction_svg(can_smiles)

    from app.schemas.molecular import ValidationMetadata

    return MolecularStructurePayload(
        structureId=structure_id or f"struct-2d-{uuid.uuid4().hex[:8]}",
        format="json-atoms-bonds",
        atoms=atoms,
        bonds=bonds,
        content=Chem.MolToMolBlock(mol),
        canonicalSmiles=can_smiles,
        formula=formula,
        charge=Chem.GetFormalCharge(mol),
        molecularWeight=mw,
        coordinateUnits="angstrom",
        is2dOnly=True,
        svg2d=svg,
        provenance=StructureProvenance(
            source="rdkit",
            toolVersion=RDKIT_VERSION,
            createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            method="RDKit 2D Depiction",
            geometry_status="2d_depicted",
        ),
        validation=ValidationMetadata(
            identity_resolved=True,
            coordinates_finite=True,
            stereochemistry_checked=True,
            warnings=["3D structure unavailable — displaying 2D chemical structure."],
        ),
        limitations=["3D coordinates could not be computed for this chemical; displaying 2D chemical structure."],
    )


def parse_uploaded_mol_or_sdf(
    raw_bytes: bytes,
    filename: Optional[str] = None,
) -> MolecularStructurePayload:
    """Parse an uploaded MOL or SDF file while preserving its coordinates, atoms, bonds, and metadata."""
    if not raw_bytes:
        raise ValueError("Uploaded file is empty.")

    warnings: List[str] = []
    limitations: List[str] = []

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")
        warnings.append("File was not valid UTF-8; decoded using latin-1 fallback.")

    # Normalize line endings without stripping leading whitespace/blank lines (V2000 line 1 is significant)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise ValueError("Uploaded file contains no molecular data.")

    has_sdf_delim = "$$$$" in text
    is_sdf = has_sdf_delim or bool(filename and filename.lower().endswith(".sdf"))

    mol: Optional[Chem.Mol] = None
    record_text = text
    total_records = 1
    skipped_leading = 0
    used_non_strict = False

    for strict in (True, False):
        try:
            if has_sdf_delim:
                suppl = Chem.SDMolSupplier()
                suppl.SetData(text, sanitize=True, removeHs=False, strictParsing=strict)
                count = len(suppl)
                found_mol: Optional[Chem.Mol] = None
                found_text = text
                found_idx = 0
                for idx in range(count):
                    candidate = suppl[idx]
                    if candidate is not None:
                        found_mol = candidate
                        found_text = suppl.GetItemText(idx)
                        found_idx = idx
                        break
                if found_mol is not None:
                    mol = found_mol
                    record_text = found_text
                    total_records = count
                    skipped_leading = found_idx
                    used_non_strict = not strict
                    break
            else:
                candidate = Chem.MolFromMolBlock(
                    text, sanitize=True, removeHs=False, strictParsing=strict
                )
                if candidate is not None:
                    mol = candidate
                    record_text = text
                    used_non_strict = not strict
                    break
        except Exception:
            mol = None

    if mol is None:
        raise ValueError("Could not parse MOL/SDF block.")

    if used_non_strict:
        warnings.append("Parsed using relaxed parser (strictParsing=False) after strict parsing failed.")

    if has_sdf_delim:
        if skipped_leading > 0:
            warnings.append(
                f"Skipped {skipped_leading} unreadable leading SDF record(s) before the first valid structure."
            )
        if total_records > 1:
            warnings.append(
                f"SDF contains {total_records} records; imported record #{skipped_leading + 1} only."
            )

    num_atoms = mol.GetNumAtoms()
    if num_atoms == 0:
        raise ValueError("Parsed MOL/SDF contains no atoms.")

    if mol.GetNumConformers() == 0:
        raise ValueError("Parsed MOL/SDF contains no conformer coordinates.")

    conf = mol.GetConformer()
    xs = [conf.GetAtomPosition(i).x for i in range(num_atoms)]
    ys = [conf.GetAtomPosition(i).y for i in range(num_atoms)]
    zs = [conf.GetAtomPosition(i).z for i in range(num_atoms)]

    if not all(math.isfinite(v) for v in xs + ys + zs):
        raise ValueError("Uploaded MOL/SDF contains non-finite atom coordinates.")

    if num_atoms > 1:
        span_x = max(xs) - min(xs)
        span_y = max(ys) - min(ys)
        span_z = max(zs) - min(zs)
        if max(span_x, span_y, span_z) < 1e-6:
            raise ValueError(
                "Uploaded MOL/SDF has collapsed/degenerate coordinates for a multi-atom structure."
            )

    has_nonzero_z = any(abs(z) > 1e-6 for z in zs)
    is_3d = bool(conf.Is3D())

    if not is_3d:
        warnings.append(
            "Uploaded file contains 2D coordinates; 2D coordinates were preserved without generating synthetic 3D geometry."
        )
        limitations.append(
            "2D coordinates from the uploaded file were preserved verbatim (no 3D conformer generated)."
        )
    elif not has_nonzero_z and num_atoms > 3:
        warnings.append(
            "Uploaded structure is marked 3D but all atoms have z ≈ 0; verify whether coordinates are genuinely 3D."
        )

    stereo_checked = True
    try:
        if is_3d and has_nonzero_z:
            Chem.AssignStereochemistryFrom3D(
                mol, confId=conf.GetId(), replaceExistingTags=False
            )
        else:
            Chem.AssignStereochemistry(mol, cleanIt=True, force=False)
    except Exception:
        stereo_checked = False
        warnings.append("Stereochemistry assignment could not be completed for the uploaded structure.")

    cx = sum(xs) / num_atoms
    cy = sum(ys) / num_atoms
    cz = sum(zs) / num_atoms

    atoms: List[AtomRecord] = []
    for i in range(num_atoms):
        atom = mol.GetAtomWithIdx(i)
        map_num = atom.GetAtomMapNum()
        atoms.append(
            AtomRecord(
                atomId=f"a{i + 1}",
                element=atom.GetSymbol(),
                x=round(xs[i] - cx, 4),
                y=round(ys[i] - cy, 4),
                z=round(zs[i] - cz, 4) if is_3d else 0.0,
                formalCharge=atom.GetFormalCharge(),
                isotope=atom.GetIsotope(),
                aromatic=atom.GetIsAromatic(),
                mapNumber=map_num if map_num > 0 else None,
            )
        )

    clash_err = check_atom_clashes(atoms, min_dist=0.5)
    if clash_err:
        warnings.append(clash_err)

    bond_order_map = {
        Chem.BondType.SINGLE: 1.0,
        Chem.BondType.DOUBLE: 2.0,
        Chem.BondType.TRIPLE: 3.0,
        Chem.BondType.AROMATIC: 1.5,
        Chem.BondType.QUADRUPLE: 4.0,
    }

    bonds: List[BondRecord] = []
    for bond in mol.GetBonds():
        b_type = bond.GetBondType()
        order = bond_order_map.get(b_type)
        if order is None:
            try:
                order = float(bond.GetBondTypeAsDouble())
            except Exception:
                order = 1.0
        stereo_val = bond.GetStereo()
        stereo_str = str(stereo_val) if stereo_val != Chem.BondStereo.STEREONONE else None
        bonds.append(
            BondRecord(
                bondId=f"b{bond.GetBeginAtomIdx() + 1}-{bond.GetEndAtomIdx() + 1}",
                atomId1=f"a{bond.GetBeginAtomIdx() + 1}",
                atomId2=f"a{bond.GetEndAtomIdx() + 1}",
                order=order,
                aromatic=bond.GetIsAromatic(),
                stereo=stereo_str,
            )
        )

    can_smiles = Chem.MolToSmiles(mol, canonical=True, isomericSmiles=True)
    formula = rdMolDescriptors.CalcMolFormula(mol)
    mw = round(Descriptors.MolWt(mol), 3)

    svg2d_content: Optional[str] = None
    try:
        svg2d_content = generate_2d_depiction_svg(mol=mol)
    except Exception:
        svg2d_content = None
    if not svg2d_content and can_smiles:
        try:
            svg2d_content = generate_2d_depiction_svg(smiles=can_smiles)
        except Exception:
            svg2d_content = None

    return MolecularStructurePayload(
        structureId=f"struct-upload-{uuid.uuid4().hex[:8]}",
        format="sdf" if is_sdf else "mol",
        atoms=atoms,
        bonds=bonds,
        content=record_text,
        canonicalSmiles=can_smiles,
        formula=formula,
        charge=Chem.GetFormalCharge(mol),
        molecularWeight=mw,
        coordinateUnits="angstrom",
        is2dOnly=not is_3d,
        svg2d=svg2d_content,
        provenance=StructureProvenance(
            source="user_upload",
            toolVersion=RDKIT_VERSION,
            createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            method="Uploaded MOL/SDF coordinates preserved via RDKit",
            optimization_status="not_asserted",
            geometry_status="unoptimized_initial_geometry" if is_3d else "2d_depicted",
            source_record_id=filename or None,
        ),
        validation=ValidationMetadata(
            identity_resolved=True,
            coordinates_finite=True,
            stereochemistry_checked=stereo_checked,
            warnings=warnings,
        ),
        limitations=limitations,
    )


def structure_to_xyz(payload: MolecularStructurePayload) -> str:
    """Format molecular structure as XYZ coordinates text."""
    lines = [str(len(payload.atoms)), f"{payload.formula or 'Molecule'} - Generated by Molecular Reaction Workbench"]
    for atom in payload.atoms:
        lines.append(f"{atom.element:<3} {atom.x:10.4f} {atom.y:10.4f} {atom.z:10.4f}")
    return "\n".join(lines)

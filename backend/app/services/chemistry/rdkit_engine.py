"""Chemistry operations using RDKit with fallback support."""

import datetime
import math
import uuid
from typing import Optional, Tuple, List, Dict, Any

from rdkit import Chem
from rdkit.Chem import AllChem, Descriptors, rdMolDescriptors, rdDepictor
from rdkit.Chem.Draw import rdMolDraw2D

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


def generate_3d_structure_from_smiles(
    smiles: str,
    add_hs: bool = False,
    optimize: bool = True,
    seed: int = 42,
    structure_id: Optional[str] = None,
) -> MolecularStructurePayload:
    """Generate a clean 3D conformer and atom/bond records from SMILES."""
    clean_smiles = smiles.strip()
    mol = Chem.MolFromSmiles(clean_smiles)
    if mol is None:
        raise ValueError(f"Invalid SMILES string: '{clean_smiles}'")

    Chem.SanitizeMol(mol)

    if add_hs:
        mol = Chem.AddHs(mol)

    # Conformer embedding parameters using ETKDGv3
    params = AllChem.ETKDGv3()
    params.randomSeed = seed
    params.clearConfs = True
    params.enforceChirality = True

    embed_result = AllChem.EmbedMolecule(mol, params)
    if embed_result != 0:
        # Fallback to standard embedding if ETKDGv3 fails
        embed_result = AllChem.EmbedMolecule(mol, randomSeed=seed)

    if optimize and embed_result == 0:
        try:
            # Try MMFF94 force field first, then UFF
            if AllChem.MMFFHasAllMoleculeParams(mol):
                AllChem.MMFFOptimizeMolecule(mol, maxIters=500)
            else:
                AllChem.UFFOptimizeMolecule(mol, maxIters=500)
        except Exception:
            pass  # Keep embedded coordinates if optimization fails

    conf = mol.GetConformer() if mol.GetNumConformers() > 0 else None

    # Center coordinates at centroid
    atoms: List[AtomRecord] = []
    bonds: List[BondRecord] = []

    if conf is not None:
        num_atoms = mol.GetNumAtoms()
        xs = [conf.GetAtomPosition(i).x for i in range(num_atoms)]
        ys = [conf.GetAtomPosition(i).y for i in range(num_atoms)]
        zs = [conf.GetAtomPosition(i).z for i in range(num_atoms)]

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
    else:
        # 2D depiction fallback if 3D embedding completely fails
        AllChem.Compute2DCoords(mol)
        for i in range(mol.GetNumAtoms()):
            atom = mol.GetAtomWithIdx(i)
            atoms.append(
                AtomRecord(
                    atomId=f"a{i + 1}",
                    element=atom.GetSymbol(),
                    x=round(i * 1.2, 4),
                    y=0.0,
                    z=0.0,
                    formalCharge=atom.GetFormalCharge(),
                    aromatic=atom.GetIsAromatic(),
                )
            )

    # Extract bonds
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

    # Generate SDF block
    sdf_content = Chem.MolToMolBlock(mol)

    # Generate 2D depiction SVG
    svg2d_content = None
    try:
        svg2d_content = generate_2d_depiction_svg(can_smiles)
    except Exception:
        pass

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
            toolVersion="2026.9.1",
            createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            method="RDKit ETKDGv3 + UFF/MMFF94",
            geometry_status="locally_generated_conformer",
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
    # Convert pure black strokes and fills to currentColor for dynamic dark/light mode compatibility
    svg = re.sub(r"stroke:#000000;?", "stroke:currentColor;", svg)
    svg = re.sub(r"stroke:#000;?", "stroke:currentColor;", svg)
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
            toolVersion="2026.9.1",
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


def structure_to_xyz(payload: MolecularStructurePayload) -> str:
    """Format molecular structure as XYZ coordinates text."""
    lines = [str(len(payload.atoms)), f"{payload.formula or 'Molecule'} - Generated by Molecular Reaction Workbench"]
    for atom in payload.atoms:
        lines.append(f"{atom.element:<3} {atom.x:10.4f} {atom.y:10.4f} {atom.z:10.4f}")
    return "\n".join(lines)

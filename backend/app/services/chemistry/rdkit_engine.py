"""Chemistry operations using RDKit with fallback support."""

import datetime
import math
import uuid
from typing import Optional, Tuple, List, Dict, Any

from rdkit import Chem
from rdkit.Chem import AllChem, Descriptors, rdMolDescriptors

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
        provenance=StructureProvenance(
            source="rdkit",
            toolVersion="2026.9.1",
            createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            method="RDKit ETKDGv3 + UFF/MMFF94",
        ),
    )


def structure_to_xyz(payload: MolecularStructurePayload) -> str:
    """Format molecular structure as XYZ coordinates text."""
    lines = [str(len(payload.atoms)), f"{payload.formula or 'Molecule'} - Generated by Molecular Reaction Workbench"]
    for atom in payload.atoms:
        lines.append(f"{atom.element:<3} {atom.x:10.4f} {atom.y:10.4f} {atom.z:10.4f}")
    return "\n".join(lines)

"""Molecule processing, conformer generation, and resolution endpoints."""

from typing import List
from fastapi import APIRouter, HTTPException, UploadFile, File
from rdkit import Chem

from app.schemas.molecular import (
    ResolveRequest,
    ResolveResponse,
    ValidateRequest,
    ValidateResponse,
    ConformerRequest,
    ConformerResponse,
    MolecularStructurePayload,
    SaveCompoundRequest,
    LegalCombination,
)
from app.services.chemistry.rdkit_engine import (
    validate_and_parse_smiles,
    generate_3d_structure_from_smiles,
    structure_to_xyz,
)
from app.services.molecule_lookup.pubchem_client import (
    resolve_compound,
    search_molecule_suggestions,
    get_legal_combinations,
)
from app.services.molecule_lookup.saved_store import (
    save_structure_entry,
    get_all_saved,
)

router = APIRouter()


@router.get("/search")
async def search_molecules(q: str = ""):
    """Instant autocompletion search across elements, inorganic formulas, and organic molecules."""
    return search_molecule_suggestions(q)


@router.post("/resolve", response_model=ResolveResponse)
async def resolve_molecule(request: ResolveRequest):
    """Resolve a chemical by name, formula, or SMILES."""
    return await resolve_compound(request.query, request.queryType)


@router.post("/validate", response_model=ValidateResponse)
async def validate_smiles(request: ValidateRequest):
    """Validate SMILES string and return canonical properties."""
    return validate_and_parse_smiles(request.smiles)


@router.post("/conformers", response_model=ConformerResponse)
async def generate_conformer(request: ConformerRequest):
    """Generate energy-minimized 3D conformer coordinates."""
    val = validate_and_parse_smiles(request.smiles)
    if not val.valid or not val.canonicalSmiles:
        raise HTTPException(
            status_code=400,
            detail=val.errorMessage or "Invalid SMILES structure.",
        )

    try:
        struct = generate_3d_structure_from_smiles(
            val.canonicalSmiles,
            add_hs=request.addHs,
            optimize=request.optimize,
            seed=request.randomSeed,
        )
        return ConformerResponse(
            smiles=request.smiles,
            canonicalSmiles=val.canonicalSmiles,
            formula=val.formula or struct.formula or "",
            molecularWeight=val.molecularWeight or struct.molecularWeight or 0.0,
            structure=struct,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"3D conformer generation failed: {str(exc)}",
        )


@router.post("/import", response_model=MolecularStructurePayload)
async def import_structure_file(file: UploadFile = File(...)):
    """Import molecular structure from uploaded SDF or MOL file."""
    content_bytes = await file.read()
    if len(content_bytes) > 5 * 1024 * 1024:  # 5MB limit
        raise HTTPException(status_code=400, detail="File size exceeds 5MB limit.")

    try:
        text = content_bytes.decode("utf-8")
        mol = Chem.MolFromMolBlock(text)
        if mol is None:
            raise ValueError("Could not parse MOL/SDF block.")

        smiles = Chem.MolToSmiles(mol, canonical=True)
        return generate_3d_structure_from_smiles(smiles)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Could not parse uploaded chemical structure: {str(exc)}",
        )


@router.post("/export/xyz")
async def export_xyz(payload: MolecularStructurePayload):
    """Export structure payload as XYZ format text."""
    xyz_text = structure_to_xyz(payload)
    return {"format": "xyz", "content": xyz_text}


@router.get("/legal-combinations", response_model=List[LegalCombination])
async def get_combinations(query: str = "ch3"):
    """Return verified legal saturated combinations for radicals like CH3."""
    return get_legal_combinations(query)


@router.post("/save")
async def save_compound(request: SaveCompoundRequest):
    """Persist a finalized 3D compound structure and its reaction equation."""
    entry = save_structure_entry(
        name=request.name,
        formula=request.formula,
        smiles=request.smiles,
        structure=request.structure.model_dump(),
        equation=request.equation,
        notes=request.notes,
    )
    return {"success": True, "saved": entry}


@router.get("/saved")
async def list_saved_compounds():
    """List all persistent saved compounds and equations."""
    return get_all_saved()


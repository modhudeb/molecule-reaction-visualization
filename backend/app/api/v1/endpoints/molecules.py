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
    generate_2d_depiction_svg,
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
    clear_all_saved,
    delete_saved_entry,
)

router = APIRouter()


@router.get("/depict2d")
async def depict_2d(smiles: str = ""):
    """Generate high-quality 2D chemical structural diagram SVG using RDKit."""
    if not smiles.strip():
        raise HTTPException(status_code=400, detail="SMILES string cannot be empty.")
    try:
        svg = generate_2d_depiction_svg(smiles.strip())
        if not svg:
            raise ValueError("Could not parse or depict molecule.")
        return {"format": "svg", "svg": svg, "smiles": smiles.strip()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"2D depiction failed: {str(exc)}")


@router.get("/search")
async def search_molecules(q: str = ""):
    """Instant autocompletion search across elements, inorganic formulas, and organic molecules."""
    return await search_molecule_suggestions(q)


@router.post("/resolve", response_model=ResolveResponse)
async def resolve_molecule(request: ResolveRequest):
    """Resolve a chemical by name, formula, or SMILES with multi-provider 3D generation."""
    return await resolve_compound(
        query=request.query,
        query_type=request.queryType,
        selected_candidate_id=request.selectedCandidateId,
    )


@router.post("/validate", response_model=ValidateResponse)
async def validate_smiles(request: ValidateRequest):
    """Validate SMILES string and return canonical properties."""
    return validate_and_parse_smiles(request.smiles)


@router.post("/conformers", response_model=ConformerResponse)
async def generate_conformer(request: ConformerRequest):
    """Generate energy-minimized 3D conformer coordinates using Conformer Provider Registry."""
    from app.services.conformer_providers.registry import conformer_registry

    conf_res = await conformer_registry.generate_conformer(request)
    if not conf_res.success or not conf_res.structure:
        raise HTTPException(
            status_code=400,
            detail=conf_res.error or "3D conformer generation failed.",
        )

    struct = conf_res.structure
    return ConformerResponse(
        smiles=request.smiles or struct.canonicalSmiles or "",
        canonicalSmiles=struct.canonicalSmiles or request.smiles or "",
        formula=struct.formula or "",
        molecularWeight=struct.molecularWeight or 0.0,
        provider=conf_res.provider,
        structure=struct,
    )


@router.get("/providers/capabilities")
async def get_providers_capabilities():
    """Return available 3D conformer and structure calculation providers and capabilities."""
    from app.services.conformer_providers.registry import conformer_registry
    return await conformer_registry.get_capabilities()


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


@router.delete("/saved")
async def clear_all_saved_compounds_endpoint():
    """Clear all persistent saved compounds for a fresh start."""
    clear_all_saved()
    return {"success": True, "message": "All saved compounds have been cleared."}


@router.delete("/saved/{entry_id}")
async def delete_saved_compound_endpoint(entry_id: str):
    """Delete a specific saved compound by ID."""
    deleted = delete_saved_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Saved compound '{entry_id}' not found.")
    return {"success": True, "message": f"Saved compound '{entry_id}' deleted."}


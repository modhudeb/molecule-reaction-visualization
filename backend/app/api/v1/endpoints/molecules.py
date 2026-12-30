"""Molecule processing, conformer generation, and resolution endpoints."""

import asyncio
import logging
from typing import List
from fastapi import APIRouter, HTTPException, Query, UploadFile, File

logger = logging.getLogger(__name__)
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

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
    PrepareSpeciesRequest,
    PrepareSpeciesResponse,
)
from app.services.chemistry.rdkit_engine import (
    validate_and_parse_smiles,
    generate_2d_depiction_svg,
    parse_uploaded_mol_or_sdf,
    structure_to_xyz,
)
from app.services.chemistry.standardizer import standardize_and_protonate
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


@router.get("/elements")
async def list_elements():
    """Single-source-of-truth periodic table metadata (all 118 elements from ASE ase.data)."""
    from app.services.chemistry.elements import ALL_ELEMENTS
    return ALL_ELEMENTS


@router.get("/depict2d")
def depict_2d(smiles: str = Query("", max_length=2000)):
    """Generate high-quality 2D chemical structural diagram SVG using RDKit."""
    if not smiles.strip():
        raise HTTPException(status_code=400, detail="SMILES string cannot be empty.")
    try:
        svg = generate_2d_depiction_svg(smiles.strip())
        if not svg:
            raise ValueError("Could not parse or depict molecule.")
        return {"format": "svg", "svg": svg, "smiles": smiles.strip()}
    except ValueError:
        raise HTTPException(status_code=400, detail="Could not parse or depict the provided SMILES string.")
    except Exception:
        logger.exception("2D depiction failed")
        raise HTTPException(status_code=400, detail="2D depiction failed for the provided input.")


@router.get("/search")
async def search_molecules(q: str = Query("", max_length=200)):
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
def validate_smiles(request: ValidateRequest):
    """Validate SMILES string and return canonical properties."""
    return validate_and_parse_smiles(request.smiles)


@router.post("/prepare", response_model=PrepareSpeciesResponse)
def prepare_species(request: PrepareSpeciesRequest):
    """Canonicalize tautomers (RDKit rdMolStandardize) and enumerate pH protomers (Dimorphite-DL)."""
    try:
        return standardize_and_protonate(
            smiles=request.smiles,
            ph=request.ph,
            ph_window=request.phWindow,
            canonicalize_tautomer=request.canonicalizeTautomer,
            include_protomers=request.includeProtomers,
            max_variants=request.maxVariants,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        logger.exception("Species preparation failed")
        raise HTTPException(status_code=500, detail="Species standardization failed.")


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
    content_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File size exceeds 5MB limit.")

    try:
        return await asyncio.to_thread(parse_uploaded_mol_or_sdf, content_bytes, filename=file.filename)
    except ValueError:
        raise HTTPException(status_code=400, detail="Could not parse uploaded MOL/SDF structure file.")
    except Exception:
        logger.exception("Uploaded structure parse failed")
        raise HTTPException(status_code=400, detail="Could not parse uploaded chemical structure.")


@router.post("/export/xyz")
def export_xyz(payload: MolecularStructurePayload):
    """Export structure payload as XYZ format text."""
    xyz_text = structure_to_xyz(payload)
    return {"format": "xyz", "content": xyz_text}


@router.get("/legal-combinations", response_model=List[LegalCombination])
def get_combinations(query: str = Query("ch3", max_length=100)):
    """Return verified legal saturated combinations for radicals like CH3."""
    return get_legal_combinations(query)


@router.post("/save")
def save_compound(request: SaveCompoundRequest):
    """Persist a finalized 3D compound structure and its reaction equation."""
    from app.services.molecule_lookup.pubchem_client import invalidate_lookup_cache
    entry = save_structure_entry(
        name=request.name,
        formula=request.formula,
        smiles=request.smiles,
        structure=request.structure.model_dump(),
        equation=request.equation,
        notes=request.notes,
    )
    invalidate_lookup_cache()
    return {"success": True, "saved": entry}


@router.get("/saved")
def list_saved_compounds():
    """List all persistent saved compounds and equations."""
    return get_all_saved()


@router.delete("/saved")
def clear_all_saved_compounds_endpoint():
    """Clear all persistent saved compounds for a fresh start."""
    from app.services.molecule_lookup.pubchem_client import invalidate_lookup_cache
    clear_all_saved()
    invalidate_lookup_cache()
    return {"success": True, "message": "All saved compounds have been cleared."}


@router.delete("/saved/{entry_id}")
def delete_saved_compound_endpoint(entry_id: str):
    """Delete a specific saved compound by ID."""
    from app.services.molecule_lookup.pubchem_client import invalidate_lookup_cache
    deleted = delete_saved_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Saved compound '{entry_id}' not found.")
    invalidate_lookup_cache()
    return {"success": True, "message": f"Saved compound '{entry_id}' deleted."}


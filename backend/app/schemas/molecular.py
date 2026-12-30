"""Comprehensive molecular schemas with full provenance, validation, and multi-candidate ambiguity."""

from typing import List, Optional, Literal, Dict, Any
from pydantic import BaseModel, Field


# -----------------------------------------------------------------------------
# Input & Identity Classification
# -----------------------------------------------------------------------------

InputType = Literal[
    "chemical_name",
    "molecular_formula",
    "smiles",
    "inchi",
    "pubchem_cid",
    "structure_file",
    "unknown",
]


class InputClassification(BaseModel):
    raw_query: str
    normalized_query: str
    input_type: InputType


class CandidateMatch(BaseModel):
    candidate_id: str
    title: str
    formula: Optional[str] = None
    molecular_weight: Optional[float] = None
    smiles: Optional[str] = None
    cid: Optional[int] = None
    inchikey: Optional[str] = None
    source: str = "pubchem"
    match_type: Literal["exact", "synonym", "formula", "radical", "cluster", "saved"] = "exact"
    description: Optional[str] = None
    bn: Optional[str] = None


class ResolvedMolecule(BaseModel):
    canonicalSmiles: Optional[str] = None
    isomericSmiles: Optional[str] = None
    inchi: Optional[str] = None
    inchikey: Optional[str] = None
    molecularFormula: Optional[str] = None
    molecularWeight: Optional[float] = None
    iupacName: Optional[str] = None
    source: Optional[str] = "rdkit"
    sourceId: Optional[str] = None
    cid: Optional[int] = None


# -----------------------------------------------------------------------------
# 3D Structure & Provenance
# -----------------------------------------------------------------------------

GeometryStatus = Literal[
    "database_computed_3d",
    "experimental_crystal_3d",
    "crystal_dft_3d",
    "locally_generated_conformer",
    "calculator_optimized_geometry",
    "unoptimized_initial_geometry",
    "illustrative_only",
    "2d_depicted",
]


class StructureProvenance(BaseModel):
    source: Literal[
        "pubchem",
        "cod",
        "materials_project",
        "openbabel",
        "rdkit",
        "ase",
        "ai_conformer",
        "model_api",
        "saved_store",
        "user_upload",
        "element_reference",
        "demo",
    ]
    toolVersion: Optional[str] = None
    createdAt: str
    method: Optional[str] = None
    software: Optional[str] = None
    force_field: Optional[str] = None
    calculator: Optional[str] = None
    optimization_status: Optional[str] = "not_asserted"
    geometry_status: GeometryStatus = "locally_generated_conformer"
    source_record_url: Optional[str] = None
    source_record_id: Optional[str] = None


class ValidationMetadata(BaseModel):
    identity_resolved: bool = True
    coordinates_finite: bool = True
    stereochemistry_checked: bool = True
    warnings: List[str] = Field(default_factory=list)


class AtomRecord(BaseModel):
    atomId: str
    element: str
    x: float
    y: float
    z: float
    formalCharge: int = 0
    isotope: int = 0
    aromatic: bool = False
    mapNumber: Optional[int] = None


class BondRecord(BaseModel):
    bondId: str
    atomId1: str
    atomId2: str
    order: float = 1.0  # 1.0, 1.5, 2.0, 3.0
    aromatic: bool = False
    stereo: Optional[str] = None


class MolecularStructurePayload(BaseModel):
    structureId: str
    format: Literal["json-atoms-bonds", "sdf", "mol", "xyz", "pdb"] = "json-atoms-bonds"
    atoms: List[AtomRecord] = Field(default_factory=list)
    bonds: List[BondRecord] = Field(default_factory=list)
    content: Optional[str] = None
    canonicalSmiles: Optional[str] = None
    formula: Optional[str] = None
    charge: int = 0
    molecularWeight: Optional[float] = None
    coordinateUnits: Literal["angstrom"] = "angstrom"
    is2dOnly: bool = False
    svg2d: Optional[str] = None
    latticeVectors: Optional[List[List[float]]] = None
    provenance: StructureProvenance
    validation: Optional[ValidationMetadata] = None
    limitations: List[str] = Field(default_factory=list)


# -----------------------------------------------------------------------------
# Resolution & Conformer Requests/Responses
# -----------------------------------------------------------------------------

ResolutionStatus = Literal[
    "resolved",
    "ambiguous",
    "not_found",
    "unsupported_chemistry",
    "provider_unavailable",
    "invalid_input",
]


class ResolveRequest(BaseModel):
    query: str
    queryType: Literal["auto", "smiles", "name", "inchi", "cid", "formula"] = "auto"
    selectedCandidateId: Optional[str] = None


class ResolveResponse(BaseModel):
    found: bool
    status: ResolutionStatus = "resolved"
    query: str
    input_classification: Optional[InputClassification] = None
    resolved: Optional[ResolvedMolecule] = None
    structure: Optional[MolecularStructurePayload] = None
    candidates: List[CandidateMatch] = Field(default_factory=list)
    message: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)


class ConformerRequest(BaseModel):
    smiles: Optional[str] = None
    cid: Optional[int] = None
    formula: Optional[str] = None
    preferredProvider: Optional[Literal["auto", "pubchem", "crystal", "openbabel", "rdkit", "ase", "ai"]] = "auto"
    addHs: bool = False
    optimize: bool = True
    randomSeed: int = 42


class ConformerResponse(BaseModel):
    smiles: str
    canonicalSmiles: str
    formula: str
    molecularWeight: float
    provider: str
    structure: MolecularStructurePayload


class MolecularInput(BaseModel):
    inputId: str
    role: Literal["reactant", "catalyst", "solvent", "reagent"] = "reactant"
    displayName: Optional[str] = None
    inputType: Literal["smiles", "name", "molfile", "sdf", "inchi"] = "smiles"
    inputValue: str
    coefficient: int = 1
    resolved: Optional[ResolvedMolecule] = None
    structure: Optional[MolecularStructurePayload] = None
    isValid: Optional[bool] = False


class ValidateRequest(BaseModel):
    smiles: str


class ValidateResponse(BaseModel):
    valid: bool
    canonicalSmiles: Optional[str] = None
    formula: Optional[str] = None
    molecularWeight: Optional[float] = None
    heavyAtomCount: Optional[int] = None
    errorMessage: Optional[str] = None


class SaveCompoundRequest(BaseModel):
    name: str
    formula: str
    smiles: str
    structure: MolecularStructurePayload
    equation: Optional[str] = None
    notes: Optional[str] = None


class SavedCompoundItem(BaseModel):
    id: str
    name: str
    formula: str
    smiles: str
    equation: Optional[str] = ""
    notes: Optional[str] = ""
    structure: Dict[str, Any]


class LegalCombination(BaseModel):
    formula: str
    name: str
    smiles: str
    bn: Optional[str] = None
    description: Optional[str] = None


class ProtomerCandidate(BaseModel):
    candidateId: str
    smiles: str
    formula: str
    molecularWeight: float
    formalCharge: int
    phMin: float
    phMax: float
    isCanonicalTautomer: bool = False
    isInput: bool = False
    method: str
    source: Literal["dimorphite_dl", "rdkit_rdMolStandardize", "input"]


class PrepareSpeciesRequest(BaseModel):
    smiles: str = Field(min_length=1, max_length=2000)
    ph: float = Field(default=7.4, ge=0.0, le=14.0)
    phWindow: float = Field(default=0.5, ge=0.0, le=3.0)
    canonicalizeTautomer: bool = True
    includeProtomers: bool = True
    maxVariants: int = Field(default=16, ge=1, le=32)


class PrepareSpeciesResponse(BaseModel):
    inputSmiles: str
    canonicalTautomerSmiles: str
    tautomerChanged: bool = False
    targetPh: float
    phMin: float
    phMax: float
    dimorphiteAvailable: bool
    dimorphiteVersion: Optional[str] = None
    selectedSmiles: str
    protomers: List[ProtomerCandidate] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)

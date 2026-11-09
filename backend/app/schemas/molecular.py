"""Molecular schema definitions."""

from typing import List, Optional, Literal, Dict, Any
from pydantic import BaseModel, Field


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


class MolecularInput(BaseModel):
    inputId: str
    role: Literal["reactant", "catalyst", "solvent", "reagent"] = "reactant"
    displayName: Optional[str] = None
    inputType: Literal["smiles", "name", "molfile", "sdf", "inchi"] = "smiles"
    inputValue: str
    coefficient: int = 1
    resolved: Optional[ResolvedMolecule] = None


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
    order: float = 1.0  # 1.0, 1.5 (aromatic), 2.0, 3.0
    aromatic: bool = False
    stereo: Optional[str] = None


class StructureProvenance(BaseModel):
    source: Literal["rdkit", "pubchem", "model_api", "user_upload", "demo"]
    toolVersion: Optional[str] = "2026.9.1"
    createdAt: str
    method: Optional[str] = "ETKDGv3 + UFF"


class MolecularStructurePayload(BaseModel):
    structureId: str
    format: Literal["json-atoms-bonds", "sdf", "mol", "xyz", "pdb"] = "json-atoms-bonds"
    atoms: List[AtomRecord] = Field(default_factory=list)
    bonds: List[BondRecord] = Field(default_factory=list)
    content: Optional[str] = None  # Raw SDF / MOL / PDB text if applicable
    canonicalSmiles: Optional[str] = None
    formula: Optional[str] = None
    charge: int = 0
    molecularWeight: Optional[float] = None
    coordinateUnits: Literal["angstrom"] = "angstrom"
    provenance: StructureProvenance


class ConformerRequest(BaseModel):
    smiles: str
    addHs: bool = False
    optimize: bool = True
    randomSeed: int = 42


class ConformerResponse(BaseModel):
    smiles: str
    canonicalSmiles: str
    formula: str
    molecularWeight: float
    structure: MolecularStructurePayload


class ResolveRequest(BaseModel):
    query: str
    queryType: Literal["auto", "smiles", "name", "inchi"] = "auto"


class ResolveResponse(BaseModel):
    found: bool
    query: str
    resolved: Optional[ResolvedMolecule] = None
    structure: Optional[MolecularStructurePayload] = None
    message: Optional[str] = None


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


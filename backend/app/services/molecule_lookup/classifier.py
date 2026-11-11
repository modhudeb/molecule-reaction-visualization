"""Input classifier: Stage A of the target provider architecture.

Classifies arbitrary user queries into:
- chemical_name
- molecular_formula
- smiles
- inchi
- pubchem_cid
- structure_file
- unknown
"""

import re
from typing import Optional
from rdkit import Chem
from app.schemas.molecular import InputClassification, InputType


def classify_input(query: str) -> InputClassification:
    raw = query.strip()
    norm = raw.lower()

    if not raw:
        return InputClassification(raw_query=raw, normalized_query="", input_type="unknown")

    # 1. PubChem CID: e.g. "CID: 2244" or "cid:2244" or pure integer starting with CID
    cid_match = re.match(r"^cid\s*[:=]?\s*(\d+)$", norm)
    if cid_match:
        return InputClassification(raw_query=raw, normalized_query=cid_match.group(1), input_type="pubchem_cid")

    # 2. InChI or InChIKey
    if norm.startswith("inchi=") or re.match(r"^[A-Z]{14}-[A-Z]{10}-[A-Z0-9]$", raw):
        return InputClassification(raw_query=raw, normalized_query=raw, input_type="inchi")

    # 3. Structure file header / block
    if "M  END" in raw or "$$$$" in raw:
        return InputClassification(raw_query=raw, normalized_query=raw, input_type="structure_file")

    # 4. Check if valid SMILES
    # Aromatics, rings, bonds, brackets, or standard RDKit SMILES parse
    mol = Chem.MolFromSmiles(raw)
    if mol is not None:
        # Avoid treating simple single element names like 'C' or 'N' as complex SMILES if formula applies
        if any(ch in raw for ch in "=#[]()/@+\\-.") or any(ch.islower() for ch in raw):
            return InputClassification(raw_query=raw, normalized_query=raw, input_type="smiles")
        # For pure letters like CCO
        if len(raw) > 1 and not any(ch.isdigit() for ch in raw):
            return InputClassification(raw_query=raw, normalized_query=raw, input_type="smiles")

    # 5. Check pure molecular formula pattern: e.g. H2O, CuSO4, Fe2O3, Zn3, C6H12O6
    formula_pattern = re.compile(r"^([A-Z][a-z]?\d*)+$")
    if formula_pattern.match(raw) and any(ch.isupper() for ch in raw):
        # Verify all element tokens exist in the periodic table
        pt = Chem.GetPeriodicTable()
        tokens = re.findall(r"([A-Z][a-z]?)", raw)
        all_valid_elements = True
        for sym in tokens:
            try:
                pt.GetAtomicNumber(sym)
            except Exception:
                all_valid_elements = False
                break
        if all_valid_elements:
            return InputClassification(raw_query=raw, normalized_query=norm, input_type="molecular_formula")

    # 6. Default to chemical_name / common synonym
    return InputClassification(raw_query=raw, normalized_query=norm, input_type="chemical_name")

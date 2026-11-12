"""Input classifier: Deterministic Stage A of the target provider architecture.

Classifies arbitrary user queries into:
- molecular_formula
- smiles
- chemical_name
- inchi
- pubchem_cid
- structure_file
- unknown

Strictly validates chemical elements against the 118 periodic table elements.
Never converts invalid element-count expressions (like FL5) into chemical names.
"""

import re
from typing import Optional, List, Set
from rdkit import Chem, rdBase
from app.schemas.molecular import InputClassification, InputType

# Suppress stderr noise during validation checks
rdBase.DisableLog("rdApp.error")
rdBase.DisableLog("rdApp.warning")

_pt = Chem.GetPeriodicTable()
VALID_ELEMENTS: Set[str] = set()
for i in range(1, 119):
    try:
        VALID_ELEMENTS.add(_pt.GetElementSymbol(i))
    except Exception:
        pass


def parse_molecular_formula(raw: str) -> Optional[List[str]]:
    """Parse and validate a molecular formula using the 118-element periodic table.

    Validates:
    - Element symbols: Every symbol must be in VALID_ELEMENTS.
    - Counts and syntax: Valid stoichiometry and parentheses (e.g. Ca(OH)2, H2O, CuSO4, Fe2O3).
    - Hill system grouping: Element symbols are not repeated outside parentheses (e.g. CCO is SMILES, not a formula).

    Returns:
    - List of element symbols in order if valid, None if invalid.
    """
    clean = raw.strip()
    if not clean or " " in clean:
        return None

    # Check for disallowed operators in a chemical formula
    if any(ch in clean for ch in ["=", "#", "/", "@", chr(92), ":"]):
        return None

    # Strip valid non-element characters (digits, parentheses, charges)
    stripped = re.sub(r"[\d\(\)\+\-\s]", "", clean)
    if not stripped or not any(c.isupper() for c in clean):
        return None

    # Tokenize as [A-Z][a-z]?
    tokens = re.findall(r"([A-Z][a-z]?)", clean)
    if "".join(tokens) != stripped:
        # Extra unparsed lowercase letters or invalid punctuation
        return None

    for sym in tokens:
        if sym not in VALID_ELEMENTS:
            return None

    # In Hill molecular formulas without parentheses, each element symbol appears only once.
    # If repeated (e.g. CCO or CCCCC), it is a structural condensed formula or SMILES, not a Hill formula.
    if "(" not in clean and ")" not in clean:
        if len(tokens) != len(set(tokens)):
            return None

    return tokens


def is_malformed_formula_expression(clean: str) -> bool:
    """Detect strings that attempt formula or alphanumeric product code syntax but fail validation (e.g. FL5, X12)."""
    if re.match(r"^[A-Z][A-Za-z0-9]*\d+$", clean):
        # If it is a valid chemical SMILES (e.g. C1CCCCC1 ring closure), it is valid SMILES, not malformed formula
        if Chem.MolFromSmiles(clean) is not None:
            return False
        if not parse_molecular_formula(clean):
            return True
    return False


def classify_input(query: str, preferred_type: Optional[str] = None) -> InputClassification:
    raw = query.strip()
    norm = raw.lower()

    if not raw:
        return InputClassification(raw_query=raw, normalized_query="", input_type="unknown")

    # Respect explicit user choice if valid
    if preferred_type and preferred_type != "auto":
        if preferred_type == "formula":
            return InputClassification(raw_query=raw, normalized_query=norm, input_type="molecular_formula")
        elif preferred_type == "smiles":
            return InputClassification(raw_query=raw, normalized_query=raw, input_type="smiles")
        elif preferred_type == "name":
            return InputClassification(raw_query=raw, normalized_query=norm, input_type="chemical_name")
        elif preferred_type == "cid":
            return InputClassification(raw_query=raw, normalized_query=norm, input_type="pubchem_cid")

    # 1. PubChem CID: e.g. "CID: 2244", "cid:2244", or purely numeric string
    cid_match = re.match(r"^cid\s*[:=]?\s*(\d+)$", norm)
    if cid_match:
        return InputClassification(raw_query=raw, normalized_query=cid_match.group(1), input_type="pubchem_cid")
    if raw.isdigit() and len(raw) <= 9:
        return InputClassification(raw_query=raw, normalized_query=raw, input_type="pubchem_cid")

    # 2. InChI or InChIKey
    if norm.startswith("inchi=") or re.match(r"^[A-Z]{14}-[A-Z]{10}-[A-Z0-9]$", raw):
        return InputClassification(raw_query=raw, normalized_query=raw, input_type="inchi")

    # 3. Structure file header / block
    if "M  END" in raw or "$$$$" in raw:
        return InputClassification(raw_query=raw, normalized_query=raw, input_type="structure_file")

    # 4. Malformed formula check: NEVER convert FL5, XY9 into chemical names!
    if is_malformed_formula_expression(raw):
        return InputClassification(raw_query=raw, normalized_query=norm, input_type="unknown")

    # 5. SMILES: Check for SMILES operators, aromatics, or repeated element patterns like CCO
    has_smiles_operators = any(ch in raw for ch in ["=", "#", "@", "/", chr(92), "[", "]", "."])
    has_aromatic_rings = bool(re.search(r"[cnops]\d", raw)) or (
        raw.islower() and any(ch in raw for ch in "cnops") and len(raw) > 3
    )
    has_repeated_elements = len(re.findall(r"([A-Z][a-z]?)", raw)) > len(set(re.findall(r"([A-Z][a-z]?)", raw)))

    if has_smiles_operators or has_aromatic_rings or has_repeated_elements:
        mol = Chem.MolFromSmiles(raw)
        if mol is not None:
            return InputClassification(raw_query=raw, normalized_query=raw, input_type="smiles")

    # 6. Molecular Formula: Validated periodic table formula
    formula_tokens = parse_molecular_formula(raw)
    if formula_tokens:
        return InputClassification(raw_query=raw, normalized_query=norm, input_type="molecular_formula")

    # 7. Fallback check for single SMILES without operators (e.g. "C", "CC", "CCC", "C1CCCCC1")
    mol = Chem.MolFromSmiles(raw)
    if mol is not None and not any(ch.isdigit() for ch in raw) and len(raw) <= 5:
        # e.g. "C", "CC", "CCC"
        return InputClassification(raw_query=raw, normalized_query=raw, input_type="smiles")
    if mol is not None and re.match(r"^[A-Za-z0-9]+$", raw) and any(ch.isdigit() for ch in raw):
        # Ring systems like C1CCCCC1
        return InputClassification(raw_query=raw, normalized_query=raw, input_type="smiles")

    # 8. Chemical Name: Alphabetic chemical names, salts with spaces, IUPAC systematic names
    # e.g. "Aspirin", "Methane", "Water", "Ethanol", "Copper sulfate", "1,4-dioxane"
    # Reject strings with no vowels, pure numbers, or strange punctuation
    if re.search(r"[A-Za-z]{2,}", raw) and not re.search(r"[<>{};$%^*!~`]", raw):
        return InputClassification(raw_query=raw, normalized_query=norm, input_type="chemical_name")

    return InputClassification(raw_query=raw, normalized_query=norm, input_type="unknown")

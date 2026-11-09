"""Persistent storage for saved molecular structures and reaction equations."""

import json
import os
import uuid
from typing import List, Dict, Any, Optional

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")
SAVED_FILE = os.path.join(DATA_DIR, "saved_compounds.json")


def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(SAVED_FILE):
        with open(SAVED_FILE, "w", encoding="utf-8") as f:
            json.dump([], f)


def get_all_saved() -> List[Dict[str, Any]]:
    _ensure_data_dir()
    try:
        with open(SAVED_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_structure_entry(
    name: str,
    formula: str,
    smiles: str,
    structure: Dict[str, Any],
    equation: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    _ensure_data_dir()
    items = get_all_saved()
    entry_id = f"saved-{uuid.uuid4().hex[:8]}"
    entry = {
        "id": entry_id,
        "name": name,
        "formula": formula,
        "smiles": smiles,
        "equation": equation or "",
        "notes": notes or "",
        "structure": structure,
    }
    # Prepend newest
    items.insert(0, entry)
    with open(SAVED_FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2)
    return entry


def find_in_saved(query: str) -> Optional[Dict[str, Any]]:
    q = query.strip().lower()
    if not q:
        return None
    items = get_all_saved()
    for item in items:
        # Match formula, name, SMILES, or reaction equation
        if (
            q == item["formula"].lower()
            or q == item["name"].lower()
            or q == item["smiles"].lower()
            or (item.get("equation") and q in item["equation"].lower())
            or (item.get("equation") and item["equation"].lower() in q)
        ):
            return item
    return None

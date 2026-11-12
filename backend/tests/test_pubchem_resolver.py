"""Regression tests for chemical identity resolution, classification, suggestions, and ambiguity handling."""

import pytest
from app.services.molecule_lookup.classifier import classify_input, parse_molecular_formula
from app.services.molecule_lookup.pubchem_client import (
    resolve_compound,
    search_molecule_suggestions,
)


def test_input_classification_deterministic():
    # 1. Formulas
    for formula in ["CH4", "H2O", "C6H12O6", "C8H10N4O2", "CO4", "CuSO4", "Zn3"]:
        res = classify_input(formula)
        assert res.input_type == "molecular_formula", f"Failed for {formula}"

    # 2. SMILES
    for smi in ["C", "CC", "CCO", "CC(=O)O", "C1CCCCC1", "c1ccccc1"]:
        res = classify_input(smi)
        assert res.input_type in ["smiles", "molecular_formula"], f"Failed for {smi}"

    # 3. Chemical names
    for name in ["Methane", "Ethanol", "Aspirin", "Acetone"]:
        res = classify_input(name)
        assert res.input_type == "chemical_name", f"Failed for {name}"

    # 4. Unknown / Malformed inputs: must NEVER be classified as valid chemical names
    for unk in ["FL5", "X12", "ZZ99", "123#$$"]:
        res = classify_input(unk)
        assert res.input_type == "unknown", f"Failed for {unk}"


def test_formula_parser_periodic_table_validation():
    # Valid periodic table elements
    assert parse_molecular_formula("H2O") == ["H", "O"]
    assert parse_molecular_formula("CH4") == ["C", "H"]
    assert parse_molecular_formula("CuSO4") == ["Cu", "S", "O"]
    assert parse_molecular_formula("CO4") == ["C", "O"]

    # Invalid elements (FL is not an element, L is not an element)
    assert parse_molecular_formula("FL5") is None
    assert parse_molecular_formula("X12") is None


@pytest.mark.asyncio
async def test_resolve_ch4_to_methane():
    res = await resolve_compound("CH4")
    assert res.found is True
    assert res.status == "resolved"
    assert res.resolved is not None
    assert res.resolved.molecularFormula == "CH4"
    assert res.resolved.canonicalSmiles == "C"
    assert res.resolved.cid == 297
    assert "Methane" in res.resolved.iupacName
    assert res.structure is not None


@pytest.mark.asyncio
async def test_resolve_h2o_to_water():
    res = await resolve_compound("H2O")
    assert res.found is True
    assert res.status == "resolved"
    assert res.resolved is not None
    assert res.resolved.molecularFormula == "H2O"
    assert res.resolved.canonicalSmiles == "O"
    assert res.resolved.cid == 962
    assert "Water" in res.resolved.iupacName


@pytest.mark.asyncio
async def test_resolve_co4_ambiguous_and_candidate_selection():
    # Ambiguous resolution when no candidate is selected
    res = await resolve_compound("CO4")
    assert res.found is False
    assert res.status == "ambiguous"
    assert res.candidates is not None
    assert len(res.candidates) >= 2
    candidate_titles = [c.title for c in res.candidates]
    assert any("Trioxetanone" in t or "Tetraoxaspiro" in t or "Carbon dioxide" in t for t in candidate_titles)

    # Resolves exact candidate when selected_candidate_id is provided
    trioxetanone_id = "pubchem-22321311"
    res_selected = await resolve_compound("CO4", selected_candidate_id=trioxetanone_id)
    assert res_selected.found is True
    assert res_selected.status == "resolved"
    assert res_selected.resolved.cid == 22321311
    assert "Trioxetanone" in res_selected.resolved.iupacName


@pytest.mark.asyncio
async def test_resolve_fl5_not_found_prevents_random_dye():
    res = await resolve_compound("FL5")
    assert res.found is False
    assert res.status == "not_found"
    assert res.resolved is None
    # Must never return dye CID 138756247
    if res.candidates:
        assert all(c.cid != 138756247 for c in res.candidates)


@pytest.mark.asyncio
async def test_resolve_random_text_not_found():
    res = await resolve_compound("random text xyz 123")
    assert res.found is False
    assert res.status == "not_found"
    assert res.resolved is None


@pytest.mark.asyncio
async def test_search_molecule_suggestions_structured():
    suggestions = await search_molecule_suggestions("Asp")
    assert len(suggestions) > 0
    top = suggestions[0]
    assert "displayLabel" in top
    assert "chemicalName" in top
    assert "molecularFormula" in top
    assert "canonicalSmiles" in top
    assert "pubchemCID" in top
    assert top["pubchemCID"] == 2244
    assert top["canonicalSmiles"] == "CC(=O)Oc1ccccc1C(=O)O"

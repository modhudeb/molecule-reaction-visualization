"""Unit and regression tests for PubChem, Open Babel, ASE, and Conformer Provider Registry."""

import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.schemas.molecular import ConformerRequest
from app.services.conformer_providers.pubchem_provider import PubChem3DProvider
from app.services.conformer_providers.openbabel_provider import OpenBabelConformerProvider
from app.services.conformer_providers.ase_provider import ASECalculatorProvider
from app.services.conformer_providers.registry import conformer_registry
from app.services.molecule_lookup.classifier import classify_input


@pytest.mark.asyncio
async def test_input_classifier():
    # Chemical name
    assert classify_input("aspirin").input_type == "chemical_name"
    assert classify_input("copper sulfate").input_type == "chemical_name"

    # Molecular formula
    assert classify_input("H2O").input_type == "molecular_formula"
    assert classify_input("CuSO4").input_type == "molecular_formula"
    assert classify_input("Fe2O3").input_type == "molecular_formula"
    assert classify_input("Zn3").input_type == "molecular_formula"

    # SMILES
    assert classify_input("CCO").input_type == "smiles"
    assert classify_input("c1ccccc1").input_type == "smiles"
    assert classify_input("[CH3]").input_type == "smiles"

    # PubChem CID
    assert classify_input("CID: 2244").input_type == "pubchem_cid"
    assert classify_input("cid:2244").input_type == "pubchem_cid"


@pytest.mark.asyncio
async def test_pubchem_provider_mock(monkeypatch):
    """Test PubChem3D provider with mocked 3D SDF and error paths."""
    provider = PubChem3DProvider()

    # Mock 3D SDF for Aspirin (CID 2244)
    fake_sdf = """2244
  -OEChem-11102623293D

  4  3  0     0  0  0  0  0  0999 V2000
    1.2333    0.5540    0.7792 O   0  0  0  0  0  0  0  0  0  0  0  0
   -0.6952   -2.7148   -0.7502 O   0  0  0  0  0  0  0  0  0  0  0  0
    0.7958   -2.1843    0.8685 O   0  0  0  0  0  0  0  0  0  0  0  0
   -0.0857    0.6088    0.4403 C   0  0  0  0  0  0  0  0  0  0  0  0
  1  4  1  0
  2  4  2  0
  3  4  1  0
M  END
$$$$"""

    async def mock_fetch_sdf(cid: int):
        if cid == 2244:
            return fake_sdf
        return None

    monkeypatch.setattr(provider, "fetch_3d_sdf_by_cid", mock_fetch_sdf)

    # Success case
    req_success = ConformerRequest(cid=2244, optimize=True)
    res = await provider.generate_conformer(req_success)
    assert res.success is True
    assert res.provider == "pubchem"
    assert res.structure is not None
    assert len(res.structure.atoms) == 4
    assert res.structure.provenance.source == "pubchem"
    assert "OpenEye OMEGA" in res.structure.provenance.software

    # Missing 3D record (e.g. inorganic salt without 3D model)
    req_missing = ConformerRequest(cid=999999999, optimize=True)
    res_missing = await provider.generate_conformer(req_missing)
    assert res_missing.success is False
    assert "not available" in res_missing.error


@pytest.mark.asyncio
async def test_openbabel_provider():
    """Test Open Babel local conformer generator."""
    ob_provider = OpenBabelConformerProvider()
    if not await ob_provider.is_available():
        pytest.skip("Open Babel not installed")

    # Supported organic molecule (ethanol)
    req = ConformerRequest(smiles="CCO", addHs=False, optimize=True)
    res = await ob_provider.generate_conformer(req)
    assert res.success is True
    assert res.provider == "openbabel"
    assert res.structure is not None
    assert len(res.structure.atoms) == 3
    assert res.structure.provenance.source == "openbabel"
    assert res.structure.provenance.force_field in ("MMFF94", "UFF")

    # Non-finite / invalid input test
    req_bad = ConformerRequest(smiles="Invalid$%Chem!Syntax", optimize=True)
    res_bad = await ob_provider.generate_conformer(req_bad)
    assert res_bad.success is False


@pytest.mark.asyncio
async def test_ase_provider():
    """Test ASE calculator provider capability gating."""
    ase_provider = ASECalculatorProvider()
    if not await ase_provider.is_available():
        pytest.skip("ASE not available or EMT not configured")

    # Supported metallic system (Copper dimer Cu2)
    req_cu = ConformerRequest(formula="Cu2", optimize=True)
    assert await ase_provider.can_handle(req_cu) is True

    res_cu = await ase_provider.generate_conformer(req_cu)
    assert res_cu.success is True
    assert res_cu.provider == "ase"
    assert res_cu.structure is not None
    assert len(res_cu.structure.atoms) == 2
    assert res_cu.structure.provenance.calculator.startswith("EMT")
    assert "Not DFT" in res_cu.structure.provenance.force_field

    # Unsupported element combination (Zinc Zn2 is not supported by EMT)
    req_zn = ConformerRequest(formula="Zn2", optimize=True)
    assert await ase_provider.can_handle(req_zn) is False

    res_zn = await ase_provider.generate_conformer(req_zn)
    assert res_zn.success is False
    assert "unsupported by EMT" in res_zn.error


@pytest.mark.asyncio
async def test_provider_capabilities_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/molecules/providers/capabilities")
        assert res.status_code == 200
        data = res.json()
        assert "pubchem3d" in data
        assert "openbabel" in data
        assert "rdkit" in data
        assert "ase" in data
        assert "ai_conformer" in data
        assert data["rdkit"]["available"] is True


@pytest.mark.asyncio
async def test_formula_only_illustrative_provenance():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Fe2O3 is a composition with multiple candidates (e.g. Iron oxide vs Hematite) -> ambiguous
        res_fe = await client.post("/api/v1/molecules/resolve", json={"query": "Fe2O3"})
        assert res_fe.status_code == 200
        fe_data = res_fe.json()
        assert fe_data["status"] == "ambiguous"
        assert len(fe_data["candidates"]) >= 2

        # Pt3Au2 is an alloy cluster optimized by ASE EMT potential
        res_pt = await client.post("/api/v1/molecules/resolve", json={"query": "Pt3Au2"})
        assert res_pt.status_code == 200
        pt_data = res_pt.json()
        assert pt_data["found"] is True
        assert pt_data["structure"]["provenance"]["geometry_status"] == "calculator_optimized_geometry"
        assert "EMT" in pt_data["structure"]["provenance"]["calculator"]

        # Zn3 is a formula matching multiple ion/crystal records in PubChem (CID 18352234, 22093382) -> ambiguous candidates
        res_zn = await client.post("/api/v1/molecules/resolve", json={"query": "Zn3"})
        assert res_zn.status_code == 200
        zn_data = res_zn.json()
        assert zn_data["status"] == "ambiguous"
        assert len(zn_data["candidates"]) >= 2

        # Selecting an explicit candidate resolves it
        cand_id = zn_data["candidates"][0]["candidate_id"]
        res_selected = await client.post(
            "/api/v1/molecules/resolve",
            json={"query": "Zn3", "selectedCandidateId": cand_id},
        )
        assert res_selected.status_code == 200
        assert res_selected.json()["found"] is True

        # Unindexed hypothetical formula (e.g. Sc3Y2 not in PubChem or EMT) -> illustrative cluster
        res_custom = await client.post("/api/v1/molecules/resolve", json={"query": "Sc3Y2"})
        assert res_custom.status_code == 200
        custom_data = res_custom.json()
        assert custom_data["found"] is True
        assert custom_data["structure"]["provenance"]["geometry_status"] == "illustrative_only"

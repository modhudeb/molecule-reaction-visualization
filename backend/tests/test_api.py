"""Comprehensive integration and unit tests for backend API."""

import pytest
import asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.schemas.reaction import ReactionSubmissionRequest
from app.services.reaction_models.unavailable_provider import UnavailableReactionModelProvider


@pytest.mark.asyncio
async def test_health_and_capabilities():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Health
        res = await client.get("/api/v1/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "healthy"

        # Capabilities
        res2 = await client.get("/api/v1/capabilities")
        assert res2.status_code == 200
        caps = res2.json()
        assert caps["features"]["conformerGeneration3D"] is True
        assert caps["modelProvider"] == "mock"

        # Model provider health
        res3 = await client.get("/api/v1/providers/model/health")
        assert res3.status_code == 200
        p_health = res3.json()
        assert p_health["status"] == "healthy"


@pytest.mark.asyncio
async def test_molecule_validation():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Valid SMILES
        res = await client.post("/api/v1/molecules/validate", json={"smiles": "CCO"})
        assert res.status_code == 200
        val = res.json()
        assert val["valid"] is True
        assert val["formula"] == "C2H6O"
        assert val["canonicalSmiles"] == "CCO"

        # Invalid SMILES
        res_bad = await client.post("/api/v1/molecules/validate", json={"smiles": "NOT_A_SMILES"})
        assert res_bad.status_code == 200
        val_bad = res_bad.json()
        assert val_bad["valid"] is False
        assert val_bad["errorMessage"] is not None


@pytest.mark.asyncio
async def test_molecule_resolve():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/api/v1/molecules/resolve", json={"query": "ethanol", "queryType": "auto"})
        assert res.status_code == 200
        data = res.json()
        assert data["found"] is True
        assert data["resolved"]["canonicalSmiles"] == "CCO"
        assert data["structure"] is not None
        assert len(data["structure"]["atoms"]) > 0


@pytest.mark.asyncio
async def test_conformer_generation():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/molecules/conformers",
            json={"smiles": "CC(=O)O", "addHs": False, "optimize": True},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["canonicalSmiles"] == "CC(=O)O"
        assert data["formula"] == "C2H4O2"
        struct = data["structure"]
        assert len(struct["atoms"]) == 4  # heavy atoms for acetic acid
        assert len(struct["bonds"]) == 3
        # Ensure coordinates are 3D numbers
        for a in struct["atoms"]:
            assert isinstance(a["x"], (int, float))
            assert isinstance(a["y"], (int, float))
            assert isinstance(a["z"], (int, float))


@pytest.mark.asyncio
async def test_diels_alder_reaction_job():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "reactants": [
                {
                    "inputId": "r1",
                    "role": "reactant",
                    "displayName": "Cyclopentadiene",
                    "inputType": "smiles",
                    "inputValue": "C1=CC=CC1",
                    "coefficient": 1,
                },
                {
                    "inputId": "r2",
                    "role": "reactant",
                    "displayName": "Maleic Anhydride",
                    "inputType": "smiles",
                    "inputValue": "O=C1OC(=O)C=C1",
                    "coefficient": 1,
                },
            ],
            "conditions": {
                "temperature": {"value": 25.0, "unit": "C"},
                "pressure": {"value": 1.0, "unit": "atm"},
            },
        }

        res = await client.post("/api/v1/reactions", json=payload)
        assert res.status_code == 202
        submission = res.json()
        job_id = submission["jobId"]
        assert job_id is not None

        # Wait for completion
        for _ in range(60):
            await asyncio.sleep(0.1)
            poll = await client.get(f"/api/v1/reactions/{job_id}")
            if poll.json()["status"] == "completed":
                break

        res_final = await client.get(f"/api/v1/reactions/{job_id}")
        assert res_final.json()["status"] == "completed"

        # Check results
        res_result = await client.get(f"/api/v1/reactions/{job_id}/result")
        assert res_result.status_code == 200
        result = res_result.json()
        assert len(result["products"]) == 1
        assert "Norbornene" in result["products"][0]["name"]
        assert result["trajectory"] is not None
        assert len(result["trajectory"]["frames"]) == 10
        assert len(result["bondChanges"]) > 0
        assert len(result["metrics"]) > 0


@pytest.mark.asyncio
async def test_fischer_esterification_job():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "reactants": [
                {
                    "inputId": "r1",
                    "role": "reactant",
                    "displayName": "Acetic Acid",
                    "inputType": "smiles",
                    "inputValue": "CC(=O)O",
                },
                {
                    "inputId": "r2",
                    "role": "reactant",
                    "displayName": "Ethanol",
                    "inputType": "smiles",
                    "inputValue": "CCO",
                },
            ],
            "conditions": {
                "temperature": {"value": 70.0, "unit": "C"},
                "catalystIds": ["Sulfuric Acid"],
            },
        }

        res = await client.post("/api/v1/reactions", json=payload)
        assert res.status_code == 202
        job_id = res.json()["jobId"]

        # Wait for completion
        for _ in range(60):
            await asyncio.sleep(0.1)
            poll = await client.get(f"/api/v1/reactions/{job_id}")
            if poll.json()["status"] == "completed":
                break

        res_result = await client.get(f"/api/v1/reactions/{job_id}/result")
        assert res_result.status_code == 200
        result = res_result.json()
        assert result["isIllustrative"] is True
        assert len(result["products"]) == 2
        assert any(p["name"] == "Ethyl Acetate" for p in result["products"])
        assert any(p["name"] == "Water" for p in result["products"])


@pytest.mark.asyncio
async def test_sn2_substitution_job():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "reactants": [
                {
                    "inputId": "r1",
                    "role": "reactant",
                    "displayName": "Bromomethane",
                    "inputType": "smiles",
                    "inputValue": "CBr",
                },
                {
                    "inputId": "r2",
                    "role": "reactant",
                    "displayName": "Hydroxide",
                    "inputType": "smiles",
                    "inputValue": "[OH-]",
                },
            ],
        }

        res = await client.post("/api/v1/reactions", json=payload)
        assert res.status_code == 202
        job_id = res.json()["jobId"]

        for _ in range(60):
            await asyncio.sleep(0.1)
            poll = await client.get(f"/api/v1/reactions/{job_id}")
            if poll.json()["status"] == "completed":
                break

        res_result = await client.get(f"/api/v1/reactions/{job_id}/result")
        assert res_result.status_code == 200
        result = res_result.json()
        assert "SN2" in result["mechanismName"]
        assert result["trajectory"] is not None
        assert len(result["trajectory"]["frames"]) == 8


@pytest.mark.asyncio
async def test_job_cancellation_and_retry():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "reactants": [
                {
                    "inputId": "r1",
                    "role": "reactant",
                    "inputValue": "c1ccccc1",
                }
            ],
        }

        res = await client.post("/api/v1/reactions", json=payload)
        job_id = res.json()["jobId"]

        # Cancel immediately
        res_cancel = await client.post(f"/api/v1/reactions/{job_id}/cancel")
        assert res_cancel.status_code in (200, 400)

        # Retry
        res_retry = await client.post(f"/api/v1/reactions/{job_id}/retry")
        assert res_retry.status_code == 200
        assert res_retry.json()["status"] == "queued"


@pytest.mark.asyncio
async def test_unavailable_provider():
    unavail = UnavailableReactionModelProvider()
    health = await unavail.health()
    assert health.status == "unavailable"
    with pytest.raises(RuntimeError):
        await unavail.predict_reaction(
            ReactionSubmissionRequest(reactants=[]), "test-job"
        )


@pytest.mark.asyncio
async def test_ch3_radical_and_legal_combinations():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Resolve CH3 radical
        res = await client.post("/api/v1/molecules/resolve", json={"query": "CH3"})
        assert res.status_code == 200
        data = res.json()
        assert data["found"] is True
        assert data["resolved"]["molecularFormula"] == "CH3"
        assert data["structure"] is not None
        assert len(data["structure"]["atoms"]) == 4  # 1 C, 3 H
        assert len(data["structure"]["bonds"]) == 3

        # Query legal combinations
        res_leg = await client.get("/api/v1/molecules/legal-combinations?query=ch3")
        assert res_leg.status_code == 200
        combs = res_leg.json()
        assert len(combs) >= 5
        formulas = [c["formula"] for c in combs]
        assert "CH4" in formulas
        assert "C2H6" in formulas
        assert "CH3OH" in formulas


@pytest.mark.asyncio
async def test_save_compound_and_find_by_equation():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # First resolve ethanol
        res_eth = await client.post("/api/v1/molecules/resolve", json={"query": "CCO"})
        eth_struct = res_eth.json()["structure"]

        # Save it under a specific equation
        eq = "C2H4 + H2O -> C2H6O"
        save_payload = {
            "name": "Hydration Ethanol",
            "formula": "C2H6O",
            "smiles": "CCO",
            "structure": eth_struct,
            "equation": eq,
            "notes": "Ethylene hydration product",
        }
        res_save = await client.post("/api/v1/molecules/save", json=save_payload)
        assert res_save.status_code == 200
        saved_id = res_save.json()["saved"]["id"]

        # List saved
        res_list = await client.get("/api/v1/molecules/saved")
        assert res_list.status_code == 200
        assert any(item["id"] == saved_id for item in res_list.json())

        # Resolve by searching equation
        res_find = await client.post("/api/v1/molecules/resolve", json={"query": eq})
        assert res_find.status_code == 200
        found_data = res_find.json()
        assert found_data["found"] is True
        assert found_data["resolved"]["source"] == "saved-store"


@pytest.mark.asyncio
async def test_reaction_conditions_linking():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "reactants": [
                {"inputId": "r1", "role": "reactant", "inputValue": "C1=CCC=C1"},
                {"inputId": "r2", "role": "reactant", "inputValue": "O=C1C=CC(=O)O1"},
            ],
            "conditions": {
                "temperature": {"value": 75.0, "unit": "C"},
                "pressure": {"value": 2.5, "unit": "bar"},
                "solventIds": ["Toluene"],
                "catalystIds": ["AlCl3"],
                "ph": 6.8,
            },
        }
        res = await client.post("/api/v1/reactions", json=payload)
        assert res.status_code == 202
        job_id = res.json()["jobId"]

        for _ in range(60):
            await asyncio.sleep(0.1)
            poll = await client.get(f"/api/v1/reactions/{job_id}")
            if poll.json()["status"] == "completed":
                break

        res_result = await client.get(f"/api/v1/reactions/{job_id}/result")
        assert res_result.status_code == 200
        res_json = res_result.json()
        assert res_json["appliedConditions"] is not None
        assert "75.0 °C" in res_json["appliedConditions"]["temperature"]
        assert "2.5 bar" in res_json["appliedConditions"]["pressure"]
        assert "AlCl3" in res_json["appliedConditions"]["catalysts"]
        # Check metrics contain temperature and conditions
        metric_names = [m["name"] for m in res_json["metrics"]]
        assert "Operating Temperature (T)" in metric_names
        assert "Effective Activation Barrier (ΔG‡)" in metric_names
        assert "Condition-Adjusted Yield" in metric_names


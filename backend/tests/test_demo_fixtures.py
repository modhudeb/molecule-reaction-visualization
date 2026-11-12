"""Tests for audited demonstration reactions and fixtures."""

import pytest
from app.schemas.reaction import (
    ReactionSubmissionRequest,
    MolecularInput,
    ReactionConditions,
)
from app.services.reaction_models.mock_provider import MockReactionModelProvider


@pytest.mark.asyncio
async def test_diels_alder_demo_fixture():
    provider = MockReactionModelProvider()
    request = ReactionSubmissionRequest(
        reactants=[
            MolecularInput(
                inputId="r1",
                role="reactant",
                displayName="Cyclopentadiene",
                inputType="smiles",
                inputValue="C1=CCC=C1",
            ),
            MolecularInput(
                inputId="r2",
                role="reactant",
                displayName="Maleic Anhydride",
                inputType="smiles",
                inputValue="O=C1C=CC(=O)O1",
            ),
        ],
        conditions=ReactionConditions(
            temperature={"value": 25, "unit": "C"},
            pressure={"value": 1.0, "unit": "atm"},
            solventIds=["Benzene"],
            catalystIds=[],
        ),
    )

    result = await provider.predict_reaction(request, job_id="test-job-da")

    assert result.status == "completed"
    assert "Diels-Alder" in result.mechanismName
    assert len(result.products) == 1
    prod = result.products[0]
    assert prod.formula == "C9H8O3"
    assert prod.smiles == "O=C1OC(=O)C2C3CC(C=C3)C12"
    assert prod.structure is not None
    assert len(prod.structure.atoms) > 0
    assert len(prod.structure.bonds) > 0
    assert prod.structure.svg2d is not None

    # Trajectory validation
    assert result.trajectory is not None
    assert len(result.trajectory.frames) == 10
    # First frame has separated reactants; last frame has formed adduct
    assert result.trajectory.frames[0].energyRelKcal == 0.0
    assert result.trajectory.frames[-1].energyRelKcal < 0.0  # Exothermic


@pytest.mark.asyncio
async def test_fischer_esterification_demo_fixture():
    provider = MockReactionModelProvider()
    request = ReactionSubmissionRequest(
        reactants=[
            MolecularInput(
                inputId="r1",
                role="reactant",
                displayName="Acetic Acid",
                inputType="smiles",
                inputValue="CC(=O)O",
            ),
            MolecularInput(
                inputId="r2",
                role="reactant",
                displayName="Ethanol",
                inputType="smiles",
                inputValue="CCO",
            ),
        ],
        conditions=ReactionConditions(
            temperature={"value": 70, "unit": "C"},
            solventIds=["Neat"],
            catalystIds=["H2SO4"],
        ),
    )

    result = await provider.predict_reaction(request, job_id="test-job-fe")

    assert result.status == "completed"
    assert "Fischer Esterification" in result.mechanismName
    assert len(result.products) == 2

    # Ethyl Acetate
    ea = next(p for p in result.products if "Ethyl Acetate" in p.name)
    assert ea.formula == "C4H8O2"
    assert ea.structure is not None
    assert len(ea.structure.atoms) == 14  # Full 14-atom PubChem structure including H
    assert ea.structure.svg2d is not None

    # Water
    water = next(p for p in result.products if "Water" in p.name)
    assert water.formula == "H2O"
    assert water.structure is not None
    assert len(water.structure.atoms) == 3  # H-O-H
    assert water.structure.svg2d is not None

    # Illustrative stages
    assert result.illustrativeStages is not None
    assert len(result.illustrativeStages) == 4


@pytest.mark.asyncio
async def test_sn2_substitution_demo_fixture():
    provider = MockReactionModelProvider()
    request = ReactionSubmissionRequest(
        reactants=[
            MolecularInput(
                inputId="r1",
                role="reactant",
                displayName="Bromomethane",
                inputType="smiles",
                inputValue="CBr",
            ),
            MolecularInput(
                inputId="r2",
                role="reactant",
                displayName="Hydroxide",
                inputType="smiles",
                inputValue="[OH-]",
            ),
        ],
        conditions=ReactionConditions(
            temperature={"value": 20, "unit": "C"},
            solventIds=["DMSO"],
            catalystIds=[],
        ),
    )

    result = await provider.predict_reaction(request, job_id="test-job-sn2")

    assert result.status == "completed"
    assert "SN2" in result.mechanismName
    assert len(result.products) == 1
    meoh = result.products[0]
    assert meoh.formula == "CH4O"
    assert meoh.smiles == "CO"
    assert meoh.structure is not None
    assert len(meoh.structure.atoms) == 6  # Full PubChem 3D methanol structure
    assert meoh.structure.svg2d is not None

    # 8-frame Walden inversion trajectory
    assert result.trajectory is not None
    assert len(result.trajectory.frames) == 8


@pytest.mark.asyncio
async def test_generic_reaction_fallback():
    provider = MockReactionModelProvider()
    request = ReactionSubmissionRequest(
        reactants=[
            MolecularInput(
                inputId="r1",
                role="reactant",
                displayName="Aspirin",
                inputType="smiles",
                inputValue="CC(=O)Oc1ccccc1C(=O)O",
            )
        ],
        conditions=ReactionConditions(),
    )

    result = await provider.predict_reaction(request, job_id="test-job-gen")

    assert result.status == "completed"
    assert len(result.products) == 1
    assert result.products[0].structure is not None
    assert len(result.products[0].structure.atoms) > 0

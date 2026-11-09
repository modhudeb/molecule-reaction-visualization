# Reaction Model API Contract

> **Audience:** Machine learning engineers developing the future reaction prediction/simulation service.
> **Status:** Standardized contract v1.0.

The Molecular Reaction Workbench frontend and orchestration backend do not contain proprietary ML models. Instead, the backend connects to your model service using the `HttpReactionModelProvider` adapter.

## 1. Connection Configuration

Configure the backend `.env`:
```env
MODEL_PROVIDER=http
MODEL_API_BASE_URL=https://your-model-service.domain.org
MODEL_API_KEY=your_secure_bearer_token
MODEL_API_PREDICT_PATH=/v1/predict-reaction
MODEL_API_HEALTH_PATH=/health
MODEL_API_TIMEOUT_SECONDS=120
```

## 2. Health Endpoint

`GET /health`

### Expected Response:
```json
{
  "status": "healthy",
  "model_name": "DeepReaction-DFT-Surrogate",
  "version": "1.4.0",
  "capabilities": ["atom_mapping", "transition_states", "irc_trajectories"]
}
```

## 3. Reaction Prediction Endpoint

`POST /v1/predict-reaction`

### Request Body:
```json
{
  "schema_version": "1.0",
  "job_id": "job-9b2f4c718a",
  "reactants": [
    {
      "molecule_id": "r1",
      "canonical_smiles": "C1=CCC=C1",
      "coefficient": 1,
      "role": "reactant"
    },
    {
      "molecule_id": "r2",
      "canonical_smiles": "O=C1C=CC(=O)O1",
      "coefficient": 1,
      "role": "reactant"
    }
  ],
  "conditions": {
    "temperature": {"value": 25.0, "unit": "C"},
    "pressure": {"value": 1.0, "unit": "atm"},
    "solvents": ["benzene"],
    "catalysts": []
  },
  "requested_outputs": [
    "products",
    "atom_mapping",
    "bond_changes",
    "trajectory",
    "metrics"
  ]
}
```

### Expected Response Body:
```json
{
  "resultId": "res-da-001",
  "sourceJobId": "job-9b2f4c718a",
  "status": "completed",
  "reactionEquation": "C5H6 + C4H2O3 -> C9H8O3",
  "mechanismName": "Diels-Alder [4+2] Concerted Cycloaddition",
  "isIllustrative": false,
  "products": [
    {
      "productId": "p1",
      "name": "endo-Norbornene-5,6-dicarboxylic anhydride",
      "formula": "C9H8O3",
      "smiles": "O=C1OC(=O)C2C3CC(C=C3)C12",
      "coefficient": 1,
      "yieldPercent": 94.2,
      "structure": {
        "structureId": "struct-p1",
        "format": "json-atoms-bonds",
        "atoms": [
          {"atomId": "a1", "element": "C", "x": -1.15, "y": 0.72, "z": 0.0}
        ],
        "bonds": [
          {"bondId": "b1-2", "atomId1": "a1", "atomId2": "a2", "order": 1.0}
        ],
        "provenance": {
          "source": "model_api",
          "toolVersion": "1.4.0",
          "createdAt": "2026-11-09T10:00:00Z"
        }
      }
    }
  ],
  "atomMapping": [
    {"reactantAtomId": "r1_a1", "productAtomId": "p1_a1", "status": "transformed"}
  ],
  "bondChanges": [
    {"atomId1": "a1", "atomId2": "a6", "change": "formed", "beforeOrder": 0.0, "afterOrder": 1.0}
  ],
  "trajectory": {
    "kind": "computed_trajectory",
    "timeStep": 15.0,
    "timeUnit": "fs",
    "provenance": "IRC DFT B3LYP/6-31G*",
    "frames": [
      {
        "frameIndex": 0,
        "time": 0.0,
        "timeUnit": "fs",
        "energyRelKcal": 0.0,
        "description": "Pre-reaction complex",
        "atoms": [...]
      }
    ]
  },
  "metrics": [
    {"name": "Activation Barrier (ΔG‡)", "value": 18.4, "unit": "kcal/mol"}
  ],
  "warnings": [],
  "provenance": {
    "provider": "DeepReaction-DFT-Surrogate",
    "modelName": "ReactionSurrogate-v1",
    "modelVersion": "1.4.0",
    "generatedAt": "2026-11-09T10:00:00Z",
    "sourceJobId": "job-9b2f4c718a"
  }
}
```

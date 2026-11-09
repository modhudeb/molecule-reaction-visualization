# Architecture Specification

## 1. High-Level System Architecture

```text
┌────────────────────────────────────────────────────────┐
│                   React 18 Frontend                    │
│   Three.js 3D Viewer | 2D Canvas Sketcher | SSE Stream  │
└───────────────────────────▲────────────────────────────┘
                            │ REST / SSE
┌───────────────────────────▼────────────────────────────┐
│                    FastAPI Backend                     │
│    API Router (/api/v1) | Chemistry Engine | Job Mgr    │
└──────────────┬─────────────────────────┬───────────────┘
               │                         │
     ┌─────────▼────────┐      ┌─────────▼───────────┐
     │   RDKit Python   │      │ Model Provider Port │
     │  Conformers / FF │      │  (Protocol boundary)│
     └──────────────────┘      └─────────┬───────────┘
                                         │
                    ┌────────────────────┼───────────────────┐
                    │                    │                   │
             ┌──────▼──────┐      ┌──────▼──────┐     ┌──────▼──────┐
             │ Mock Engine │      │ HTTP Client │     │ Unavailable │
             │  (Fixtures) │      │(Owner Model)│     │    State    │
             └─────────────┘      └─────────────┘     └─────────────┘
```

## 2. API Contract & Data Normalization

All molecule and reaction payloads adhere to stable, versioned schemas:
- `MolecularInput`: Normalized chemical input container supporting SMILES, name, formula, or uploaded structure.
- `MolecularStructurePayload`: Cartesian 3D coordinates, CPK atom records, and bond orders.
- `ReactionResult`: Normalized output containing reaction equation, product structures, atom-by-atom mapping matrix, bond changes (formed, broken, order changed), trajectory frames, and thermochemical metrics.

## 3. Extensibility for Machine Learning Models

The backend utilizes Python `Protocol` interfaces (`ReactionModelProvider`). To integrate the owner's future ML model:
1. Configure `MODEL_PROVIDER=http` and `MODEL_API_BASE_URL` in `.env`.
2. The `HttpReactionModelProvider` adapter handles outbound authorization, timeout bounds, and schema adaptation automatically.

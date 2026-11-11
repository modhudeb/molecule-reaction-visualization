# Molecular Reaction Workbench

> **Interactive 3D Chemical Reaction Simulation, Atom Mapping & Pathway Visualization Suite**

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.12-blue.svg)
![React](https://img.shields.io/badge/react-18-cyan.svg)
![Three.js](https://img.shields.io/badge/Three.js-WebGL-emerald.svg)
![RDKit](https://img.shields.io/badge/RDKit-2026.9-violet.svg)

---

## 🔬 Product Overview

**Molecular Reaction Workbench** is a modern scientific web application for drawing/entering chemical reactants, generating energy-minimized 3D conformers, submitting reaction simulations through an extensible API boundary, and visualizing reaction pathways, atom-to-atom correspondence, and thermochemical metrics.

### Key Capabilities

- **3D Molecular Visualization:** High-performance Three.js WebGL scene supporting Ball & Stick, Spacefill (van der Waals), Stick, and Wireframe representations with interactive atom hover inspection and damping orbit controls.
- **2D Chemical Sketcher:** In-browser canvas editor for drawing custom chemical structures, placing atoms (C, N, O, S, P, halogens), and cycling single/double/triple bonds.
- **RDKit Cheminformatics:** Canonical SMILES validation, sanitization, formula computation, and 3D conformer embedding via ETKDGv3 with UFF/MMFF94 force field optimization.
- **Pluggable Reaction Model API Boundary:** Clean provider interface (`ReactionModelProvider`) decoupling the workbench from future ML models. Includes a deterministic mock provider with verified reaction trajectories (Diels-Alder, Fischer Esterification, SN2 substitution), an HTTP adapter for external model APIs, and an explicit unavailable mode.
- **Real-Time Job Orchestration:** Asynchronous job lifecycle with Server-Sent Events (SSE) streaming progress and polling fallback.
- **Timeline Pathway Player:** Scrub, play, and step through reaction coordinates, clearly distinguishing between physically calculated Intrinsic Reaction Coordinates (IRC) and illustrative mechanism stages.
- **Scientific Honesty:** Preserves units, stereochemistry, and computational provenance.

---

## 🚀 Quick Start (Local Development)

### Prerequisites

- Node.js 18+ and npm
- Python 3.12+

### One-Command Startup (Recommended)

Run the single root script to start both the FastAPI backend and Vite frontend with automatic port checks and graceful shutdown on `Ctrl+C`:

```bash
./start.sh
```

- **Frontend**: [http://127.0.0.1:5173](http://127.0.0.1:5173)
- **Backend API**: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- **Interactive OpenAPI Docs**: [http://127.0.0.1:8000/api/v1/docs](http://127.0.0.1:8000/api/v1/docs)
- **Health check**: [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health)

---

### Manual Step-by-Step Startup

#### 1. Start the Backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt rdkit
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Backend API will be running at `http://localhost:8000`
- Interactive OpenAPI Docs: `http://localhost:8000/api/v1/docs`
- Health check: `http://localhost:8000/api/v1/health`

### 2. Start the Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend application will be running at `http://localhost:5173`

---

## 🧪 Testing

### Backend Test Suite
```bash
cd backend
./venv/bin/pytest
```
Tests cover:
- Health and capabilities endpoints
- SMILES validation and sanitization
- Compound name lookup and PubChem integration
- 3D conformer generation
- Diels-Alder, Fischer Esterification, and SN2 substitution fixtures
- Job cancellation and retry
- Model provider adapters

### Frontend Build & Typecheck
```bash
cd frontend
npm run build
```

---

## 🐳 Docker Deployment

To launch PostgreSQL, backend API, and frontend in Docker:

```bash
docker-compose -f infra/docker-compose.yml up --build
```

---

## 🏛️ Architecture & Integration

See documentation in `docs/`:
- `docs/architecture.md`: System design, data contracts, and component responsibilities.
- `docs/model-api-contract.md`: Specification for machine-learning engineers to connect external reaction models.

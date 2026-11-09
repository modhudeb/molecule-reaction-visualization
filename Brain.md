# Antigravity Master Prompt — Molecular Reaction Workbench

> **Purpose:** Build a polished, production-minded web application for entering chemical reactants, generating and inspecting 3D molecular structures, submitting reaction-prediction/simulation requests through a replaceable API boundary, and visualizing returned products and reaction pathways.
>
> **Important boundary:** The machine-learning/reaction-prediction model will be developed separately by the owner later. Do **not** build, train, fine-tune, or pretend to implement that model now. Build a clean API integration layer and a realistic mock provider for development. When the owner's model API becomes available, it must be possible to connect it by configuration and a small adapter—not by rewriting the application.

**Research snapshot:** 9 November 2026. Before installing dependencies, verify the latest stable versions and compatibility from official documentation and repository release pages. Do not blindly use `latest`, alpha, canary, or incompatible package combinations.

---

# 1. Your role and working rules

Act as a senior full-stack engineer, scientific-software architect, product designer, and QA engineer.

1. First inspect the existing repository, files, package manager, conventions, and current implementation. Preserve useful existing work.
2. If the repository is empty, create a clean monorepo structure as specified below.
3. Make sensible decisions independently. Do not stop to ask about minor design or implementation details.
4. Work in small, verifiable phases. After each phase, run the relevant tests, type checks, linting, and build; fix failures before moving on.
5. Do not only produce a plan or mockup. Implement the working application.
6. Do not leave dead buttons, fake interactions, placeholder links, or TODO-only core features.
7. Never invent scientific results. Clearly distinguish real computed data, data returned by a model API, user-provided data, and demo/mock data.
8. Keep the frontend and backend independently runnable.
9. Keep the model API integration replaceable and disabled by default until configured.
10. Document every environment variable, setup command, API contract, and known limitation.

---

# 2. Product vision

Build a web application provisionally named **Molecular Reaction Workbench**.

A user should be able to:

- Search for a chemical by name, formula, or SMILES.
- Draw or edit a molecule using a chemical structure editor.
- Add multiple reactants and optionally specify catalysts, solvents, temperature, pressure, pH, and other conditions.
- Generate a valid 3D conformer for supported small molecules.
- Inspect, rotate, zoom, select atoms, and explore bonds in a smooth 3D viewer.
- Submit a reaction request to a pluggable reaction-model API.
- See job progress and useful status updates without freezing the page.
- View returned product candidates, reaction equations, atom mapping, bond changes, and any available pathway/trajectory data.
- Play, pause, scrub, and inspect a reaction animation **only when valid frame/trajectory data is available**.
- Inspect scientific metadata, provenance, limitations, and downloadable results.

This is a scientific workbench, not a generic chatbot and not merely a decorative chemistry animation.

## Scientific honesty rules

- Generating a 3D conformer is not the same as simulating a chemical reaction.
- A predicted product is not proof that the reaction occurs.
- A smooth animation must not be presented as a physically calculated trajectory unless the backend/model supplies valid trajectory frames with provenance.
- If no model API is configured, show an explicit **Model not connected** state and offer a clearly labeled demo mode. Never silently replace missing model output with invented chemistry.
- Do not label arbitrary geometry interpolation as molecular dynamics, a transition state, a reaction mechanism, or a quantum-chemistry result.
- If the model returns only reactant/product structures and atom mapping, the frontend may show a clearly labeled **illustrative bond-change animation**, not a physically accurate trajectory.
- Preserve units, charge, stereochemistry, atom mapping, and provenance wherever supplied.

---

# 3. Recommended architecture

Use a separated frontend/backend architecture.

```text
molecular-reaction-workbench/
├── frontend/
├── backend/
├── docs/
├── infra/
├── .env.example
├── README.md
└── ANTIGRAVITY_MASTER_PROMPT.md
```

## Frontend

Preferred stack:

- React + TypeScript.
- Vite for the application build/dev server (this is primarily an interactive scientific workbench, so a client application is appropriate).
- Tailwind CSS for styling.
- shadcn/ui and Radix primitives for accessible interface components. Use only components that improve usability; avoid a generic component-library appearance.
- React Router for routes.
- TanStack Query for server state, caching, retries, and request lifecycle.
- Zustand for lightweight global workbench state.
- React Hook Form + Zod for forms and runtime validation.
- React Three Fiber + Three.js + `@react-three/drei` for custom atom/bond scenes, interaction, camera controls, and carefully controlled animation.
- 3Dmol.js as a molecular-format viewer option for PDB/SDF/MOL2/XYZ and related formats.
- Mol* as an optional advanced viewer for macromolecules and large structures/trajectories. Do not force Mol* into the small-molecule editor if it adds unnecessary complexity.
- Ketcher (`ketcher-react`, `ketcher-core`, and the compatible standalone package) for 2D chemical structure drawing/editing. Verify the currently supported integration and browser requirements before implementation.
- RDKit.js (`@rdkit/rdkit`) in a Web Worker for client-side SMILES parsing/validation and 2D depiction where appropriate. Do not block the main UI thread with WASM chemistry work.
- Vitest + React Testing Library for unit/component tests; Playwright for end-to-end tests.

### Frontend integration guidance

Do not try to make one visualization library do everything:

- **Ketcher:** 2D molecular drawing/editing and reaction sketching.
- **RDKit.js:** browser-side cheminformatics helpers and 2D depiction/validation.
- **3Dmol.js:** practical molecular file viewing.
- **React Three Fiber:** custom, highly polished atom/bond scene and timeline-controlled visual effects.
- **Mol*:** optional path for macromolecules and large trajectory/structure data.

Create a viewer abstraction so that the application can swap viewers without rewriting the workbench:

```ts
interface MolecularViewerAdapter {
  loadStructure(input: MolecularStructurePayload): Promise<void>;
  setRepresentation(mode: "ball-and-stick" | "stick" | "spacefill" | "wireframe"): void;
  selectAtoms(atomIds: string[]): void;
  setFrame?(frameIndex: number): void;
  resetCamera(): void;
  dispose(): void;
}
```

Use only the viewer capabilities actually supported by the chosen implementation. Keep molecular data separate from rendering objects.

## Backend

Preferred stack:

- Python 3.12+ (select a version supported by all chosen chemistry packages).
- FastAPI.
- Pydantic v2 for request/response schemas.
- SQLAlchemy 2.x + Alembic.
- PostgreSQL for users, projects, molecules, reaction jobs, job events, and metadata.
- Redis for caching and job coordination.
- Celery workers for long-running chemistry/model jobs. Use a separate worker process; do not run expensive computations inside the API request process.
- HTTPX AsyncClient for calls to external model APIs, with connection pooling, explicit timeouts, and bounded retries.
- RDKit Python for molecule parsing, sanitization, canonicalization, descriptors, conformer generation, and structure serialization where supported.
- PubChem PUG REST as an optional chemical-name/identifier lookup provider. Respect rate limits, cache responses, and make the provider replaceable.
- Open Babel may be used as an optional conversion tool for formats not handled by RDKit. Do not add it unless a real format requirement justifies it.
- pytest + HTTPX TestClient/ASGI transport for backend tests.
- Ruff for linting/formatting and mypy or pyright if practical.

Use FastAPI's OpenAPI schema as the source of truth for API documentation. Generate or maintain typed frontend API bindings from the OpenAPI schema rather than hand-maintaining duplicated request/response types.

### Long-running work

Reaction prediction, conformer generation at scale, quantum calculations, and MD are not normal short HTTP requests.

Use this lifecycle:

1. Client submits a request.
2. API validates and persists it.
3. API returns `202 Accepted` with a `job_id`.
4. A worker processes the job.
5. The frontend receives progress through Server-Sent Events (SSE), with polling fallback.
6. Client fetches final structured results after completion.

Use WebSockets only if true bidirectional communication is needed. For one-way progress updates, prefer SSE. Support reconnects and event IDs where practical.

---

# 4. Core product experience and pages

Build a cohesive application with the following routes.

## 4.1 Landing page (`/`)

A premium scientific-software landing page:

- Clear product statement: **Explore chemical reactions in 3D.**
- Short explanation of the workflow.
- One strong CTA: **Open Workbench**.
- A visually impressive but lightweight molecular scene in the hero area.
- Feature sections: molecular input, 3D structures, reaction API, pathway visualization, reproducible results.
- No fabricated customer logos, claims, accuracy metrics, or scientific endorsements.
- Responsive layout and reduced-motion support.

## 4.2 Workbench (`/workbench`)

This is the main product.

Suggested desktop layout:

```text
┌────────────────────────────────────────────────────────────────────┐
│ Header: Logo | Project | Save | API status | Profile               │
├───────────────┬──────────────────────────────────┬─────────────────┤
│ Reactants     │                                  │ Conditions      │
│               │         3D MOLECULAR VIEW         │                 │
│ + Add input   │                                  │ Temperature     │
│               │                                  │ Pressure        │
│ Reactant A    │                                  │ Solvent         │
│ Reactant B    │                                  │ Catalyst        │
│               │                                  │                 │
│ Draw / SMILES │                                  │ Run reaction    │
├───────────────┴──────────────────────────────────┴─────────────────┤
│ Timeline / Job progress / Reaction stages                          │
└────────────────────────────────────────────────────────────────────┘
```

The layout must adapt intelligently on tablets and phones. On small screens, use tabs or drawers rather than shrinking all panels.

### Reactant input panel

Each reactant card should support:

- Compound name.
- SMILES.
- Optional molecular formula.
- Optional InChI/InChIKey.
- Search/resolve action.
- Draw/edit action opening Ketcher.
- Quantity/coefficient input if relevant.
- Structure validity state.
- Clear/remove action.
- Expandable details.

Allow the user to add/remove reactants. Do not assume every reaction has exactly two reactants.

Support at least these input paths:

1. SMILES input.
2. Compound-name lookup using PubChem provider (when available).
3. Ketcher structure editor output.
4. Upload of supported structure files (at minimum SDF/MOL; validate size and file type).

Do not treat a formula alone as enough to uniquely reconstruct a structure when isomers are possible. Explain ambiguity and ask the user to provide a structure or select a database match.

### Conditions panel

Provide optional, typed inputs:

- Temperature with unit (K or °C).
- Pressure with unit (Pa, bar, atm).
- Solvent (free text or resolved compound).
- Catalyst(s).
- pH when relevant.
- Reaction time when relevant.
- Other conditions as structured key/value metadata.

Do not make every field mandatory. The backend must preserve units and pass only supported fields to the model provider.

### 3D viewer

Provide:

- Smooth orbit, pan, zoom, reset camera.
- Atom selection and hover details.
- Atom labels toggle.
- Bond visibility and representation modes.
- Background/theme controls.
- Fit-to-structure.
- Loading and empty states.
- Error boundary and WebGL fallback.
- Fullscreen mode.
- Accessible non-3D structure summary for keyboard/screen-reader users.

Atom colors should follow a recognizable CPK-style scheme, but allow a legend and do not rely on color alone. Show element symbols and atom IDs when selected.

Do not re-create the entire UI when the molecule changes. Keep the viewer mounted where possible and update its molecular scene data.

### Reaction run flow

Before submission:

- Validate all reactants.
- Show the resolved molecular structures and identifiers.
- Confirm conditions.
- Explain if the configured model provider is unavailable.
- Disable duplicate submissions while the request is in progress.
- Use an idempotency key for submission where practical.

After submission:

- Display job state: queued, preparing, predicting, simulating, assembling results, completed, failed, or cancelled.
- Show progress only when the backend reports a meaningful value. Do not invent percentage completion.
- Show human-readable stage labels and logs.
- Allow cancellation if the worker/provider supports it.
- Allow retry after a failure.
- Preserve the user's work if the connection drops.

### Results panel

When a real provider returns results, display:

- Balanced reaction equation if supplied/validated.
- Product candidates.
- Product structures and identifiers.
- Reaction atom mapping if available.
- Bond changes: formed, broken, order changed.
- Model-provided scores with clear explanation of their meaning.
- Energy values with units and provenance, only if returned.
- Conditions used.
- Warnings and unsupported assumptions.
- Model name/version and timestamp.
- Download actions for JSON and supported molecular structure formats.

Do not manufacture a confidence score, energy barrier, yield, or reaction rate.

### Timeline and animation

Use a timeline with play/pause, scrub, speed control, and step navigation.

Support two different visual modes:

1. **Trajectory mode:** only when the provider returns valid time-indexed coordinates/frames and metadata.
2. **Bond-change illustration:** when atom mapping and product structures are returned but no physical trajectory is available. Label it explicitly as illustrative.

The viewer must interpolate only between valid supplied frames for trajectory mode. For illustrative mode, use a restrained explanatory transition and never label it molecular dynamics or a computed mechanism.

---

# 5. Molecular data contracts

Use stable, versioned schemas. Keep raw provider payloads in a controlled result artifact, but expose normalized application schemas to the frontend.

Suggested TypeScript/Pydantic-equivalent structures:

```ts
type MolecularInput = {
  inputId: string;
  role: "reactant" | "catalyst" | "solvent" | "reagent";
  displayName?: string;
  inputType: "smiles" | "name" | "molfile" | "sdf" | "inchi";
  inputValue: string;
  coefficient?: number;
  resolved?: {
    canonicalSmiles?: string;
    isomericSmiles?: string;
    inchi?: string;
    inchikey?: string;
    molecularFormula?: string;
    molecularWeight?: number;
    source?: string;
    sourceId?: string;
  };
};

type AtomRecord = {
  atomId: string;
  element: string;
  x: number;
  y: number;
  z: number;
  formalCharge?: number;
  isotope?: number;
  aromatic?: boolean;
  mapNumber?: number;
};

type BondRecord = {
  bondId: string;
  atomId1: string;
  atomId2: string;
  order: number;
  aromatic?: boolean;
  stereo?: string;
};

type MolecularStructurePayload = {
  structureId: string;
  format: "json-atoms-bonds" | "sdf" | "mol" | "xyz" | "pdb";
  atoms?: AtomRecord[];
  bonds?: BondRecord[];
  content?: string;
  canonicalSmiles?: string;
  formula?: string;
  charge?: number;
  coordinateUnits?: "angstrom";
  provenance: {
    source: "rdkit" | "pubchem" | "model_api" | "user_upload" | "demo";
    toolVersion?: string;
    createdAt: string;
  };
};

type ReactionConditions = {
  temperature?: { value: number; unit: "K" | "C" };
  pressure?: { value: number; unit: "Pa" | "bar" | "atm" };
  solventIds?: string[];
  catalystIds?: string[];
  ph?: number;
  duration?: { value: number; unit: "s" | "min" | "h" };
  additional?: Record<string, string | number | boolean>;
};

type ReactionJobStatus =
  | "queued"
  | "preparing"
  | "predicting"
  | "simulating"
  | "assembling"
  | "completed"
  | "failed"
  | "cancelled";

type ReactionFrame = {
  frameIndex: number;
  time?: number;
  timeUnit?: "fs" | "ps" | "ns";
  atoms: AtomRecord[];
};

type ReactionResult = {
  resultId: string;
  reactionEquation?: string;
  products: Array<{
    productId: string;
    name?: string;
    formula?: string;
    smiles?: string;
    structure: MolecularStructurePayload;
    coefficient?: number;
  }>;
  atomMapping?: Array<{
    reactantAtomId: string;
    productAtomId?: string;
    status: "retained" | "transformed" | "removed" | "unknown";
  }>;
  bondChanges?: Array<{
    atomId1: string;
    atomId2: string;
    change: "formed" | "broken" | "order_changed";
    beforeOrder?: number;
    afterOrder?: number;
  }>;
  trajectory?: {
    kind: "computed_trajectory";
    frames: ReactionFrame[];
    timeStep?: number;
    timeUnit?: "fs" | "ps" | "ns";
    provenance: string;
  };
  illustrativeStages?: Array<{
    label: string;
    description?: string;
    structures: MolecularStructurePayload[];
  }>;
  metrics?: Array<{
    name: string;
    value: number;
    unit: string;
    method?: string;
    provenance?: string;
  }>;
  warnings: string[];
  provenance: {
    provider: string;
    modelName?: string;
    modelVersion?: string;
    generatedAt: string;
    sourceJobId: string;
  };
};
```

Adapt schemas carefully after reviewing actual selected libraries. Do not blindly copy these illustrative types if a better normalized design is needed. Define a formal schema version and document it.

---

# 6. Model API boundary — build this now, connect the real model later

This is a critical requirement.

Create a provider abstraction in the backend:

```py
from typing import Protocol

class ReactionModelProvider(Protocol):
    async def predict_reaction(self, request: "ReactionModelRequest") -> "ReactionModelResponse":
        ...

    async def health(self) -> "ProviderHealth":
        ...
```

Implement:

- `MockReactionModelProvider`: development-only, deterministic, explicitly marked as mock/demo. It must not invent arbitrary chemistry. It may return a fixture for a known demonstration reaction, or return a controlled `not_implemented` response.
- `HttpReactionModelProvider`: configurable adapter that calls the owner's future API.
- `UnavailableReactionModelProvider`: clear disabled state when no provider is configured.

Configuration:

```env
MODEL_PROVIDER=mock
MODEL_API_BASE_URL=
MODEL_API_KEY=
MODEL_API_VERSION=v1
MODEL_API_TIMEOUT_SECONDS=120
MODEL_API_HEALTH_PATH=/health
MODEL_API_PREDICT_PATH=/predict
MODEL_API_AUTH_HEADER=Authorization
MODEL_API_AUTH_SCHEME=Bearer
```

Never hardcode the model URL, token, model name, or request-specific assumptions in frontend code.

## Expected future model API contract

Define and document an initial contract that can be adjusted once the owner's model is ready.

### Request

`POST /v1/predict-reaction`

```json
{
  "schema_version": "1.0",
  "job_id": "server-generated-id",
  "reactants": [
    {
      "molecule_id": "r1",
      "canonical_smiles": "CCO",
      "structure": {
        "format": "sdf",
        "content": "..."
      },
      "coefficient": 1
    }
  ],
  "conditions": {
    "temperature": {"value": 298.15, "unit": "K"},
    "pressure": {"value": 1, "unit": "atm"},
    "solvents": [],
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

### Response

```json
{
  "schema_version": "1.0",
  "status": "completed",
  "provider": "owner-model",
  "model_name": "reaction-model",
  "model_version": "0.1.0",
  "products": [],
  "atom_mapping": [],
  "bond_changes": [],
  "trajectory": null,
  "metrics": [],
  "warnings": [],
  "provenance": {}
}
```

This is a contract proposal, not a claim that the owner's model already supports these fields. Document which fields are optional. Support a future asynchronous provider too: the adapter may submit a job, receive a provider job ID, poll its status, and fetch its result.

The frontend must communicate only with the application backend. Do not expose the model API key or call the private model endpoint directly from the browser.

---

# 7. Backend API endpoints

Implement and document a versioned REST API.

## Health and capabilities

- `GET /api/v1/health`
- `GET /api/v1/capabilities`
- `GET /api/v1/providers/model/health`

Capabilities should tell the frontend which features are enabled: structure generation, PubChem lookup, reaction model, trajectory playback, supported file formats, and demo mode.

## Molecules

- `POST /api/v1/molecules/resolve` — resolve name/SMILES/InChI and return normalized molecule data.
- `POST /api/v1/molecules/validate` — parse and validate input.
- `POST /api/v1/molecules/conformers` — generate 3D conformer(s) for supported molecules.
- `GET /api/v1/molecules/{molecule_id}` — retrieve stored molecule.
- `POST /api/v1/molecules/import` — import supported structure files.

Structure generation must be deterministic where possible and include method/version/provenance. Use RDKit's conformer generation and geometry optimization capabilities where appropriate. Do not imply that a force-field-minimized conformer is a quantum-optimized geometry.

## Reaction jobs

- `POST /api/v1/reactions` — validate and submit a reaction job; return `202` and `job_id`.
- `GET /api/v1/reactions/{job_id}` — retrieve job status and metadata.
- `GET /api/v1/reactions/{job_id}/events` — SSE progress stream.
- `GET /api/v1/reactions/{job_id}/result` — normalized result when complete.
- `POST /api/v1/reactions/{job_id}/cancel` — request cancellation.
- `POST /api/v1/reactions/{job_id}/retry` — retry eligible failed jobs.

Use consistent error envelopes:

```json
{
  "error": {
    "code": "INVALID_SMILES",
    "message": "The supplied SMILES could not be parsed.",
    "details": {},
    "request_id": "..."
  }
}
```

Use correct HTTP status codes, validation details, request IDs, pagination where needed, and rate limits for costly endpoints.

---

# 8. Persistence, jobs, and storage

Create database models for:

- User (authentication can be deferred, but keep ownership fields and boundaries ready).
- Project/workspace.
- Molecule.
- Reaction.
- ReactionJob.
- JobEvent.
- ReactionResult.
- Artifact/file metadata.

Store large SDF/XYZ/trajectory artifacts in object storage (S3-compatible storage such as MinIO in local development) rather than huge database text columns. Store artifact metadata, checksums, sizes, and access permissions in PostgreSQL.

Use Redis for cache and worker broker/result coordination as appropriate. Configure Celery task timeouts, retries, bounded concurrency, and separate queues for CPU-heavy chemistry and external model calls. Never run untrusted uploaded files directly as executable content.

Persist job state so that a browser refresh or temporary disconnect does not lose the job.

---

# 9. Visual design direction

The product should feel like a premium scientific instrument, not a generic admin dashboard.

## Visual language

- Clean, restrained, modern scientific UI.
- Dark molecular workspace is acceptable, but landing and settings pages should remain readable and accessible.
- Use neutral graphite/slate surfaces with one restrained accent color.
- Clear typography, consistent spacing, subtle borders, and carefully tuned contrast.
- The 3D viewport should be the visual centerpiece.
- Avoid excessive glassmorphism, neon gradients, glowing cards, random decorative charts, and oversized empty hero sections.
- Use motion to explain state changes, not as decoration.
- Respect `prefers-reduced-motion`.
- Use skeletons only for actual loading states.
- Every empty state should explain the next useful action.

## Interaction quality

- No layout shift when molecules/results load.
- Debounce search and validation.
- Keep the 3D canvas responsive and avoid unnecessary React rerenders.
- Use dynamic imports for heavy visualization/editor modules.
- Lazy-load 3D viewers and chemistry WASM modules.
- Load WASM asynchronously and show a useful loading state.
- Use Web Workers for RDKit.js or other CPU-heavy browser work.
- Dispose of WebGL resources, geometries, materials, workers, and WASM molecule handles when no longer needed.
- Use requestAnimationFrame-driven animation only while necessary; pause when hidden or offscreen.
- Avoid continuous expensive post-processing.
- Provide a fallback when WebGL is unavailable.
- Keep keyboard navigation, focus states, and accessible labels throughout.

---

# 10. Security and reliability

- Validate and sanitize all inputs on the backend, even if the frontend validates them first.
- Enforce upload size limits, file-type allowlists, and safe temporary-file handling.
- Never interpolate user-provided strings into shell commands.
- If invoking external chemistry binaries, use safe subprocess argument arrays, timeouts, isolated working directories, and resource limits.
- Keep secrets in environment variables or a secrets manager.
- Use CORS allowlists; do not use wildcard origins with credentials.
- Apply authentication/authorization before exposing private project/job data.
- Avoid logging API keys, uploaded molecular content, or sensitive headers.
- Add request IDs and structured logs.
- Handle model-provider timeouts, rate limits, invalid payloads, unavailable services, and partial results.
- Use bounded retries with exponential backoff and jitter for retryable provider errors only.
- Make job submission idempotent where possible.
- Add health/readiness endpoints for API, database, Redis, worker, and model provider.
- Document resource limits for computationally expensive jobs.

---

# 11. Testing and acceptance criteria

Do not consider the project complete until the following work.

## Frontend

- [ ] Landing page and workbench are responsive.
- [ ] User can add and remove multiple reactants.
- [ ] User can enter SMILES and receive clear validation.
- [ ] User can open Ketcher, draw a structure, and return its structure data to the workbench.
- [ ] User can resolve a compound name when the lookup provider is available.
- [ ] User can generate and inspect a 3D conformer for supported input.
- [ ] Viewer supports rotate, pan, zoom, reset, selection, and representation changes.
- [ ] User can specify reaction conditions with units.
- [ ] User can submit a job and see meaningful queued/running/completed/failed states.
- [ ] SSE reconnects or polling fallback works.
- [ ] Results panel renders optional fields safely.
- [ ] Trajectory mode is shown only for valid returned frames.
- [ ] Illustrative mode is clearly distinguished from a physical trajectory.
- [ ] No model output is fabricated when provider is disabled.
- [ ] All buttons and controls work.
- [ ] WebGL failure and reduced-motion states are handled.

## Backend

- [ ] Molecule parsing, sanitization, canonicalization, and invalid input handling are tested.
- [ ] 3D conformer generation is tested for supported molecules.
- [ ] Name lookup has timeout, rate limit handling, and caching.
- [ ] Reaction submission returns `202` and a durable job ID.
- [ ] Worker state persists across API restarts.
- [ ] SSE streams job events and supports reconnection.
- [ ] Mock, unavailable, and HTTP model providers are independently tested.
- [ ] Model API timeout, authentication failure, malformed response, and server error are handled.
- [ ] Results are normalized and schema-validated.
- [ ] Upload validation and artifact access are tested.
- [ ] API docs accurately describe all endpoints.

## End-to-end

Use Playwright to test the core happy path with a deterministic demo fixture:

1. Open workbench.
2. Add two reactants using valid demo inputs.
3. Generate structures.
4. Inspect both structures.
5. Set reaction conditions.
6. Submit a demo job.
7. Observe job progress.
8. View the clearly labeled demo result.
9. Play the available illustrative/trajectory sequence only according to the fixture's declared type.
10. Download the result JSON.

Also test missing provider, invalid SMILES, failed lookup, job failure, browser refresh during a job, and mobile layout.

---

# 12. Implementation phases

Build in this order. Do not try to implement the entire system in one giant component.

## Phase 0 — Repository and design foundation

- Inspect repository and toolchain.
- Set up frontend/backend directories.
- Establish linting, formatting, type checking, tests, environment examples, and README.
- Build the design system and responsive shell.

## Phase 1 — Workbench UI and molecule input

- Implement routes, header, panels, reactant cards, condition form, empty states.
- Integrate Ketcher.
- Add RDKit.js in a worker for parsing/validation and 2D depiction.
- Implement typed frontend state and API client.

## Phase 2 — Backend molecule services

- Implement FastAPI, schemas, database, migrations.
- Implement molecule resolve/validate endpoints.
- Integrate RDKit Python and optional PubChem provider.
- Generate conformers and return normalized structure payloads.
- Integrate structure viewing.

## Phase 3 — Job system and model adapter

- Implement Redis + Celery worker.
- Implement job lifecycle, persistence, events, SSE, cancellation/retry.
- Implement mock, unavailable, and HTTP model providers.
- Write and test the future model API contract.
- Do not implement the ML model itself.

## Phase 4 — Results and visualization

- Implement normalized results UI.
- Add atom mapping and bond-change display.
- Add trajectory and illustrative modes with strict provenance labels.
- Add timeline, playback, scrubbing, and result downloads.

## Phase 5 — Hardening

- Complete unit, integration, and Playwright tests.
- Optimize bundle splitting, WebGL rendering, and worker cleanup.
- Add error boundaries, security checks, logging, and observability.
- Verify local Docker Compose setup and document deployment.
- Perform an accessibility and responsive-design pass.

At the end of each phase, report:
- What was implemented.
- Files/modules created or changed.
- Commands run.
- Tests/build results.
- Known limitations.
- The next phase.

---

# 13. Suggested repository layout

Adapt this if the existing repository has a better convention, but keep clear boundaries.

```text
frontend/
  src/
    app/
    routes/
    components/
      layout/
      ui/
      molecule-input/
      molecular-viewer/
      reaction/
      timeline/
    features/
      molecules/
      reactions/
      projects/
    lib/
      api/
      schemas/
      utils/
    workers/
    styles/
  public/
  tests/

backend/
  app/
    api/v1/endpoints/
    core/
    db/
    models/
    schemas/
    services/
      chemistry/
      molecule_lookup/
      reaction_models/
      storage/
      jobs/
    workers/
    main.py
  migrations/
  tests/
  pyproject.toml

docs/
  architecture.md
  model-api-contract.md
  chemistry-data-provenance.md
  local-development.md
  deployment.md

infra/
  docker-compose.yml
```

---

# 14. Local development and delivery

Provide a Docker Compose development environment for:

- PostgreSQL.
- Redis.
- MinIO (if object storage is implemented).
- FastAPI.
- Celery worker.
- Frontend.

Provide commands for running frontend and backend independently without Docker too.

Create:

- `.env.example` with safe placeholder values only.
- `README.md` with exact setup instructions.
- API documentation through FastAPI OpenAPI.
- `docs/model-api-contract.md` for the future model endpoint.
- `docs/architecture.md` with component boundaries and data flow.
- A small set of explicitly labeled demo fixtures.

Do not commit `.env`, API keys, user data, generated large trajectories, or private model outputs.

---

# 15. GitHub projects and technical references

Use these projects as implementation references. Read their current README, docs, release notes, compatibility requirements, and licenses before integrating them. Do not copy code blindly.

## Chemistry and molecular editing

1. **RDKit** — cheminformatics, molecule parsing, canonical SMILES, conformers, descriptors.
   - https://github.com/rdkit/rdkit
   - https://github.com/rdkit/rdkit-js
   - RDKit.js is the official JavaScript/WASM distribution; its documentation recommends Web Workers for expensive work and explicit disposal of molecule handles.

2. **Ketcher** — embeddable web-based chemical structure editor, reaction drawing, atom/bond editing, stereochemistry, and structure export.
   - https://github.com/epam/ketcher
   - React integration: `ketcher-react`; standalone chemistry operations are available through its standalone provider, while remote mode uses Indigo service. Check the current package compatibility and setup.

3. **Indigo** — cheminformatics toolkit and service ecosystem related to Ketcher.
   - https://github.com/epam/Indigo
   - Apache-2.0 repository; includes molecule/reaction utilities and language bindings. Evaluate whether it is needed; do not add it automatically if Ketcher's standalone mode covers the MVP.

## Molecular visualization

4. **3Dmol.js** — WebGL molecular viewer supporting many molecular formats, representations, labels, atom selection, and surfaces.
   - https://github.com/3dmol/3Dmol.js
   - BSD-3-Clause.

5. **Mol\*** — high-performance molecular visualization toolkit for large structures and trajectories.
   - https://github.com/molstar/molstar
   - https://molstar.org/
   - Consider for macromolecular structures and advanced trajectory use cases.

6. **React Three Fiber** — React renderer for Three.js; useful for custom interactive molecular scenes.
   - https://github.com/pmndrs/react-three-fiber

7. **Drei** — helpers and abstractions for React Three Fiber.
   - https://github.com/pmndrs/drei

8. **NGL / MDsrv** — useful references for browser-based molecular dynamics trajectory viewing and remote trajectory delivery.
   - https://github.com/nglviewer/ngl
   - https://github.com/nglviewer/mdsrv

## Backend and workflow

9. **FastAPI** — API framework, OpenAPI, async endpoints, SSE, WebSockets.
   - https://github.com/fastapi/fastapi
   - Prefer SSE for one-way job progress updates; FastAPI's current documentation includes native SSE support. Use WebSockets only when bidirectional messaging is required.

10. **Celery** — distributed background task queue for long-running jobs.
    - https://github.com/celery/celery

11. **Prefect** — optional Python workflow orchestration with retries, state tracking, and monitoring. Consider only if reaction workflows become complex enough to justify it.
    - https://github.com/PrefectHQ/prefect

12. **Temporal Python SDK** — alternative durable workflow orchestration for long-running, failure-resilient processes. Evaluate against Celery/Prefect; do not introduce multiple orchestration systems in the MVP.
    - https://github.com/temporalio/sdk-python

13. **HTTPX** — async HTTP client for the future model API adapter.
    - https://github.com/encode/httpx

## Research conclusions

- Use Ketcher for chemical drawing rather than building a chemistry sketcher from scratch.
- Use RDKit for chemistry-aware parsing and conformer generation; keep browser-side RDKit work in a Worker.
- Use 3Dmol.js for a practical molecular-format viewer; use React Three Fiber for custom presentation and interactions. Consider Mol* for large/macromolecular structures and trajectories.
- Use FastAPI + a separate worker queue for compute-heavy tasks.
- Use SSE for progress streaming and polling as a fallback.
- Keep model inference behind a provider interface and a versioned backend API.
- Treat all chemistry output as provenance-bearing data, not just a rendered animation.

---

# 16. Final instruction

Start by inspecting the repository, then implement Phase 0 and Phase 1 first. Continue through the phases without waiting for further permission unless a genuine blocker requires a decision.

The final application must be visually polished, fast, responsive, maintainable, testable, and scientifically honest.

**The most important architectural constraint:** the owner's future ML model is an external service. Build the complete application shell, chemistry preprocessing, molecular visualization, job orchestration, normalized result handling, and a tested HTTP adapter now. Later, connecting the model should require setting the model API configuration and, if necessary, changing only the provider adapter—not redesigning the frontend or backend.

# Molecular Reaction Workbench — Advanced Upgrade Plan (`PLANS.md`)

> Grounded **Medium → Advanced** upgrade roadmap tailored to **drug / medicinal-chemistry reaction simulations** — built strictly on the existing `FastAPI + RDKit 2026.9.3 + Open Babel 3.2.1 + ASE 3.30.0 + React 19 + Three.js` provider boundaries without rewriting the application.
>
> All original recommendations and next-step ideas are written in **bold lines**.
> Work progresses sequentially through **Points 1 → 6**, one at a time.

---

## Status Checklist

- [x] **Point 1** — Drug-Likeness Input Prep: Tautomers & pH-Dependent Protonation
- [ ] **Point 2** — Real Forward Reaction Prediction & Retrosynthesis (Replacing `MockReactionModelProvider`)
- [ ] **Point 3** — Neural Atom-to-Atom Mapping & Reaction Center Detection
- [ ] **Point 4** — Reactive ML Interatomic Potentials (MLIPs) — Moving Past `EMT` & Static Conformer Guesswork
- [ ] **Point 5** — Real Transition-State & 3D Pathway Generation (Opt-In Heavy Tier)
- [ ] **Point 6** — Browser Client-Side Cheminformatics Upgrade (Minimal Complexity)

---

### 1. Drug-Likeness Input Prep: Tautomers & pH-Dependent Protonation

*Why it matters:* In medicinal chemistry, reaction sites depend heavily on which tautomer and protonation state actually exist at your `ConditionsPanel` pH (e.g., an amine `-NH₂` vs `-NH₃⁺`, or a carboxylic acid `-COOH` vs `-COO⁻` at physiological pH `7.4`).

* **Sources:**
  - **Dimorphite-DL** — GitHub: https://github.com/durrantlab/dimorphite_dl (open-source Python protomer enumeration for drug-like small molecules at target pH using RDKit)
  - **RDKit `rdMolStandardize` (`CanonicalTautomer`)** — Docs: https://www.rdkit.org/docs/source/rdkit.Chem.MolStandardize.rdMolStandardize.html
* **Ideas & Next Steps:**
  - **Wire `rdMolStandardize` tautomer canonicalization + optional `Dimorphite-DL` protonation right before reaction submission, reading the pH already captured in `ConditionsPanel.tsx` instead of hardcoding neutral species.**
  - **Return protomer microspecies as selectable candidates with their exact pH range and formal charge inside provenance, keeping the user's `rawInput` untouched.**

---

### 2. Real Forward Reaction Prediction & Retrosynthesis (Replacing `MockReactionModelProvider`)

*Why it matters:* Your `HttpReactionModelProvider` (`backend/app/services/reaction_models/http_provider.py`) is already built and waiting for a real engine.

* **Sources:**
  - **ASKCOS** (MIT Jensen Group) — GitHub: https://github.com/ASKCOS/ASKCOS | Paper: Tu et al., *“ASKCOS: an open source software suite for synthesis planning”*, *Acc. Chem. Res.* (2025), DOI: https://doi.org/10.1021/acs.accounts.5c00155
  - **AiZynthFinder** (AstraZeneca MolecularAI) — GitHub: https://github.com/MolecularAI/aizynthfinder | Paper: Genheden et al., *J. Cheminform.* 12, 70 (2020), DOI: https://doi.org/10.1186/s13321-020-00472-1
  - **IBM `rxn4chemistry` / Molecular Transformer** — GitHub: https://github.com/rxn4chemistry/rxn4chemistry
  - **Open Reaction Database (ORD)** — https://open-reaction-database.org/ | GitHub: https://github.com/open-reaction-database/ord-data
* **Ideas & Next Steps:**
  - **Run a separate lightweight FastAPI model microservice on `:8001` behind the existing `MODEL_PROVIDER=http` slot so your core workbench stays fast and dependency-light.**
  - **Start with single-step forward prediction (ASKCOS / Molecular Transformer) for synthesis checks, then add an opt-in "Retrosynthesis Route" tab backed by `AiZynthFinder` MCTS starting from a single target drug SMILES.**
  - **Use ORD (`ord-data`) reaction records as your verified benchmark suite instead of hand-crafted static fixtures, preserving ORD IDs in `provenance.source_record_url`.**

---

### 3. Neural Atom-to-Atom Mapping & Reaction Center Detection

*Why it matters:* You cannot animate accurate bond-forming/bond-breaking trajectories or detect drug regioselectivity without reliable atom mapping.

* **Sources:**
  - **RXNMapper** (IBM Research) — GitHub: https://github.com/rxn4chemistry/rxnmapper | Paper: Schwaller et al., *“Extraction of organic chemistry grammar from unsupervised learning of chemical reactions”*, *Sci. Adv.* 7(15), eabe4166 (2021), DOI: https://www.science.org/doi/10.1126/sciadv.abe4166
  - **CGRtools / `chython`** (Condensed Graph of Reaction formalism) — PyPI: https://pypi.org/project/chython/
* **Ideas & Next Steps:**
  - **Insert `RXNMapper` as a mandatory post-step after forward prediction so `atomMapping[]` and `bondChanges[]` in `ResultsView.tsx` are computed rather than empty arrays.**
  - **Pass each trajectory frame's own bond list (or CGR-derived forming/breaking bond orders) into `MoleculeViewer3D.tsx` so reactant and transition-state frames never display `products[0]` bonds on top of breaking bonds.**

---

### 4. Reactive ML Interatomic Potentials (MLIPs) — Moving Past `EMT` & Static Conformer Guesswork

*Why it matters:* Standard `EMT` in `ase_provider.py` only covers 7 FCC metals (`Al, Cu, Ag, Au, Ni, Pd, Pt`), and non-reactive potentials (like equilibrium-only MLIPs) slide downhill instead of finding reaction barriers. **2025 changed this dramatically** with open reactive datasets and potentials that plug **straight into your existing ASE `Calculator` interface**.

* **Sources:**
  - **AIMNet2 & AIMNet2-rxn** (neutral, charged, organic, element-organic, & millions-of-pathways reactive potential) — GitHub: https://github.com/isayevlab/aimnetcentral | *Chemical Science* 16, 10228–10244 (2025), DOI: https://doi.org/10.1039/D4SC08572H | *AIMNet2-rxn* ChemRxiv (2025), DOI: https://doi.org/10.26434/chemrxiv-2025-hpdmg
  - **OMol25 (Open Molecules 2025) & UMA** (Meta FAIR, 100M+ ωB97M-V/def2-TZVPD DFT calculations covering small molecules, biomolecules, metal complexes up to 350 atoms) — GitHub: https://github.com/facebookresearch/fairchem | Preprint: https://arxiv.org/abs/2505.08762
  - **MACE-OFF23** — Preprint: https://arxiv.org/abs/2312.15211
  - **RGD1** (176k+ DFT reaction paths benchmark) — *Nature Scientific Data* 10, 145 (2023), DOI: https://doi.org/10.1038/s41597-023-02043-z | GitHub: https://github.com/Savoie-Research-Group/EGAT
* **Ideas & Next Steps:**
  - **Extend `ASECalculatorProvider`'s capability registry (do NOT replace ASE!) with optional plug-in entries for `AIMNet2` / `AIMNet2-rxn` (charged + neutral organic drug reactions) and `UMA` (OMol25), keeping them strictly disabled when weights/GPU aren't installed.**
  - **Because both expose ASE `Calculator` objects, the exact same `BFGS` / `NEB` optimization, energy/force validation, and provenance contract you already built works unchanged — just record `calculator="AIMNet2-rxn (MLIP, not DFT)"`.**

---

### 5. Real Transition-State & 3D Pathway Generation (Opt-In Heavy Tier)

*Why it matters:* Drug reaction barriers (`ΔG‡`), regioselectivity, and real IRC movies need either semi-empirical QM or generative TS guessing verified by a reactive potential.

* **Sources:**
  - **autodE** (automated reaction profiles & TS searches wrapping `xTB`/`CREST`) — GitHub: https://github.com/duartegroup/autodE | Paper: Young et al., *Angew. Chem. Int. Ed.* 60(8), 4266–4274 (2021), DOI: https://doi.org/10.1002/anie.202011941
  - **easyxtb / GFN2-xTB & CREST** — GitHub: https://github.com/duartegroup/autodE & `xtb` docs: https://xtb-docs.readthedocs.io/en/latest/path.html
  - **OA-ReactDiff** (object-aware SE(3) diffusion TS generator) — GitHub: https://github.com/chenruduan/OAReactDiff
  - **React-OT** (optimal-transport flow matching for TS generation) — https://openreview.net/forum?id=react-ot
* **Ideas & Next Steps:**
  - **Add a toggleable "Compute Real Barrier / Pathway (Slow)" option in your existing `job_manager.py` SSE pipeline rather than blocking fast lookups: first propose a 3D TS guess (`OA-ReactDiff` / `React-OT` or `autodE` guess), then refine & run IRC using `AIMNet2-rxn` or `GFN2-xTB`.**
  - **Reuse `job_manager.py`'s existing SSE event streaming to stream live SCF/NEB/BFGS optimization frames directly into `MoleculeViewer3D.tsx`, clearly labeled `computed_trajectory` vs `illustrative_animation`.**

---

### 6. Browser Client-Side Cheminformatics Upgrade (Minimal Complexity)

* **Sources:**
  - **RDKit.js (WASM)** — GitHub: https://github.com/rdkit/rdkit-js (instant browser-side SMILES validation & 2D SVG rendering)
  - **Ketcher** (EPAM open-source web chemical & reaction sketcher) — GitHub: https://github.com/epam/ketcher
* **Ideas & Next Steps:**
  - **Keep your custom Three.js viewer (it already handles Wireframe, Ball & Stick, unit-cell boxes, element legends, and pan/zoom cleanly with zero extra 3D bundle weight).**
  - **When you outgrow the canvas sketcher (`StructureSketcherModal.tsx`), swap only the modal body for `Ketcher` + optional `RDKit.js` instant validation so users can draw full stereochemical drug reactions and metal complexes with zero server round-trips.**

---

## Recommended Phased Execution Order (Low Risk → High Power)

1. **Standardize + `Dimorphite-DL` protomers wired to `ConditionsPanel` pH (stays inside existing Python backend, no GPU).**
2. **Add `RXNMapper` + frame-level bond lists for accurate atom mapping and trajectory animations.**
3. **Stand up `:8001` forward-prediction microservice (`ASKCOS` / `Molecular Transformer`) behind `HttpReactionModelProvider`, benchmarked on `ORD`.**
4. **Register optional `AIMNet2-rxn` (or `GFN2-xTB` via `autodE`) inside `ASECalculatorProvider` for real neutral/charged organic drug barriers & relaxed pathways.**
5. **Opt-in `OA-ReactDiff` / `React-OT` TS-guess acceleration + `Ketcher` sketcher upgrade.**

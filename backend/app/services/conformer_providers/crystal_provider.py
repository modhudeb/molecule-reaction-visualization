"""Experimental & DFT Crystal Structure Provider.

Retrieves real 3D solid-state crystal unit cells for inorganic salts, oxides,
minerals, and metal-containing compounds where single-molecule conformer
engines (PubChem3D, RDKit, Open Babel) are not physically applicable:

1. Crystallography Open Database (COD) — experimental X-ray/neutron CIF files,
   parsed using ASE (ase.io.read).
2. Materials Project OPTIMADE API (free, no API key) — DFT-relaxed periodic
   crystal structures used when COD has no matching entry or resets/times out.

Docs:
- COD: https://www.crystallography.net/cod/
- OPTIMADE: https://www.optimade.org/
"""

import datetime
import io
import logging
import math
import re
import time
from typing import Dict, List, Optional, Tuple
import httpx

from app.core.config import settings
from app.schemas.molecular import (
    AtomRecord,
    BondRecord,
    ConformerRequest,
    MolecularStructurePayload,
    StructureProvenance,
    ValidationMetadata,
)
from app.services.chemistry.elements import (
    parse_formula_counts as _parse_formula_counts,
    reduce_formula_counts,
)
from app.services.conformer_providers.ase_provider import EMT_SUPPORTED_ELEMENTS as EMT_METALS
from app.services.conformer_providers.base import ConformerResult

logger = logging.getLogger(__name__)

try:
    import ase
    from ase import Atoms
    from ase.data import atomic_numbers, covalent_radii
    from ase.geometry import get_duplicate_atoms
    from ase.io import read as ase_read
    from ase.neighborlist import NeighborList, natural_cutoffs
    ASE_IO_AVAILABLE = True
    ASE_VERSION = getattr(ase, "__version__", "unknown")
except ImportError:
    ASE_IO_AVAILABLE = False
    ASE_VERSION = "none"

# Elements commonly handled as single covalent organic molecules by PubChem3D / RDKit
# Note: "Si" is intentionally excluded so SiO2 / silicates resolve to real crystal unit cells.
ORGANIC_COVALENT_ELEMENTS = {"H", "C", "N", "O", "F", "P", "S", "Cl", "Br", "I"}
MAX_DISPLAY_ATOMS = 120
MIN_INTERATOMIC_DISTANCE_ANGSTROM = 0.5
_CRYSTAL_CACHE_TTL_SEC = 1800
_CRYSTAL_CACHE: Dict[str, Tuple[float, Optional[MolecularStructurePayload]]] = {}
_POLYATOMIC_CENTERS = {"S", "P", "N", "C", "B", "Si", "Se", "As", "Cl", "Br", "I"}


def _reduced_formula_forms(counts: Dict[str, int]) -> Tuple[str, str, List[str]]:
    """Return (optimade_reduced_formula, cod_spaced_formula, sorted_elements)."""
    reduced = reduce_formula_counts(counts)
    sorted_els = sorted(reduced.keys())

    opt_parts = [f"{el}{reduced[el] if reduced[el] > 1 else ''}" for el in sorted_els]
    cod_parts = [f"{el}{reduced[el] if reduced[el] > 1 else ''}" for el in sorted_els]
    return "".join(opt_parts), " ".join(cod_parts), sorted_els


def _is_crystal_candidate(request: ConformerRequest) -> bool:
    """Return True when the input represents an inorganic, ionic, or metal-containing solid."""
    # Explicit crystal request always qualifies
    if request.preferredProvider == "crystal":
        return bool(request.formula or request.smiles)

    formula = (request.formula or "").strip()
    smiles = (request.smiles or "").strip()

    counts = _parse_formula_counts(formula) if formula else None
    if counts:
        # Pure single-element atoms or pure EMT metal/alloy clusters go to Periodic Table / ASE EMT
        if len(counts) == 1 and sum(counts.values()) == 1:
            return False
        if "." not in smiles and all(el in EMT_METALS for el in counts):
            return False
        # Any compound containing a non-organic/metal element (Cu, Fe, Na, Zn, Ca, Ti, Ag, etc.)
        if any(el not in ORGANIC_COVALENT_ELEMENTS for el in counts):
            return True

    # Multi-component ionic/salt SMILES containing non-organic ions
    if "." in smiles:
        tokens = set(re.findall(r"\[?([A-Z][a-z]?)", smiles))
        if any(el not in ORGANIC_COVALENT_ELEMENTS for el in tokens):
            return True

    return False


def _has_overlapping_atoms(atoms: List[AtomRecord], min_dist: float = MIN_INTERATOMIC_DISTANCE_ANGSTROM) -> bool:
    """Return True if any two atoms are closer than min_dist or have non-finite coordinates."""
    n = len(atoms)
    for i in range(n):
        a = atoms[i]
        if not (math.isfinite(a.x) and math.isfinite(a.y) and math.isfinite(a.z)):
            return True
        for j in range(i + 1, n):
            b = atoms[j]
            dx = a.x - b.x
            dy = a.y - b.y
            dz = a.z - b.z
            if dx * dx + dy * dy + dz * dz < min_dist * min_dist:
                return True
    return False


def _extract_valid_lattice(raw_cell) -> Optional[List[List[float]]]:
    """Validate a 3x3 lattice matrix (finite, non-degenerate) and round to 4 decimals."""
    if raw_cell is None:
        return None
    try:
        if len(raw_cell) != 3:
            return None
        mat: List[List[float]] = []
        for row in raw_cell:
            if len(row) != 3:
                return None
            vals = [float(v) for v in row]
            if not all(math.isfinite(v) for v in vals):
                return None
            mat.append(vals)
        (a1, a2, a3), (b1, b2, b3), (c1, c2, c3) = mat
        det = (
            a1 * (b2 * c3 - b3 * c2)
            - a2 * (b1 * c3 - b3 * c1)
            + a3 * (b1 * c2 - b2 * c1)
        )
        if not math.isfinite(det) or abs(det) <= 1e-6:
            return None
        return [[round(v, 4) for v in row] for row in mat]
    except (TypeError, ValueError):
        return None


def _unwrap_polyatomic_ions(pbc_atoms: "Atoms") -> "Atoms":
    """Keep covalent polyatomic anions (e.g. SO4²⁻, PO4³⁻, CO3²⁻, NO3⁻) intact across unit-cell edges.

    Without this, periodic wrapping splits sulfate oxygens onto opposite sides of the cell box,
    making CuSO4 render as disconnected SO3 + floating O atoms in 3D Ball & Stick view.
    """
    n = len(pbc_atoms)
    if n <= 1 or not ASE_IO_AVAILABLE:
        return pbc_atoms

    symbols = list(pbc_atoms.get_chemical_symbols())
    center_indices = [i for i, sym in enumerate(symbols) if sym in _POLYATOMIC_CENTERS]
    if not center_indices:
        return pbc_atoms

    cell = pbc_atoms.get_cell()
    pos = pbc_atoms.positions.copy()
    cutoffs = [float(c) if c > 0.2 else 0.9 for c in natural_cutoffs(pbc_atoms, mult=1.20)]
    nl = NeighborList(cutoffs, skin=0.0, self_interaction=False, bothways=True)
    nl.update(pbc_atoms)

    shifted = set(center_indices)
    for ci in center_indices:
        idxs, offs = nl.get_neighbors(ci)
        for j_raw, off in zip(idxs, offs):
            j = int(j_raw)
            if j in shifted:
                continue
            # Only unwrap short covalent ligands (O, H, F, Cl, N, S) bonded directly to a polyatomic center
            if symbols[j] not in {"O", "H", "F", "Cl", "N", "S"}:
                continue
            oi, oj, ok = int(off[0]), int(off[1]), int(off[2])
            if oi == 0 and oj == 0 and ok == 0:
                shifted.add(j)
                continue
            shift = oi * cell[0] + oj * cell[1] + ok * cell[2]
            dist = float(
                math.sqrt(
                    ((pos[j][0] + shift[0]) - pos[ci][0]) ** 2
                    + ((pos[j][1] + shift[1]) - pos[ci][1]) ** 2
                    + ((pos[j][2] + shift[2]) - pos[ci][2]) ** 2
                )
            )
            if dist <= 1.95:
                pos[j] = pos[j] + shift
                shifted.add(j)

    # Pass 2: keep hydrate / crystal water O-H hydrogens attached to their oxygen
    pbc_atoms.set_positions(pos)
    nl.update(pbc_atoms)
    for oi_idx, sym in enumerate(symbols):
        if sym != "O":
            continue
        idxs, offs = nl.get_neighbors(oi_idx)
        for j_raw, off in zip(idxs, offs):
            j = int(j_raw)
            if symbols[j] != "H" or j in shifted:
                continue
            oi, oj, ok = int(off[0]), int(off[1]), int(off[2])
            if oi == 0 and oj == 0 and ok == 0:
                shifted.add(j)
                continue
            shift = oi * cell[0] + oj * cell[1] + ok * cell[2]
            dist = float(
                math.sqrt(
                    ((pos[j][0] + shift[0]) - pos[oi_idx][0]) ** 2
                    + ((pos[j][1] + shift[1]) - pos[oi_idx][1]) ** 2
                    + ((pos[j][2] + shift[2]) - pos[oi_idx][2]) ** 2
                )
            )
            if dist <= 1.25:
                pos[j] = pos[j] + shift
                shifted.add(j)

    pbc_atoms.set_positions(pos)
    return pbc_atoms


def _center_crystal_positions(
    symbols: List[str],
    positions: List[Tuple[float, float, float]],
    lattice: Optional[List[List[float]]],
    deduplicate: bool = True,
) -> List[AtomRecord]:
    """Wrap atoms into [0, 1)^3, deduplicate PBC duplicates, keep polyatomic ions intact, and center."""
    if not symbols:
        return []
    if lattice is None or not ASE_IO_AVAILABLE:
        return _build_centered_atoms(symbols, positions)

    pbc_atoms = Atoms(symbols=symbols, positions=positions, cell=lattice, pbc=True)
    pbc_atoms.wrap(eps=1e-6)
    if deduplicate and len(pbc_atoms) > 1:
        try:
            get_duplicate_atoms(pbc_atoms, cutoff=0.25, delete=True)
        except Exception:
            pass

    _unwrap_polyatomic_ions(pbc_atoms)

    wrapped_syms = list(pbc_atoms.get_chemical_symbols())
    wrapped_pos = pbc_atoms.positions
    ox = 0.5 * (lattice[0][0] + lattice[1][0] + lattice[2][0])
    oy = 0.5 * (lattice[0][1] + lattice[1][1] + lattice[2][1])
    oz = 0.5 * (lattice[0][2] + lattice[1][2] + lattice[2][2])
    return [
        AtomRecord(
            atomId=f"a{i + 1}",
            element=wrapped_syms[i],
            x=round(float(wrapped_pos[i][0] - ox), 4),
            y=round(float(wrapped_pos[i][1] - oy), 4),
            z=round(float(wrapped_pos[i][2] - oz), 4),
            formalCharge=0,
        )
        for i in range(len(wrapped_syms))
    ]


def _infer_crystal_bonds(
    atoms: List[AtomRecord],
    ase_atoms: Optional["Atoms"] = None,
) -> List[BondRecord]:
    """Infer reasonable visualization bonds inside a crystal unit cell using ASE NeighborList or covalent radii."""
    bonds: List[BondRecord] = []
    n = len(atoms)
    max_bonds = 240

    if ase_atoms is not None and ASE_IO_AVAILABLE and len(ase_atoms) == n:
        raw_cutoffs = natural_cutoffs(ase_atoms, mult=1.25)
        cutoffs = [float(c) if c > 0.2 else 0.9 for c in raw_cutoffs]
        nl = NeighborList(cutoffs, skin=0.0, self_interaction=False, bothways=False)
        nl.update(ase_atoms)

        seen_pairs: set = set()
        for i in range(n):
            indices, offsets = nl.get_neighbors(i)
            ai = atoms[i]
            for j_raw, offset in zip(indices, offsets):
                j = int(j_raw)
                if j == i:
                    continue
                if int(offset[0]) != 0 or int(offset[1]) != 0 or int(offset[2]) != 0:
                    continue
                pair = (i, j) if i < j else (j, i)
                if pair in seen_pairs:
                    continue
                aj = atoms[j]
                dx = ai.x - aj.x
                dy = ai.y - aj.y
                dz = ai.z - aj.z
                dist = math.sqrt(dx * dx + dy * dy + dz * dz)
                if MIN_INTERATOMIC_DISTANCE_ANGSTROM <= dist <= 3.4:
                    seen_pairs.add(pair)
                    bonds.append(
                        BondRecord(
                            bondId=f"b{pair[0] + 1}-{pair[1] + 1}",
                            atomId1=atoms[pair[0]].atomId,
                            atomId2=atoms[pair[1]].atomId,
                            order=1.0,
                        )
                    )
                    if len(bonds) >= max_bonds:
                        return bonds
        return bonds

    radii: List[float] = []
    for a in atoms:
        if ASE_IO_AVAILABLE and a.element in atomic_numbers:
            r = float(covalent_radii[atomic_numbers[a.element]])
            radii.append(r if r > 0.2 else 0.9)
        else:
            radii.append(0.9)

    for i in range(n):
        for j in range(i + 1, n):
            dx = atoms[i].x - atoms[j].x
            dy = atoms[i].y - atoms[j].y
            dz = atoms[i].z - atoms[j].z
            dist = math.sqrt(dx * dx + dy * dy + dz * dz)
            cutoff = min(3.2, (radii[i] + radii[j]) * 1.35)
            if MIN_INTERATOMIC_DISTANCE_ANGSTROM <= dist <= cutoff:
                bonds.append(
                    BondRecord(
                        bondId=f"b{i + 1}-{j + 1}",
                        atomId1=atoms[i].atomId,
                        atomId2=atoms[j].atomId,
                        order=1.0,
                    )
                )
                if len(bonds) >= max_bonds:
                    return bonds
    return bonds


def _build_centered_atoms(symbols: List[str], positions: List[Tuple[float, float, float]]) -> List[AtomRecord]:
    """Center coordinates around centroid for smooth 3D camera orbit."""
    n = len(symbols)
    if n == 0:
        return []
    cx = sum(p[0] for p in positions) / n
    cy = sum(p[1] for p in positions) / n
    cz = sum(p[2] for p in positions) / n
    return [
        AtomRecord(
            atomId=f"a{i + 1}",
            element=symbols[i],
            x=round(float(positions[i][0] - cx), 4),
            y=round(float(positions[i][1] - cy), 4),
            z=round(float(positions[i][2] - cz), 4),
            formalCharge=0,
        )
        for i in range(n)
    ]


class CrystalStructureProvider:
    name: str = "crystal"

    def __init__(self):
        self.cod_base = settings.COD_BASE_URL.rstrip("/")
        self.mp_base = settings.OPTIMADE_MP_BASE_URL.rstrip("/")
        self.timeout = max(3, int(settings.CRYSTAL_TIMEOUT_SECONDS))
        self.headers = {"User-Agent": settings.PUBCHEM_USER_AGENT}

    async def is_available(self) -> bool:
        return settings.CRYSTAL_ENABLED and ASE_IO_AVAILABLE

    async def can_handle(self, request: ConformerRequest) -> bool:
        if not await self.is_available():
            return False
        return _is_crystal_candidate(request)

    async def _fetch_from_cod(
        self,
        cod_formula: str,
        display_formula: str,
    ) -> Optional[MolecularStructurePayload]:
        """Query COD for experimental crystal entries and parse the best CIF with ASE."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout, headers=self.headers) as client:
                resp = await client.get(
                    f"{self.cod_base}/result",
                    params={"format": "json", "formula": cod_formula},
                )
                if resp.status_code != 200:
                    return None
                entries = resp.json()
                if not isinstance(entries, list) or not entries:
                    return None

                # Prefer entries with a mineral/chemname and valid file id, newest first
                def _score(entry: dict) -> Tuple[int, int, int]:
                    has_name = 1 if (entry.get("mineral") or entry.get("chemname")) else 0
                    has_sg = 1 if entry.get("sg") else 0
                    try:
                        year = int(entry.get("year") or 0)
                    except ValueError:
                        year = 0
                    return (has_name, has_sg, year)

                candidates = sorted(
                    [e for e in entries if e.get("file")],
                    key=_score,
                    reverse=True,
                )

                for entry in candidates[:3]:
                    cod_id = str(entry["file"])
                    cif_resp = await client.get(f"{self.cod_base}/{cod_id}.cif")
                    if cif_resp.status_code != 200 or not cif_resp.text.strip():
                        continue
                    try:
                        ase_atoms = ase_read(io.StringIO(cif_resp.text), format="cif")
                    except Exception as parse_exc:
                        logger.debug("COD CIF %s parse failed: %s", cod_id, parse_exc)
                        continue

                    if len(ase_atoms) == 0 or len(ase_atoms) > MAX_DISPLAY_ATOMS:
                        continue

                    symbols = list(ase_atoms.get_chemical_symbols())
                    positions = [(float(p[0]), float(p[1]), float(p[2])) for p in ase_atoms.positions]
                    lattice = _extract_valid_lattice(ase_atoms.get_cell())
                    atom_records = _center_crystal_positions(symbols, positions, lattice, deduplicate=True)
                    if not atom_records or _has_overlapping_atoms(atom_records):
                        continue

                    pbc_atoms = (
                        Atoms(
                            symbols=[a.element for a in atom_records],
                            positions=[(a.x, a.y, a.z) for a in atom_records],
                            cell=lattice,
                            pbc=True,
                        )
                        if lattice is not None
                        else None
                    )
                    bond_records = _infer_crystal_bonds(atom_records, ase_atoms=pbc_atoms)
                    sg = entry.get("sg") or "unknown"
                    label = entry.get("mineral") or entry.get("chemname") or display_formula

                    return MolecularStructurePayload(
                        structureId=f"struct-cod-{cod_id}",
                        format="json-atoms-bonds",
                        atoms=atom_records,
                        bonds=bond_records,
                        content=cif_resp.text,
                        formula=display_formula,
                        charge=0,
                        coordinateUnits="angstrom",
                        is2dOnly=False,
                        latticeVectors=lattice,
                        provenance=StructureProvenance(
                            source="cod",
                            software=f"COD / ASE {ASE_VERSION}",
                            toolVersion=ASE_VERSION,
                            createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                            method=f"Experimental X-ray/neutron crystal unit cell ({label}, space group {sg})",
                            optimization_status="experimental_diffraction",
                            geometry_status="experimental_crystal_3d",
                            source_record_url=f"{self.cod_base}/{cod_id}.html",
                            source_record_id=cod_id,
                        ),
                        validation=ValidationMetadata(
                            identity_resolved=True,
                            coordinates_finite=True,
                            stereochemistry_checked=False,
                            warnings=[
                                f"Experimental crystal unit cell (COD {cod_id}, {len(atom_records)} atoms, space group {sg}) — periodic solid, not a single gas-phase molecule."
                            ],
                        ),
                        limitations=[
                            "Experimental periodic crystal unit cell retrieved from Crystallography Open Database (COD).",
                            "Bonds shown are nearest-neighbor coordination indicators, not isolated covalent bonds.",
                        ],
                    )
        except Exception as exc:
            logger.warning("COD lookup failed for '%s': %s", cod_formula, exc)
            return None
        return None

    async def _fetch_from_optimade_mp(
        self,
        reduced_formula: str,
        sorted_elements: List[str],
        display_formula: str,
    ) -> Optional[MolecularStructurePayload]:
        """Query Materials Project OPTIMADE API (free, no API key) for a DFT crystal unit cell."""
        try:
            el_list = ",".join(f'"{e}"' for e in sorted_elements)
            mp_filter = (
                f"elements HAS ALL {el_list} "
                f"AND nelements={len(sorted_elements)} "
                f'AND chemical_formula_reduced="{reduced_formula}"'
            )
            async with httpx.AsyncClient(timeout=self.timeout, headers=self.headers) as client:
                resp = await client.get(
                    f"{self.mp_base}/structures",
                    params={"page_limit": "5", "filter": mp_filter},
                )
                if resp.status_code != 200:
                    return None
                items = resp.json().get("data") or []
                if not items:
                    return None

                # Prefer smallest clean unit cell within display limit
                scored = sorted(
                    items,
                    key=lambda it: (it.get("attributes", {}).get("nsites") or 9999),
                )
                for item in scored:
                    attrs = item.get("attributes") or {}
                    symbols = attrs.get("species_at_sites") or []
                    raw_pos = attrs.get("cartesian_site_positions") or []
                    mp_id = str(item.get("id") or "")
                    if not symbols or len(symbols) != len(raw_pos) or len(symbols) > MAX_DISPLAY_ATOMS:
                        continue

                    positions = [(float(p[0]), float(p[1]), float(p[2])) for p in raw_pos]
                    lattice = _extract_valid_lattice(attrs.get("lattice_vectors"))
                    atom_records = _center_crystal_positions(symbols, positions, lattice)
                    if not atom_records or _has_overlapping_atoms(atom_records):
                        continue

                    pbc_atoms = (
                        Atoms(
                            symbols=[a.element for a in atom_records],
                            positions=[(a.x, a.y, a.z) for a in atom_records],
                            cell=lattice,
                            pbc=True,
                        )
                        if lattice is not None
                        else None
                    )
                    bond_records = _infer_crystal_bonds(atom_records, ase_atoms=pbc_atoms)
                    return MolecularStructurePayload(
                        structureId=f"struct-mp-{mp_id}",
                        format="json-atoms-bonds",
                        atoms=atom_records,
                        bonds=bond_records,
                        formula=display_formula,
                        charge=0,
                        coordinateUnits="angstrom",
                        is2dOnly=False,
                        latticeVectors=lattice,
                        provenance=StructureProvenance(
                            source="materials_project",
                            software="Materials Project (via OPTIMADE REST API)",
                            calculator="DFT (Materials Project computed crystal structure)",
                            createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                            method=f"Periodic DFT-relaxed crystal unit cell ({mp_id}, {len(atom_records)} sites)",
                            optimization_status="database_computed",
                            geometry_status="crystal_dft_3d",
                            source_record_url=f"https://next-gen.materialsproject.org/materials/{mp_id}",
                            source_record_id=mp_id,
                        ),
                        validation=ValidationMetadata(
                            identity_resolved=True,
                            coordinates_finite=True,
                            stereochemistry_checked=False,
                            warnings=[
                                f"Crystal unit cell ({mp_id}, {len(atom_records)} atoms) from Materials Project — periodic solid, not a single gas-phase molecule."
                            ],
                        ),
                        limitations=[
                            "DFT-relaxed periodic crystal unit cell retrieved from Materials Project via OPTIMADE.",
                            "Bonds shown are coordination/neighbor indicators, not isolated covalent bonds.",
                        ],
                    )
        except Exception as exc:
            logger.warning("OPTIMADE MP lookup failed for '%s': %s", reduced_formula, exc)
            return None
        return None

    async def generate_conformer(self, request: ConformerRequest) -> ConformerResult:
        if not await self.is_available():
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Crystal Structure Lookup",
                error="Crystal structure provider is disabled or ASE is not available.",
            )

        formula = (request.formula or "").strip()
        if not formula and request.smiles:
            try:
                from rdkit import Chem
                from rdkit.Chem import rdMolDescriptors
                m = Chem.MolFromSmiles(request.smiles)
                if m is not None:
                    formula = rdMolDescriptors.CalcMolFormula(m)
            except Exception:
                pass

        counts = _parse_formula_counts(formula) if formula else None
        if not counts:
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Crystal Structure Lookup",
                error="No valid chemical formula available for crystal lookup.",
            )

        opt_formula, cod_formula, sorted_els = _reduced_formula_forms(counts)
        cache_key = f"{opt_formula}:{cod_formula}"
        cached = _CRYSTAL_CACHE.get(cache_key)
        if cached and (time.monotonic() - cached[0]) < _CRYSTAL_CACHE_TTL_SEC:
            cached_payload = cached[1]
            if cached_payload is not None:
                return ConformerResult(
                    success=True,
                    structure=cached_payload,
                    provider=cached_payload.provenance.source,
                    method=cached_payload.provenance.method or "Crystal Unit Cell",
                    optimization_status=cached_payload.provenance.optimization_status or "database_computed",
                )
            return ConformerResult(
                success=False,
                provider=self.name,
                method="Crystal Structure Lookup",
                error=f"No experimental or DFT crystal structure found for '{formula}'.",
            )

        # 1. Try Crystallography Open Database (experimental CIF)
        cod_payload = await self._fetch_from_cod(cod_formula, formula)
        if cod_payload is not None:
            _CRYSTAL_CACHE[cache_key] = (time.monotonic(), cod_payload)
            return ConformerResult(
                success=True,
                structure=cod_payload,
                provider="cod",
                method="COD Experimental Crystal Unit Cell",
                optimization_status="experimental_diffraction",
            )

        # 2. Fallback to Materials Project OPTIMADE (DFT crystal structure, no API key)
        mp_payload = await self._fetch_from_optimade_mp(opt_formula, sorted_els, formula)
        if mp_payload is not None:
            _CRYSTAL_CACHE[cache_key] = (time.monotonic(), mp_payload)
            return ConformerResult(
                success=True,
                structure=mp_payload,
                provider="materials_project",
                method="Materials Project Crystal Unit Cell (OPTIMADE)",
                calculator="DFT (Materials Project)",
                optimization_status="database_computed",
            )

        return ConformerResult(
            success=False,
            provider=self.name,
            method="Crystal Structure Lookup",
            error=f"No experimental or DFT crystal structure found for '{formula}'.",
        )

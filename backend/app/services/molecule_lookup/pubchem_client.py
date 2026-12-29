"""Comprehensive molecular search & identity resolution engine.

Supports:
- Explicit Candidate Matching (prevents silent wrong-chemical selection)
- PubChem PUG REST API query & CID resolution
- Full 118-element Periodic Table (single source of truth from ASE ase.data)
- Radicals & Open-Valence Fragments (with legal saturated combinations)
- Integration with Conformer Providers (PubChem3D, COD/MP Crystal, RDKit, Open Babel, ASE)
"""

import asyncio
import datetime
import logging
import math
import re
import time
import uuid
from collections import OrderedDict
from typing import Optional, Dict, Any, List, Tuple
from urllib.parse import quote
from rdkit import Chem

from app.core.config import settings
from app.schemas.molecular import (
    ResolvedMolecule,
    ResolveResponse,
    AtomRecord,
    BondRecord,
    MolecularStructurePayload,
    StructureProvenance,
    ValidationMetadata,
    CandidateMatch,
    LegalCombination,
    ConformerRequest,
    InputClassification,
)
from app.services.chemistry.elements import (
    ALL_ELEMENTS as PERIODIC_TABLE,
    format_hill_formula,
    parse_formula_counts,
    parse_formula_with_charge,
)
from app.services.chemistry.rdkit_engine import (
    generate_3d_structure_from_smiles,
    generate_2d_depiction_svg,
    validate_and_parse_smiles,
)
from app.services.molecule_lookup.saved_store import find_in_saved, get_all_saved
from app.services.molecule_lookup.classifier import classify_input
from app.services.molecule_lookup.pubchem_http import PubChemServiceError, pubchem_request
from app.services.conformer_providers.registry import conformer_registry

logger = logging.getLogger(__name__)

_PUBCHEM_PROPS = (
    "Title,IUPACName,MolecularFormula,MolecularWeight,"
    "SMILES,ConnectivitySMILES,CanonicalSMILES,IsomericSMILES"
)

# Bounded in-memory LRU cache with TTL (prevents unbounded memory growth and stale data)
_CACHE_MAX_SIZE = 256
_CACHE_TTL_SECONDS = 3600.0


class _TTLLRUCache:
    def __init__(self, max_size: int = _CACHE_MAX_SIZE, ttl: float = _CACHE_TTL_SECONDS):
        self._max_size = max_size
        self._ttl = ttl
        self._store: OrderedDict[str, Tuple[float, Any]] = OrderedDict()

    def __contains__(self, key: str) -> bool:
        entry = self._store.get(key)
        if entry is None:
            return False
        if time.monotonic() - entry[0] > self._ttl:
            self._store.pop(key, None)
            return False
        return True

    def __getitem__(self, key: str) -> Any:
        entry = self._store[key]
        self._store.move_to_end(key)
        return entry[1]

    def __setitem__(self, key: str, value: Any) -> None:
        self._store[key] = (time.monotonic(), value)
        self._store.move_to_end(key)
        while len(self._store) > self._max_size:
            self._store.popitem(last=False)

    def clear(self) -> None:
        self._store.clear()


_LOOKUP_CACHE = _TTLLRUCache()
_AUTOCOMPLETE_CACHE = _TTLLRUCache(max_size=256, ttl=600.0)
_AUTOCOMPLETE_MIN_CHARS = 3

# ---------------------------------------------------------------------------
# 2. Open-Valence Radicals & Fragments
# ---------------------------------------------------------------------------
RADICAL_LIBRARY: Dict[str, Dict[str, Any]] = {
    "ch3": {
        "formula": "CH3",
        "name": "Methyl Radical",
        "bn": "মিথাইল মূলক",
        "mw": 15.035,
        "smiles": "[CH3]",
        "aliases": ["ch3", "[ch3]", "methyl", "methyl radical"],
        "atoms": [
            {"element": "C", "x": 0.0, "y": 0.0, "z": 0.0, "charge": 0},
            {"element": "H", "x": 1.08, "y": 0.0, "z": 0.0, "charge": 0},
            {"element": "H", "x": -0.54, "y": 0.935, "z": 0.0, "charge": 0},
            {"element": "H", "x": -0.54, "y": -0.935, "z": 0.0, "charge": 0},
        ],
        "bonds": [
            {"atomId1": "a1", "atomId2": "a2", "order": 1.0},
            {"atomId1": "a1", "atomId2": "a3", "order": 1.0},
            {"atomId1": "a1", "atomId2": "a4", "order": 1.0},
        ],
        "note": "Open-valence radical fragment (1 unpaired electron). Planar illustrative geometry; explore legal combinations.",
    },
    "oh": {
        "formula": "OH",
        "name": "Hydroxyl Radical",
        "bn": "হাইড্রক্সিল মূলক",
        "mw": 17.007,
        "smiles": "[OH]",
        "aliases": ["oh", "[oh]", "hydroxyl", "hydroxyl radical"],
        "atoms": [
            {"element": "O", "x": 0.0, "y": 0.0, "z": 0.0, "charge": 0},
            {"element": "H", "x": 0.97, "y": 0.0, "z": 0.0, "charge": 0},
        ],
        "bonds": [{"atomId1": "a1", "atomId2": "a2", "order": 1.0}],
        "note": "Open-valence hydroxyl radical. Forms water, alcohols, and peroxides.",
    },
    "nh2": {
        "formula": "NH2",
        "name": "Amino Radical",
        "bn": "অ্যামিনো মূলক",
        "mw": 16.023,
        "smiles": "[NH2]",
        "aliases": ["nh2", "[nh2]", "amino", "amino radical"],
        "atoms": [
            {"element": "N", "x": 0.0, "y": 0.0, "z": 0.0, "charge": 0},
            {"element": "H", "x": 0.86, "y": 0.52, "z": 0.0, "charge": 0},
            {"element": "H", "x": -0.86, "y": 0.52, "z": 0.0, "charge": 0},
        ],
        "bonds": [
            {"atomId1": "a1", "atomId2": "a2", "order": 1.0},
            {"atomId1": "a1", "atomId2": "a3", "order": 1.0},
        ],
        "note": "Open-valence amino radical. Forms ammonia and alkylamines.",
    },
}

LEGAL_COMBINATIONS_MAP: Dict[str, List[LegalCombination]] = {
    "ch3": [
        LegalCombination(formula="CH4", name="Methane", smiles="C", bn="মিথেন", description="Fully saturated simplest alkane."),
        LegalCombination(formula="C2H6", name="Ethane", smiles="CC", bn="ইথেন", description="Radical homocoupling dimer (CH3• + •CH3)."),
        LegalCombination(formula="CH3OH", name="Methanol", smiles="CO", bn="মিথানল", description="Methyl alcohol; solvent."),
        LegalCombination(formula="CH3Cl", name="Chloromethane", smiles="CCl", bn="মিথাইল ক্লোরাইড", description="Alkyl chloride reagent."),
        LegalCombination(formula="CH3COOH", name="Acetic Acid", smiles="CC(=O)O", bn="অ্যাসিটিক এসিড", description="Carboxylic acid; vinegar component."),
        LegalCombination(formula="CH3Br", name="Bromomethane", smiles="CBr", bn="মিথাইল ব্রোমাইড", description="Alkyl halide electrophile."),
        LegalCombination(formula="CH3NH2", name="Methylamine", smiles="CN", bn="মিথাইলঅ্যামিন", description="Primary aliphatic amine."),
        LegalCombination(formula="CH3COCH3", name="Acetone", smiles="CC(=O)C", bn="অ্যাসিটোন", description="Polar aprotic solvent."),
    ],
    "oh": [
        LegalCombination(formula="H2O", name="Water", smiles="O", bn="পানি", description="Hydrogen oxide neutral polar solvent."),
        LegalCombination(formula="H2O2", name="Hydrogen Peroxide", smiles="OO", bn="হাইড্রোজেন পারক্সাইড", description="Oxidant."),
        LegalCombination(formula="CH3OH", name="Methanol", smiles="CO", bn="মিথানল", description="Methanol."),
        LegalCombination(formula="NaOH", name="Sodium Hydroxide", smiles="[Na+].[OH-]", bn="সোডিয়াম হাইড্রোক্সাইড", description="Ionic base."),
    ],
    "nh2": [
        LegalCombination(formula="NH3", name="Ammonia", smiles="N", bn="অ্যামোনিয়া", description="Ammonia Lewis base."),
        LegalCombination(formula="CH3NH2", name="Methylamine", smiles="CN", bn="মিথাইলঅ্যামিন", description="Methylamine."),
        LegalCombination(formula="N2H4", name="Hydrazine", smiles="NN", bn="হাইড্রাজিন", description="Hydrazine reducing agent."),
    ],
}

# ---------------------------------------------------------------------------
# 3. Common High-Quality Curated Compounds for Instant Suggestions
# ---------------------------------------------------------------------------
COMMON_COMPOUNDS: List[Dict[str, Any]] = [
    {
        "name": "Methane",
        "chemicalName": "Methane",
        "formula": "CH4",
        "smiles": "C",
        "cid": 297,
        "mw": 16.04,
        "category": "Organic Compound",
        "bn": "মিথেন",
    },
    {
        "name": "Aspirin",
        "chemicalName": "Acetylsalicylic acid",
        "formula": "C9H8O4",
        "smiles": "CC(=O)Oc1ccccc1C(=O)O",
        "cid": 2244,
        "mw": 180.16,
        "category": "Organic Compound",
        "bn": "অ্যাসপিরিন",
    },
    {
        "name": "Water",
        "chemicalName": "Oxidane",
        "formula": "H2O",
        "smiles": "O",
        "cid": 962,
        "mw": 18.015,
        "category": "Inorganic Solvent",
        "bn": "পানি",
    },
    {
        "name": "Ethanol",
        "chemicalName": "Ethanol",
        "formula": "C2H6O",
        "smiles": "CCO",
        "cid": 702,
        "mw": 46.07,
        "category": "Organic Compound",
        "bn": "ইথানল",
    },
    {
        "name": "Acetone",
        "chemicalName": "Propan-2-one",
        "formula": "C3H6O",
        "smiles": "CC(=O)C",
        "cid": 180,
        "mw": 58.08,
        "category": "Organic Solvent",
        "bn": "অ্যাসিটোন",
    },
    {
        "name": "Acetic Acid",
        "chemicalName": "Ethanoic acid",
        "formula": "C2H4O2",
        "smiles": "CC(=O)O",
        "cid": 176,
        "mw": 60.05,
        "category": "Carboxylic Acid",
        "bn": "অ্যাসিটিক এসিড",
    },
    {
        "name": "Glucose",
        "chemicalName": "D-Glucose",
        "formula": "C6H12O6",
        "smiles": "C(C1C(C(C(C(O1)O)O)O)O)O",
        "cid": 5793,
        "mw": 180.16,
        "category": "Carbohydrate",
        "bn": "গ্লুকোজ",
    },
    {
        "name": "Caffeine",
        "chemicalName": "1,3,7-Trimethylxanthine",
        "formula": "C8H10N4O2",
        "smiles": "Cn1cnc2c1c(=O)n(c(=O)n2C)C",
        "cid": 2519,
        "mw": 194.19,
        "category": "Alkaloid",
        "bn": "ক্যাফেইন",
    },
    {
        "name": "Benzene",
        "chemicalName": "Benzene",
        "formula": "C6H6",
        "smiles": "c1ccccc1",
        "cid": 241,
        "mw": 78.11,
        "category": "Aromatic",
        "bn": "বেনজিন",
    },
    {
        "name": "Copper(II) Sulfate",
        "chemicalName": "Cupric sulfate",
        "formula": "CuSO4",
        "smiles": "[Cu+2].[O-]S(=O)(=O)[O-]",
        "cid": 24462,
        "mw": 159.61,
        "category": "Inorganic Salt",
        "bn": "তুঁতে",
    },
]


def _create_single_atom_structure(element_data: Dict[str, Any]) -> MolecularStructurePayload:
    symbol = element_data["symbol"]
    svg2d = None
    try:
        svg2d = generate_2d_depiction_svg(element_data["smiles"])
    except Exception:
        pass

    return MolecularStructurePayload(
        structureId=f"struct-atom-{symbol.lower()}",
        format="json-atoms-bonds",
        atoms=[
            AtomRecord(
                atomId="a1",
                element=symbol,
                x=0.0,
                y=0.0,
                z=0.0,
                formalCharge=0,
            )
        ],
        bonds=[],
        canonicalSmiles=element_data["smiles"],
        formula=symbol,
        molecularWeight=element_data["mass"],
        coordinateUnits="angstrom",
        svg2d=svg2d,
        provenance=StructureProvenance(
            source="element_reference",
            software="Element Reference (ASE ase.data)",
            toolVersion="1.0.0",
            createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            method="Single atom visualization at origin (0,0,0)",
            geometry_status="illustrative_only",
        ),
        validation=ValidationMetadata(
            identity_resolved=True,
            coordinates_finite=True,
            stereochemistry_checked=True,
            warnings=["Single atom visualization only. Electronic state/orbitals require DFT/quantum methods."],
        ),
        limitations=["This is a single atom display at origin, not an electronic ground-state calculation."],
    )


def _create_radical_structure(rad_data: Dict[str, Any]) -> MolecularStructurePayload:
    svg2d = None
    try:
        svg2d = generate_2d_depiction_svg(rad_data["smiles"])
    except Exception:
        pass

    atom_records = [
        AtomRecord(
            atomId=f"a{idx + 1}",
            element=a["element"],
            x=a["x"],
            y=a["y"],
            z=a["z"],
            formalCharge=a.get("charge", 0),
        )
        for idx, a in enumerate(rad_data["atoms"])
    ]
    bond_records = [
        BondRecord(
            bondId=f"b{b['atomId1']}-{b['atomId2']}",
            atomId1=b["atomId1"],
            atomId2=b["atomId2"],
            order=b["order"],
        )
        for b in rad_data.get("bonds", [])
    ]
    return MolecularStructurePayload(
        structureId=f"struct-radical-{rad_data['formula'].lower()}",
        format="json-atoms-bonds",
        atoms=atom_records,
        bonds=bond_records,
        canonicalSmiles=rad_data["smiles"],
        formula=rad_data["formula"],
        molecularWeight=rad_data["mw"],
        coordinateUnits="angstrom",
        svg2d=svg2d,
        provenance=StructureProvenance(
            source="demo",
            software="VSEPR Ideal Geometry",
            toolVersion="1.0.0",
            createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            method="Planar Radical sp2 Geometry (Illustrative)",
            geometry_status="illustrative_only",
        ),
        validation=ValidationMetadata(
            identity_resolved=True,
            coordinates_finite=True,
            stereochemistry_checked=True,
            warnings=["Open-valence radical fragment. Geometry is illustrative sp2 planar template."],
        ),
        limitations=["Open-valence radical fragment. Explore legal saturated combinations for stable molecules."],
    )


def get_legal_combinations(query: str) -> List[LegalCombination]:
    clean = query.strip().lower().replace("[", "").replace("]", "")
    return LEGAL_COMBINATIONS_MAP.get(clean, [])


def _is_legitimate_name_match(query: str, title: str, iupac: str) -> bool:
    """Verify that a PubChem hit actually matches the searched name, not an obscure vendor synonym or dye catalog number."""
    q = query.strip().lower()
    t = (title or "").lower()
    i = (iupac or "").lower()
    if q == t or q == i:
        return True
    # Word boundary match (e.g. "acetic acid" in "Acetic acid")
    words = re.findall(r"\b[a-z0-9-]+\b", t)
    q_words = re.findall(r"\b[a-z0-9-]+\b", q)
    if q_words and all(w in words for w in q_words):
        return True
    return False


COMMON_UNAMBIGUOUS_FORMULAS: Dict[str, int] = {
    "ch4": 297,  # Methane
    "h2o": 962,  # Water
}


def _has_explicit_isotope(formula: str) -> bool:
    """Return True if the formula explicitly specifies an isotope (e.g. D2O, CDCl3, T2O, [13C], 14C)."""
    f = (formula or "").strip()
    if not f:
        return False
    # Bracketed isotope labels such as [13C], [2H], [3H], [18O]
    if re.search(r"\[\d+[A-Z]", f):
        return True
    # Deuterium (D) / Tritium (T) not followed by a lowercase letter (avoids Dy, Ti, Cd, Pt, etc.)
    if re.search(r"[DT](?![a-z])", f):
        return True
    # Unbracketed mass numbers like 13C, 14C, 15N, 18O (avoids stoichiometric prefixes like 2H2O, 10H2O)
    if re.search(r"(?:^|[·.\s])\d{2,}(?!H2O(?![A-Za-z0-9]))[A-Z]", f):
        return True
    return False


def _filter_parent_candidates(props: List[Dict[str, Any]], target_formula: Optional[str] = None) -> List[Dict[str, Any]]:
    """Filter candidate records to matching stoichiometry, excluding isotopic variants unless explicitly requested."""
    if not props:
        return []
    filtered = props
    explicit_isotope = _has_explicit_isotope(target_formula) if target_formula else False

    if target_formula:
        target_parsed = None if explicit_isotope else parse_formula_with_charge(target_formula)
        if target_parsed is not None:
            target_counts, target_charge = target_parsed
            matched = []
            for p in props:
                cand_parsed = parse_formula_with_charge(p.get("MolecularFormula", ""))
                if cand_parsed is None or cand_parsed != (target_counts, target_charge):
                    continue
                # Verify SMILES atom count & formal charge when target is charged
                # (PubChem writes [Cu].[Cu+] as "Cu2+" while humans mean [Cu+2])
                if target_charge != 0:
                    s_cand = p.get("SMILES") or p.get("ConnectivitySMILES") or p.get("CanonicalSMILES") or ""
                    if s_cand:
                        try:
                            from rdkit import Chem as _Chem
                            _m = _Chem.MolFromSmiles(s_cand)
                            if _m is not None:
                                _c: Dict[str, int] = {}
                                for _a in _m.GetAtoms():
                                    _sym = _a.GetSymbol()
                                    _c[_sym] = _c.get(_sym, 0) + 1
                                if _c != target_counts or _Chem.GetFormalCharge(_m) != target_charge:
                                    continue
                        except Exception:
                            pass
                matched.append(p)
            filtered = matched
        else:
            matched = [p for p in props if p.get("MolecularFormula", "").lower() == target_formula.lower()]
            filtered = matched

    if explicit_isotope:
        return filtered

    # Exclude isotope labelled compounds ([2H], [3H], [14C], etc.)
    non_isotopic = []
    for p in filtered:
        s = p.get("SMILES") or p.get("ConnectivitySMILES") or p.get("CanonicalSMILES") or ""
        if not re.search(r"\[\d+[A-Z]", s) and "[2H]" not in s and "[3H]" not in s:
            non_isotopic.append(p)

    return non_isotopic if non_isotopic else filtered


# ---------------------------------------------------------------------------
# 4. Dedicated Handlers for CID, Formula, Name, and SMILES
# ---------------------------------------------------------------------------

async def resolve_pubchem_cid(cid_val: Any) -> ResolveResponse:
    """Resolve an explicit PubChem CID directly and generate 3D conformer coordinates."""
    try:
        cid = int(str(cid_val).replace("pubchem-", "").strip())
    except ValueError:
        return ResolveResponse(
            found=False,
            status="invalid_input",
            query=str(cid_val),
            message=f"Invalid PubChem CID: '{cid_val}'",
        )

    try:
        res = await pubchem_request("GET", f"compound/cid/{cid}/property/{_PUBCHEM_PROPS}/JSON")
    except PubChemServiceError as exc:
        logger.warning("PubChem CID lookup failed for %s: %s", cid, exc)
        return ResolveResponse(
            found=False,
            status="provider_unavailable",
            query=str(cid),
            message=f"PubChem CID retrieval failed: {str(exc)}",
        )

    if res.status_code in (400, 404):
        return ResolveResponse(
            found=False,
            status="not_found",
            query=str(cid),
            message=f"PubChem CID {cid} not found.",
        )

    try:
        data = res.json()
    except ValueError as exc:
        logger.warning("Invalid JSON from PubChem for CID %s: %s", cid, exc)
        return ResolveResponse(
            found=False,
            status="provider_unavailable",
            query=str(cid),
            message="PubChem returned an invalid response.",
        )

    props = data.get("PropertyTable", {}).get("Properties", [])
    if props:
        p = props[0]
        smiles = p.get("SMILES") or p.get("ConnectivitySMILES") or p.get("CanonicalSMILES") or p.get("IsomericSMILES")
        formula = p.get("MolecularFormula")
        title = p.get("Title") or p.get("IUPACName") or f"CID {cid}"
        mw = float(p.get("MolecularWeight", 0.0))

        conf_req = ConformerRequest(
            cid=cid,
            smiles=smiles,
            formula=formula,
            optimize=True,
        )
        conf_res = await conformer_registry.generate_conformer(conf_req)

        return ResolveResponse(
            found=True,
            status="resolved",
            query=str(cid),
            input_classification=InputClassification(
                raw_query=str(cid),
                normalized_query=str(cid),
                input_type="pubchem_cid",
            ),
            resolved=ResolvedMolecule(
                canonicalSmiles=smiles,
                molecularFormula=formula,
                molecularWeight=mw,
                iupacName=title,
                source="pubchem",
                sourceId=str(cid),
                cid=cid,
            ),
            structure=conf_res.structure,
            message=f"Resolved PubChem CID {cid} ({title}). 3D source: {conf_res.provider}",
        )

    return ResolveResponse(
        found=False,
        status="not_found",
        query=str(cid),
        message=f"PubChem CID {cid} not found.",
    )


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        f = float(val)
        return f if f == f else default
    except (TypeError, ValueError):
        return default


def invalidate_lookup_cache() -> None:
    """Clear the in-memory molecule lookup cache (called after saved_store mutations)."""
    _LOOKUP_CACHE.clear()


async def resolve_formula(
    formula: str,
    classification: InputClassification,
    selected_candidate_id: Optional[str] = None,
) -> ResolveResponse:
    """Resolve a molecular formula (e.g. CH4, H2O, CO4, CuSO4, CuSO4.5H2O) using fastformula with ambiguity detection."""
    clean = formula.strip()
    pubchem_unavailable_error: Optional[str] = None

    # Convert hydrate dot formulas (e.g. CuSO4.5H2O) and charged formulas (e.g. Cu2+, SO42-)
    # to neutral Hill formula for PubChem fastformula (which rejects '+'/'-' with HTTP 500),
    # then filter returned hits by exact (element_counts, formal_charge).
    query_formula = clean
    parsed_input = parse_formula_with_charge(clean)
    if parsed_input is not None:
        p_counts, p_charge = parsed_input
        if "." in clean or "·" in clean or p_charge != 0:
            query_formula = format_hill_formula(p_counts)

    # 1. PubChem PUG REST fastformula
    if settings.PUBCHEM_ENABLED:
        encoded = quote(query_formula, safe="")
        try:
            res = await pubchem_request(
                "GET",
                f"compound/fastformula/{encoded}/property/{_PUBCHEM_PROPS}/JSON",
                params={"MaxRecords": 50},
            )
            if res.status_code == 200:
                try:
                    data = res.json()
                except ValueError as exc:
                    pubchem_unavailable_error = f"Invalid PubChem response: {exc}"
                    logger.warning("Invalid JSON from PubChem fastformula for %s: %s", clean, exc)
                    data = None

                if data is not None:
                    props = data.get("PropertyTable", {}).get("Properties", [])
                    parent_props = _filter_parent_candidates(props, target_formula=clean)

                    candidates: List[CandidateMatch] = []
                    distinct_structures = set()

                    for p in parent_props:
                        cid = p.get("CID")
                        if not cid:
                            continue
                        s = p.get("SMILES") or p.get("ConnectivitySMILES") or p.get("CanonicalSMILES") or p.get("IsomericSMILES")
                        title = p.get("Title") or p.get("IUPACName") or f"CID {cid}"
                        cand = CandidateMatch(
                            candidate_id=f"pubchem-{cid}",
                            title=title,
                            formula=p.get("MolecularFormula") or query_formula,
                            molecular_weight=_safe_float(p.get("MolecularWeight")),
                            smiles=s,
                            cid=cid,
                            source="pubchem",
                            match_type="formula",
                            description=f"PubChem CID {cid}",
                        )
                        candidates.append(cand)
                        if s:
                            distinct_structures.add(s)

                    if candidates:
                        # If user explicitly selected a candidate ID, use that exact one
                        if selected_candidate_id:
                            for cand in candidates:
                                if cand.candidate_id == selected_candidate_id or str(cand.cid) == str(selected_candidate_id):
                                    return await resolve_pubchem_cid(cand.cid)

                        # If formula is an unambiguous common standard species (e.g. CH4 -> Methane, H2O -> Water)
                        clean_lower = clean.lower()
                        if clean_lower in COMMON_UNAMBIGUOUS_FORMULAS:
                            target_cid = COMMON_UNAMBIGUOUS_FORMULAS[clean_lower]
                            return await resolve_pubchem_cid(target_cid)

                        # If there is only ONE distinct structure across returned candidates
                        if len(distinct_structures) <= 1:
                            chosen = candidates[0]
                            return await resolve_pubchem_cid(chosen.cid)

                        # Multiple distinct structural isomers (e.g. CO4)
                        # REQUIRE candidate selection! Do NOT assign an arbitrary 3D model automatically.
                        return ResolveResponse(
                            found=False,
                            status="ambiguous",
                            query=clean,
                            input_classification=classification,
                            candidates=candidates[:8],
                            message=f"Formula '{clean}' matches multiple distinct chemical structures. Please select the intended chemical from the candidates.",
                        )
        except PubChemServiceError as exc:
            pubchem_unavailable_error = str(exc)
            logger.warning("PubChem fastformula lookup unavailable for %s: %s", clean, exc)

    # 2. ASE Potential Optimization for FCC metal clusters (Al, Cu, Ag, Au, Ni, Pd, Pt)
    ase_req = ConformerRequest(formula=clean, optimize=True)
    if await conformer_registry.ase.can_handle(ase_req):
        ase_res = await conformer_registry.ase.generate_conformer(ase_req)
        if ase_res.success:
            return ResolveResponse(
                found=True,
                status="resolved",
                query=clean,
                input_classification=classification,
                resolved=ResolvedMolecule(
                    molecularFormula=clean,
                    iupacName=f"Metallic Cluster ({clean})",
                    source="ase",
                ),
                structure=ase_res.structure,
                message="Optimized with ASE Effective Medium Theory (EMT) potential.",
            )

    if pubchem_unavailable_error:
        return ResolveResponse(
            found=False,
            status="provider_unavailable",
            query=clean,
            input_classification=classification,
            message=f"PubChem formula lookup temporarily unavailable: {pubchem_unavailable_error}",
        )

    # 3. For unresolved formulas that couldn't be matched:
    # Strictly adhere to scientific validity: Never generate arbitrary coordinates and label them valid.
    return ResolveResponse(
        found=False,
        status="not_found",
        query=clean,
        input_classification=classification,
        message=f"Could not resolve chemical identity or 3D structure for formula '{clean}'. Please enter a specific chemical name or SMILES string.",
    )


async def resolve_chemical_name(
    name: str,
    classification: InputClassification,
    selected_candidate_id: Optional[str] = None,
) -> ResolveResponse:
    """Resolve a chemical by name, strictly verifying that the title matches to prevent vendor code / dye bugs."""
    clean = name.strip()
    clean_lower = clean.lower()

    # Match curated common compounds by exact display/IUPAC name (e.g. "Copper(II) Sulfate" -> CID 24462)
    for item in COMMON_COMPOUNDS:
        if item.get("cid") and clean_lower in (
            (item.get("name") or "").lower(),
            (item.get("chemicalName") or "").lower(),
        ):
            return await resolve_pubchem_cid(item["cid"])

    if not settings.PUBCHEM_ENABLED:
        return ResolveResponse(
            found=False,
            status="provider_unavailable",
            query=clean,
            input_classification=classification,
            message="PubChem search is disabled.",
        )

    try:
        res = await pubchem_request(
            "POST",
            f"compound/name/property/{_PUBCHEM_PROPS}/JSON",
            data={"name": clean},
        )
    except PubChemServiceError as exc:
        logger.warning("PubChem name search unavailable for '%s': %s", clean, exc)
        return ResolveResponse(
            found=False,
            status="provider_unavailable",
            query=clean,
            input_classification=classification,
            message=f"PubChem name search failed: {str(exc)}",
        )

    if res.status_code in (400, 404):
        return ResolveResponse(
            found=False,
            status="not_found",
            query=clean,
            input_classification=classification,
            message=f"Chemical '{clean}' not found.",
        )

    try:
        data = res.json()
    except ValueError as exc:
        logger.warning("Invalid JSON from PubChem name search for '%s': %s", clean, exc)
        return ResolveResponse(
            found=False,
            status="provider_unavailable",
            query=clean,
            input_classification=classification,
            message="PubChem returned an invalid response.",
        )

    props = data.get("PropertyTable", {}).get("Properties", [])

    candidates: List[CandidateMatch] = []
    for p in props:
        cid = p.get("CID")
        if not cid:
            continue
        t = p.get("Title") or ""
        iup = p.get("IUPACName") or ""
        s = p.get("SMILES") or p.get("ConnectivitySMILES") or p.get("CanonicalSMILES") or p.get("IsomericSMILES")

        # Verify legitimate name match to avoid random dye codes or catalog entries
        if not _is_legitimate_name_match(clean, t, iup):
            continue

        candidates.append(
            CandidateMatch(
                candidate_id=f"pubchem-{cid}",
                title=t or iup or f"CID {cid}",
                formula=p.get("MolecularFormula"),
                molecular_weight=float(p.get("MolecularWeight", 0.0)),
                smiles=s,
                cid=cid,
                source="pubchem",
                match_type="exact" if t.lower() == clean.lower() else "synonym",
                description=f"PubChem CID {cid}",
            )
        )

    if not candidates:
        return ResolveResponse(
            found=False,
            status="not_found",
            query=clean,
            input_classification=classification,
            message=f"Chemical '{clean}' not found or unrecognized.",
        )

    if selected_candidate_id:
        for cand in candidates:
            if cand.candidate_id == selected_candidate_id or str(cand.cid) == str(selected_candidate_id):
                return await resolve_pubchem_cid(cand.cid)

    if len(candidates) == 1:
        return await resolve_pubchem_cid(candidates[0].cid)
    for cand in candidates:
        if cand.title.lower() == clean.lower():
            return await resolve_pubchem_cid(cand.cid)

    return ResolveResponse(
        found=False,
        status="ambiguous",
        query=clean,
        input_classification=classification,
        candidates=candidates[:8],
        message=f"Multiple chemicals match '{clean}'. Please select the intended chemical.",
    )


async def resolve_smiles(
    smiles: str,
    classification: InputClassification,
) -> ResolveResponse:
    """Validate and parse SMILES with RDKit and generate 3D coordinates via Conformer Registry."""
    clean = smiles.strip()
    val = validate_and_parse_smiles(clean)
    if val.valid and val.canonicalSmiles:
        # Check PubChem PUG REST for verified CID and title/IUPAC name to prioritize PubChem3D database conformer
        cid = None
        iupac_name = None
        warnings: List[str] = []
        if settings.PUBCHEM_ENABLED:
            try:
                resp = await pubchem_request(
                    "POST",
                    "compound/smiles/property/Title,IUPACName/JSON",
                    data={"smiles": val.canonicalSmiles},
                    timeout=min(settings.PUBCHEM_TIMEOUT_SECONDS, 5.0),
                )
                if resp.status_code == 200:
                    try:
                        props_list = resp.json().get("PropertyTable", {}).get("Properties", [])
                        if props_list:
                            p0 = props_list[0]
                            cid = p0.get("CID")
                            iupac_name = p0.get("Title") or p0.get("IUPACName")
                    except ValueError as exc:
                        logger.warning("Invalid JSON from PubChem SMILES property lookup for '%s': %s", val.canonicalSmiles, exc)
                        warnings.append("PubChem CID lookup returned an invalid response; using local 3D generation.")
            except PubChemServiceError as exc:
                logger.warning("PubChem SMILES lookup unavailable for '%s': %s", val.canonicalSmiles, exc)
                warnings.append(f"PubChem CID lookup temporarily unavailable ({exc}); using local 3D generation.")

        conf_req = ConformerRequest(
            cid=cid,
            smiles=val.canonicalSmiles,
            formula=val.formula,
            optimize=True,
        )
        conf_res = await conformer_registry.generate_conformer(conf_req)

        return ResolveResponse(
            found=True,
            status="resolved",
            query=clean,
            input_classification=classification,
            resolved=ResolvedMolecule(
                canonicalSmiles=val.canonicalSmiles,
                molecularFormula=val.formula,
                molecularWeight=val.molecularWeight,
                iupacName=iupac_name,
                source="pubchem" if conf_res.provider == "pubchem" else "smiles",
                cid=cid,
                sourceId=str(cid) if cid else None,
            ),
            structure=conf_res.structure,
            message=f"Conformer generated via {conf_res.provider} ({conf_res.method})",
            warnings=warnings,
        )

    return ResolveResponse(
        found=False,
        status="invalid_input",
        query=clean,
        input_classification=classification,
        message=val.errorMessage or f"Invalid SMILES string: '{clean}'",
    )


# ---------------------------------------------------------------------------
# 5. Master Resolution Function
# ---------------------------------------------------------------------------

async def resolve_compound(
    query: str,
    query_type: str = "auto",
    selected_candidate_id: Optional[str] = None,
) -> ResolveResponse:
    """Comprehensive, scientifically honest identity resolution with multi-provider 3D conformers."""
    clean_query = query.strip()
    if not clean_query:
        return ResolveResponse(
            found=False,
            status="invalid_input",
            query=clean_query,
            message="Query cannot be empty.",
        )

    classification = classify_input(clean_query, preferred_type=query_type if query_type != "auto" else None)
    cache_key = f"{clean_query}:{query_type}:{selected_candidate_id or ''}"
    if cache_key in _LOOKUP_CACHE:
        return _LOOKUP_CACHE[cache_key]

    # Handle explicit candidate selection if candidate ID is supplied
    if selected_candidate_id:
        if selected_candidate_id.startswith("pubchem-") or selected_candidate_id.isdigit():
            cid_clean = selected_candidate_id.replace("pubchem-", "")
            resp = await resolve_pubchem_cid(cid_clean)
            if resp.status != "provider_unavailable":
                _LOOKUP_CACHE[cache_key] = resp
            return resp
        elif selected_candidate_id.startswith("saved-"):
            saved_entry = find_in_saved(selected_candidate_id)
            if not saved_entry:
                return ResolveResponse(
                    found=False,
                    status="not_found",
                    query=clean_query,
                    input_classification=classification,
                    message=f"Saved compound '{selected_candidate_id}' was not found.",
                )
            raw_struct = saved_entry.get("structure")
            try:
                struct = MolecularStructurePayload(**raw_struct) if raw_struct else None
            except Exception:
                struct = None
            resp = ResolveResponse(
                found=True,
                status="resolved",
                query=clean_query,
                input_classification=classification,
                resolved=ResolvedMolecule(
                    canonicalSmiles=saved_entry.get("smiles"),
                    molecularFormula=saved_entry.get("formula"),
                    molecularWeight=struct.molecularWeight if struct else 0.0,
                    iupacName=f"{saved_entry.get('name')} [Saved]",
                    source="saved_store",
                    sourceId=saved_entry.get("id"),
                ),
                structure=struct,
                message=f"Retrieved from persistent library ({saved_entry.get('name')})",
            )
            _LOOKUP_CACHE[cache_key] = resp
            return resp

    norm = clean_query.lower()
    norm_no_brackets = norm.replace("[", "").replace("]", "")

    # 1. Saved Compounds in Persistent Store
    # Only match saved entry if query is an explicit saved-ID, an equation, or exact saved custom title
    # Do NOT intercept standard chemical SMILES or molecular formulas (e.g. CCO, CH4) with old saved entries.
    saved_entry = None
    if clean_query.startswith("saved-") or query_type == "saved" or "->" in clean_query or "⇌" in clean_query:
        saved_entry = find_in_saved(clean_query)
    elif query_type in ("auto", "name") and classification.input_type not in ("smiles", "molecular_formula"):
        saved_entry = find_in_saved(clean_query)

    if saved_entry:
        raw_struct = saved_entry.get("structure")
        struct = MolecularStructurePayload(**raw_struct) if raw_struct else None
        if struct and not struct.svg2d:
            smi = saved_entry.get("smiles") or struct.canonicalSmiles
            if smi:
                try:
                    struct.svg2d = generate_2d_depiction_svg(smi)
                except Exception:
                    pass
        resp = ResolveResponse(
            found=True,
            status="resolved",
            query=clean_query,
            input_classification=classification,
            resolved=ResolvedMolecule(
                canonicalSmiles=saved_entry.get("smiles"),
                molecularFormula=saved_entry.get("formula"),
                molecularWeight=struct.molecularWeight if struct else 0.0,
                iupacName=f"{saved_entry.get('name')} [Saved]",
                source="saved-store",
                sourceId=saved_entry.get("id"),
            ),
            structure=struct,
            message=f"Retrieved from persistent library ({saved_entry.get('name')})",
        )
        _LOOKUP_CACHE[cache_key] = resp
        return resp

    # 2. Open-Valence Radical Fragments (e.g. CH3, OH, NH2)
    if norm_no_brackets in RADICAL_LIBRARY or norm in RADICAL_LIBRARY:
        rad = RADICAL_LIBRARY.get(norm_no_brackets) or RADICAL_LIBRARY.get(norm)
        if rad:
            struct = _create_radical_structure(rad)
            resp = ResolveResponse(
                found=True,
                status="resolved",
                query=clean_query,
                input_classification=classification,
                resolved=ResolvedMolecule(
                    canonicalSmiles=rad["smiles"],
                    molecularFormula=rad["formula"],
                    molecularWeight=rad["mw"],
                    iupacName=f"{rad['name']} ({rad['bn']})",
                    source="radical-library",
                ),
                structure=struct,
                message=rad["note"],
            )
            _LOOKUP_CACHE[cache_key] = resp
            return resp

    # 3. Periodic Table Elements (Exact single or two-letter symbols)
    elem = None
    for e in PERIODIC_TABLE:
        if e["symbol"] == clean_query or (len(clean_query) == 1 and e["symbol"].lower() == norm):
            elem = e
            break

    if elem:
        struct = _create_single_atom_structure(elem)
        resp = ResolveResponse(
            found=True,
            status="resolved",
            query=clean_query,
            input_classification=classification,
            resolved=ResolvedMolecule(
                canonicalSmiles=elem["smiles"],
                molecularFormula=elem["symbol"],
                molecularWeight=elem["mass"],
                iupacName=f"{elem['name']} ({elem['bn']})",
                source="periodic-table",
            ),
            structure=struct,
        )
        _LOOKUP_CACHE[cache_key] = resp
        return resp

    # 4. Unknown or Malformed Input (e.g. FL5, X12, random text)
    # Strictly reject without falling back to random catalog synonyms or assigning arbitrary molecules
    if classification.input_type == "unknown":
        resp = ResolveResponse(
            found=False,
            status="not_found",
            query=clean_query,
            input_classification=classification,
            message=f"Chemical not found or invalid formula: '{clean_query}'.",
        )
        _LOOKUP_CACHE[cache_key] = resp
        return resp

    # 5. PubChem CID query
    if classification.input_type == "pubchem_cid":
        resp = await resolve_pubchem_cid(classification.normalized_query)
        if resp.status != "provider_unavailable" and not resp.warnings:
            _LOOKUP_CACHE[cache_key] = resp
        return resp

    # 6. SMILES query
    if classification.input_type == "smiles":
        resp = await resolve_smiles(clean_query, classification)
        if resp.status != "provider_unavailable" and not resp.warnings:
            _LOOKUP_CACHE[cache_key] = resp
        return resp

    # 7. Molecular Formula query
    if classification.input_type == "molecular_formula":
        resp = await resolve_formula(clean_query, classification, selected_candidate_id)
        if resp.status != "provider_unavailable" and not resp.warnings:
            _LOOKUP_CACHE[cache_key] = resp
        return resp

    # 8. Chemical Name query
    if classification.input_type == "chemical_name":
        resp = await resolve_chemical_name(clean_query, classification, selected_candidate_id)
        if resp.status != "provider_unavailable" and not resp.warnings:
            _LOOKUP_CACHE[cache_key] = resp
        return resp

    # Fallback
    resp = ResolveResponse(
        found=False,
        status="not_found",
        query=clean_query,
        input_classification=classification,
        message=f"Could not resolve chemical identity for '{clean_query}'.",
    )
    _LOOKUP_CACHE[cache_key] = resp
    return resp


# ---------------------------------------------------------------------------
# 6. Suggestions Autocomplete Pipeline
# ---------------------------------------------------------------------------

async def _fetch_pubchem_autocomplete(query: str, limit: int = 8) -> List[str]:
    """Fetch compound name suggestions from PubChem Autocomplete API with caching and safe fallback."""
    clean = query.strip()
    if not settings.PUBCHEM_ENABLED or len(clean) < _AUTOCOMPLETE_MIN_CHARS:
        return []
    if clean.isdigit() or clean.lower().startswith("inchi=") or any(ch in clean for ch in "=#@/\\"):
        return []

    cache_key = f"{clean.lower()}:{limit}"
    if cache_key in _AUTOCOMPLETE_CACHE:
        return _AUTOCOMPLETE_CACHE[cache_key]

    try:
        resp = await pubchem_request(
            "GET",
            f"compound/{quote(clean, safe='')}/json",
            base_url=settings.PUBCHEM_AUTOCOMPLETE_URL,
            params={"limit": max(1, min(limit, 20))},
            timeout=3.0,
            max_retries=0,
        )
    except PubChemServiceError as exc:
        logger.debug("PubChem autocomplete unavailable for '%s': %s", clean, exc)
        return []

    if resp.status_code in (400, 404):
        _AUTOCOMPLETE_CACHE[cache_key] = []
        return []

    if resp.status_code != 200:
        return []

    try:
        raw_terms = resp.json().get("dictionary_terms", {}).get("compound", [])
    except ValueError as exc:
        logger.warning("Invalid JSON from PubChem autocomplete for '%s': %s", clean, exc)
        return []

    if not isinstance(raw_terms, list):
        return []

    terms = [t.strip() for t in raw_terms if isinstance(t, str) and t.strip()]
    trimmed = terms[:limit]
    _AUTOCOMPLETE_CACHE[cache_key] = trimmed
    return trimmed


async def search_molecule_suggestions(query: str, limit: int = 8) -> List[Dict[str, Any]]:
    """Instant autocomplete suggestions carrying structured chemical identity objects."""
    q = query.strip().lower()
    if not q:
        return []

    results: List[Dict[str, Any]] = []
    seen = set()
    seen_names = set()

    def _record_name(item: Dict[str, Any]) -> None:
        for field in ("name", "chemicalName"):
            val = item.get(field)
            if isinstance(val, str) and val.strip():
                seen_names.add(val.strip().lower())

    # 1. Saved store
    for s in get_all_saved():
        formula_match = q == s["formula"].lower() or (len(q) >= 2 and s["formula"].lower().startswith(q))
        name_match = q in s["name"].lower()
        eq_match = len(q) >= 3 and bool(s.get("equation")) and q in s["equation"].lower()
        if formula_match or name_match or eq_match:
            key = f"saved:{s['formula'].lower()}:{s['name'].lower()}"
            if key not in seen:
                seen.add(key)
                entry = {
                    "id": s["id"],
                    "candidate_id": s["id"],
                    "displayLabel": s["name"],
                    "chemicalName": s["name"],
                    "molecularFormula": s["formula"],
                    "canonicalSmiles": s["smiles"],
                    "pubchemCID": None,
                    "source": "saved_store",
                    "symbol": s["formula"],
                    "formula": s["formula"],
                    "name": s["name"],
                    "bn": s.get("equation") or "সংরক্ষিত যৌগ",
                    "category": "Saved Compound",
                    "mw": (s.get("structure") or {}).get("molecularWeight", 0.0),
                    "smiles": s["smiles"],
                    "isSaved": True,
                }
                _record_name(entry)
                results.append(entry)

    # 2. Curated Common Compounds (Aspirin, Methane, Water, Ethanol, etc.)
    for comp in COMMON_COMPOUNDS:
        if q in comp["name"].lower() or q in comp["formula"].lower() or q in comp["chemicalName"].lower():
            key = f"common:{comp['cid']}"
            if key not in seen:
                seen.add(key)
                entry = {
                    "id": str(comp["cid"]),
                    "candidate_id": f"pubchem-{comp['cid']}",
                    "displayLabel": f"{comp['name']} ({comp['formula']})",
                    "chemicalName": comp["chemicalName"],
                    "molecularFormula": comp["formula"],
                    "canonicalSmiles": comp["smiles"],
                    "pubchemCID": comp["cid"],
                    "source": "pubchem",
                    "symbol": comp["formula"],
                    "formula": comp["formula"],
                    "name": comp["name"],
                    "bn": comp.get("bn"),
                    "category": comp["category"],
                    "mw": comp["mw"],
                    "smiles": comp["smiles"],
                }
                _record_name(entry)
                results.append(entry)

    # 3. Radicals
    for k, rad in RADICAL_LIBRARY.items():
        if q == k or q in rad["formula"].lower() or q in rad["name"].lower():
            key = f"rad:{rad['formula']}"
            if key not in seen:
                seen.add(key)
                entry = {
                    "id": rad["formula"],
                    "candidate_id": f"rad-{rad['formula'].lower()}",
                    "displayLabel": f"{rad['name']} ({rad['formula']})",
                    "chemicalName": rad["name"],
                    "molecularFormula": rad["formula"],
                    "canonicalSmiles": rad["smiles"],
                    "pubchemCID": None,
                    "source": "radical-library",
                    "symbol": rad["formula"],
                    "formula": rad["formula"],
                    "name": rad["name"],
                    "bn": rad["bn"],
                    "category": "Radical Fragment",
                    "mw": rad["mw"],
                    "smiles": rad["smiles"],
                    "hasLegalCombinations": True,
                }
                _record_name(entry)
                results.append(entry)

    # 4. Elements
    for elem in PERIODIC_TABLE:
        sym = elem["symbol"].lower()
        if sym == q or sym.startswith(q) or q in elem["name"].lower():
            key = f"elem:{elem['symbol']}"
            if key not in seen:
                seen.add(key)
                entry = {
                    "id": elem["symbol"],
                    "candidate_id": f"elem-{elem['symbol'].lower()}",
                    "displayLabel": f"{elem['name']} ({elem['symbol']})",
                    "chemicalName": elem["name"],
                    "molecularFormula": elem["symbol"],
                    "canonicalSmiles": elem["smiles"],
                    "pubchemCID": None,
                    "source": "periodic-table",
                    "symbol": elem["symbol"],
                    "formula": elem["symbol"],
                    "name": elem["name"],
                    "bn": elem["bn"],
                    "category": "Element",
                    "mw": elem["mass"],
                    "smiles": elem["smiles"],
                }
                _record_name(entry)
                results.append(entry)

    # 5. Live PubChem Autocomplete fallback/enrichment when local matches < limit
    if len(results) < limit:
        ac_terms = await _fetch_pubchem_autocomplete(query.strip(), limit=limit)
        for term in ac_terms:
            term_lower = term.lower()
            if term_lower in seen_names:
                continue
            seen_names.add(term_lower)
            results.append({
                "id": f"pubchem-ac-{term_lower}",
                "candidate_id": None,
                "displayLabel": term,
                "chemicalName": term,
                "molecularFormula": None,
                "canonicalSmiles": None,
                "pubchemCID": None,
                "source": "pubchem-autocomplete",
                "symbol": None,
                "formula": None,
                "name": term,
                "bn": None,
                "category": "PubChem",
                "mw": None,
                "smiles": None,
            })
            if len(results) >= limit:
                break

    return results[:limit]

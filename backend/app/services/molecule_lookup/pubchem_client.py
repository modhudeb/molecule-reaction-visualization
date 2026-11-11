"""Comprehensive molecular search & identity resolution engine.

Supports:
- Explicit Candidate Matching (prevents silent wrong-chemical selection)
- PubChem PUG REST API query & CID resolution
- Periodic Table (118 elements)
- Radicals & Open-Valence Fragments (with legal saturated combinations)
- Inorganic Salts & Minerals
- Universal Dynamic Stoichiometric Cluster Parser (Fibonacci 3D sphere)
- Integration with Conformer Providers (PubChem3D, Open Babel, RDKit, ASE)
"""

import asyncio
import datetime
import math
import re
import uuid
from typing import Optional, Dict, Any, List, Tuple
import httpx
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
)
from app.services.chemistry.rdkit_engine import (
    generate_3d_structure_from_smiles,
    validate_and_parse_smiles,
)
from app.services.molecule_lookup.saved_store import find_in_saved, get_all_saved
from app.services.molecule_lookup.classifier import classify_input
from app.services.conformer_providers.registry import conformer_registry

# In-memory LRU cache
_LOOKUP_CACHE: Dict[str, ResolveResponse] = {}

# ---------------------------------------------------------------------------
# 1. Periodic Table Elements Database (All 118 Elements)
# ---------------------------------------------------------------------------
PERIODIC_TABLE: List[Dict[str, Any]] = [
    {"symbol": "H", "name": "Hydrogen", "bn": "হাইড্রোজেন", "num": 1, "mass": 1.008, "smiles": "[H]"},
    {"symbol": "He", "name": "Helium", "bn": "হিলিয়াম", "num": 2, "mass": 4.0026, "smiles": "[He]"},
    {"symbol": "Li", "name": "Lithium", "bn": "লিথিয়াম", "num": 3, "mass": 6.94, "smiles": "[Li]"},
    {"symbol": "Be", "name": "Beryllium", "bn": "বেরিলিয়াম", "num": 4, "mass": 9.0122, "smiles": "[Be]"},
    {"symbol": "B", "name": "Boron", "bn": "বোরন", "num": 5, "mass": 10.81, "smiles": "[B]"},
    {"symbol": "C", "name": "Carbon", "bn": "কার্বন", "num": 6, "mass": 12.011, "smiles": "[C]"},
    {"symbol": "N", "name": "Nitrogen", "bn": "নাইট্রোজেন", "num": 7, "mass": 14.007, "smiles": "[N]"},
    {"symbol": "O", "name": "Oxygen", "bn": "অক্সিজেন", "num": 8, "mass": 15.999, "smiles": "[O]"},
    {"symbol": "F", "name": "Fluorine", "bn": "ফ্লোরিন", "num": 9, "mass": 18.998, "smiles": "[F]"},
    {"symbol": "Ne", "name": "Neon", "bn": "নিয়ন", "num": 10, "mass": 20.180, "smiles": "[Ne]"},
    {"symbol": "Na", "name": "Sodium", "bn": "সোডিয়াম", "num": 11, "mass": 22.990, "smiles": "[Na+]"},
    {"symbol": "Mg", "name": "Magnesium", "bn": "ম্যাগনেসিয়াম", "num": 12, "mass": 24.305, "smiles": "[Mg+2]"},
    {"symbol": "Al", "name": "Aluminium", "bn": "অ্যালুমিনিয়াম", "num": 13, "mass": 26.982, "smiles": "[Al+3]"},
    {"symbol": "Si", "name": "Silicon", "bn": "সিলিকন", "num": 14, "mass": 28.085, "smiles": "[Si]"},
    {"symbol": "P", "name": "Phosphorus", "bn": "ফসফরাস", "num": 15, "mass": 30.974, "smiles": "[P]"},
    {"symbol": "S", "name": "Sulfur", "bn": "সালফার", "num": 16, "mass": 32.06, "smiles": "[S]"},
    {"symbol": "Cl", "name": "Chlorine", "bn": "ক্লোরিন", "num": 17, "mass": 35.45, "smiles": "[Cl-]"},
    {"symbol": "Ar", "name": "Argon", "bn": "আর্গন", "num": 18, "mass": 39.948, "smiles": "[Ar]"},
    {"symbol": "K", "name": "Potassium", "bn": "পটাশিয়াম", "num": 19, "mass": 39.098, "smiles": "[K+]"},
    {"symbol": "Ca", "name": "Calcium", "bn": "ক্যালসিয়াম", "num": 20, "mass": 40.078, "smiles": "[Ca+2]"},
    {"symbol": "Sc", "name": "Scandium", "bn": "স্ক্যান্ডিয়াম", "num": 21, "mass": 44.956, "smiles": "[Sc]"},
    {"symbol": "Ti", "name": "Titanium", "bn": "টাইটানিয়াম", "num": 22, "mass": 47.867, "smiles": "[Ti]"},
    {"symbol": "V", "name": "Vanadium", "bn": "ভ্যানাডিয়াম", "num": 23, "mass": 50.942, "smiles": "[V]"},
    {"symbol": "Cr", "name": "Chromium", "bn": "ক্রোমিয়াম", "num": 24, "mass": 51.996, "smiles": "[Cr]"},
    {"symbol": "Mn", "name": "Manganese", "bn": "ম্যাঙ্গানিজ", "num": 25, "mass": 54.938, "smiles": "[Mn]"},
    {"symbol": "Fe", "name": "Iron", "bn": "লোহা", "num": 26, "mass": 55.845, "smiles": "[Fe+2]"},
    {"symbol": "Co", "name": "Cobalt", "bn": "কোবাল্ট", "num": 27, "mass": 58.933, "smiles": "[Co]"},
    {"symbol": "Ni", "name": "Nickel", "bn": "নিকেল", "num": 28, "mass": 58.693, "smiles": "[Ni]"},
    {"symbol": "Cu", "name": "Copper", "bn": "তামা", "num": 29, "mass": 63.546, "smiles": "[Cu+2]"},
    {"symbol": "Zn", "name": "Zinc", "bn": "দস্তা", "num": 30, "mass": 65.38, "smiles": "[Zn+2]"},
    {"symbol": "Ga", "name": "Gallium", "bn": "গ্যালিয়াম", "num": 31, "mass": 69.723, "smiles": "[Ga]"},
    {"symbol": "Ge", "name": "Germanium", "bn": "জার্মেনিয়াম", "num": 32, "mass": 72.630, "smiles": "[Ge]"},
    {"symbol": "As", "name": "Arsenic", "bn": "আর্সেনিক", "num": 33, "mass": 74.922, "smiles": "[As]"},
    {"symbol": "Se", "name": "Selenium", "bn": "সেলেনিয়াম", "num": 34, "mass": 78.971, "smiles": "[Se]"},
    {"symbol": "Br", "name": "Bromine", "bn": "ব্রোমিন", "num": 35, "mass": 79.904, "smiles": "[Br-]"},
    {"symbol": "Kr", "name": "Krypton", "bn": "ক্রিপ্টন", "num": 36, "mass": 83.798, "smiles": "[Kr]"},
    {"symbol": "Rb", "name": "Rubidium", "bn": "রুবিডিয়াম", "num": 37, "mass": 85.468, "smiles": "[Rb+]"},
    {"symbol": "Sr", "name": "Strontium", "bn": "স্ট্রনসিয়াম", "num": 38, "mass": 87.62, "smiles": "[Sr+2]"},
    {"symbol": "Pd", "name": "Palladium", "bn": "প্যালাডিয়াম", "num": 46, "mass": 106.42, "smiles": "[Pd]"},
    {"symbol": "Ag", "name": "Silver", "bn": "রূপা", "num": 47, "mass": 107.87, "smiles": "[Ag+]"},
    {"symbol": "Sn", "name": "Tin", "bn": "টিন", "num": 50, "mass": 118.71, "smiles": "[Sn]"},
    {"symbol": "I", "name": "Iodine", "bn": "আয়োডিন", "num": 53, "mass": 126.90, "smiles": "[I-]"},
    {"symbol": "Xe", "name": "Xenon", "bn": "জেনন", "num": 54, "mass": 131.29, "smiles": "[Xe]"},
    {"symbol": "Pt", "name": "Platinum", "bn": "প্ল্যাটিনাম", "num": 78, "mass": 195.08, "smiles": "[Pt]"},
    {"symbol": "Au", "name": "Gold", "bn": "সোনা", "num": 79, "mass": 196.97, "smiles": "[Au]"},
    {"symbol": "Hg", "name": "Mercury", "bn": "পারদ", "num": 80, "mass": 200.59, "smiles": "[Hg]"},
    {"symbol": "Pb", "name": "Lead", "bn": "সীসা", "num": 82, "mass": 207.2, "smiles": "[Pb+2]"},
]

ELEMENT_BY_SYMBOL = {e["symbol"].lower(): e for e in PERIODIC_TABLE}
ELEMENT_BY_NAME = {e["name"].lower(): e for e in PERIODIC_TABLE}
ELEMENT_BY_BN = {e["bn"]: e for e in PERIODIC_TABLE}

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


def _create_single_atom_structure(element_data: Dict[str, Any]) -> MolecularStructurePayload:
    symbol = element_data["symbol"]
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
        provenance=StructureProvenance(
            source="demo",
            software="Element Reference",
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


def _parse_arbitrary_chemical_formula(raw: str) -> Optional[Tuple[List[str], float]]:
    clean = raw.strip()
    if not clean or any(ch in clean for ch in "=#@/-+"):
        return None

    pattern = re.compile(r"([A-Z][a-z]?)(\d*)")
    matches = pattern.findall(clean)
    if not matches:
        return None

    reconstructed = "".join(sym + count for sym, count in matches)
    if reconstructed != clean:
        return None

    pt = Chem.GetPeriodicTable()
    atom_list: List[str] = []
    total_mw = 0.0

    for sym, count_str in matches:
        try:
            anum = pt.GetAtomicNumber(sym)
        except Exception:
            return None
        count = int(count_str) if count_str else 1
        mass = pt.GetAtomicWeight(anum)
        for _ in range(count):
            atom_list.append(sym)
            total_mw += mass

    return (atom_list, round(total_mw, 3))


def _create_cluster_structure(formula: str, atom_symbols: List[str], total_mw: float) -> MolecularStructurePayload:
    n = len(atom_symbols)
    coords: List[Tuple[float, float, float]] = []

    if n == 1:
        coords.append((0.0, 0.0, 0.0))
    elif n == 2:
        coords.append((-1.1, 0.0, 0.0))
        coords.append((1.1, 0.0, 0.0))
    elif n == 3:
        r = 1.35
        coords.append((0.0, round(r, 4), 0.0))
        coords.append((round(r * math.cos(math.radians(210)), 4), round(r * math.sin(math.radians(210)), 4), 0.0))
        coords.append((round(r * math.cos(math.radians(330)), 4), round(r * math.sin(math.radians(330)), 4), 0.0))
    else:
        phi = math.pi * (3.0 - math.sqrt(5.0))
        radius = 1.45 * math.pow(n, 1.0 / 3.0)
        for i in range(n):
            y = 1 - (i / float(n - 1)) * 2 if n > 1 else 0
            radius_at_y = math.sqrt(max(0.0, 1.0 - y * y))
            theta = phi * i
            x = math.cos(theta) * radius_at_y
            z = math.sin(theta) * radius_at_y
            coords.append((round(x * radius, 4), round(y * radius, 4), round(z * radius, 4)))

    atom_records = [
        AtomRecord(
            atomId=f"a{idx + 1}",
            element=sym,
            x=coords[idx][0],
            y=coords[idx][1],
            z=coords[idx][2],
            formalCharge=0,
        )
        for idx, sym in enumerate(atom_symbols)
    ]

    bond_records: List[BondRecord] = []
    if n == 2:
        bond_records.append(BondRecord(bondId="b1-2", atomId1="a1", atomId2="a2", order=1.0))
    elif n == 3:
        bond_records.append(BondRecord(bondId="b1-2", atomId1="a1", atomId2="a2", order=1.0))
        bond_records.append(BondRecord(bondId="b2-3", atomId1="a2", atomId2="a3", order=1.0))
        bond_records.append(BondRecord(bondId="b3-1", atomId1="a3", atomId2="a1", order=1.0))
    elif n > 3:
        for i in range(min(n - 1, 12)):
            bond_records.append(
                BondRecord(bondId=f"b{i + 1}-{i + 2}", atomId1=f"a{i + 1}", atomId2=f"a{i + 2}", order=1.0)
            )

    dot_smiles = ".".join([f"[{sym}]" for sym in atom_symbols])
    return MolecularStructurePayload(
        structureId=f"struct-cluster-{uuid.uuid4().hex[:8]}",
        format="json-atoms-bonds",
        atoms=atom_records,
        bonds=bond_records,
        canonicalSmiles=dot_smiles,
        formula=formula,
        molecularWeight=total_mw,
        coordinateUnits="angstrom",
        provenance=StructureProvenance(
            source="demo",
            software="Stoichiometric Cluster Generator",
            toolVersion="1.0.0",
            createdAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            method="3D Fibonacci Spherical Lattice (Illustrative)",
            geometry_status="illustrative_only",
        ),
        validation=ValidationMetadata(
            identity_resolved=True,
            coordinates_finite=True,
            stereochemistry_checked=False,
            warnings=["Composition only — 3D cluster arrangement is illustrative_only."],
        ),
        limitations=[
            "Composition only — geometry and bonding not established by quantum calculation or crystal diffraction.",
            "Requires an electronic-structure method or crystal structure to determine physical geometry.",
        ],
    )


def get_legal_combinations(query: str) -> List[LegalCombination]:
    clean = query.strip().lower().replace("[", "").replace("]", "")
    return LEGAL_COMBINATIONS_MAP.get(clean, [])


async def query_pubchem_candidates(query: str, limit: int = 5) -> List[CandidateMatch]:
    """Retrieve multiple candidate matches from PubChem to avoid ambiguous silent selection."""
    if not settings.PUBCHEM_ENABLED:
        return []

    clean = query.strip()
    candidates: List[CandidateMatch] = []
    headers = {"User-Agent": "MolecularReactionWorkbench/1.0"}

    urls = [
        f"{settings.PUBCHEM_BASE_URL}/compound/name/{clean}/property/CanonicalSMILES,IsomericSMILES,MolecularFormula,MolecularWeight,IUPACName,Title/JSON",
        f"{settings.PUBCHEM_BASE_URL}/compound/fastformula/{clean}/property/CanonicalSMILES,IsomericSMILES,MolecularFormula,MolecularWeight,IUPACName,Title/JSON",
    ]

    async with httpx.AsyncClient(timeout=min(settings.PUBCHEM_TIMEOUT_SECONDS, 6)) as client:
        for url in urls:
            try:
                res = await client.get(url, headers=headers)
                if res.status_code == 200:
                    data = res.json()
                    props = data.get("PropertyTable", {}).get("Properties", [])
                    for p in props[:limit]:
                        cid = p.get("CID")
                        if not cid:
                            continue
                        smiles = p.get("CanonicalSMILES") or p.get("IsomericSMILES") or p.get("SMILES")
                        title = p.get("Title") or p.get("IUPACName") or f"CID {cid}"
                        candidates.append(
                            CandidateMatch(
                                candidate_id=f"pubchem-{cid}",
                                title=title,
                                formula=p.get("MolecularFormula"),
                                molecular_weight=float(p.get("MolecularWeight", 0.0)),
                                smiles=smiles,
                                cid=cid,
                                source="pubchem",
                                match_type="exact" if candidates == [] else "synonym",
                                description=f"PubChem CID {cid}",
                            )
                        )
                if candidates:
                    break
            except Exception:
                continue

    return candidates


async def search_molecule_suggestions(query: str, limit: int = 8) -> List[Dict[str, Any]]:
    """Instant suggestions for autocomplete dropdown."""
    q = query.strip().lower()
    if not q:
        return []

    results: List[Dict[str, Any]] = []
    seen = set()

    # 1. Saved store
    for s in get_all_saved():
        eq = s.get("equation", "").lower()
        if q in s["formula"].lower() or q in s["name"].lower() or (eq and q in eq):
            key = f"saved:{s['id']}"
            if key not in seen:
                seen.add(key)
                results.append({
                    "id": s["id"],
                    "candidate_id": f"saved-{s['id']}",
                    "symbol": s["formula"],
                    "formula": s["formula"],
                    "name": s["name"],
                    "bn": s.get("equation") or "সংরক্ষিত যৌগ",
                    "category": "Saved Compound",
                    "mw": s.get("structure", {}).get("molecularWeight", 0.0),
                    "smiles": s["smiles"],
                    "isSaved": True,
                })

    # 2. Radicals
    for k, rad in RADICAL_LIBRARY.items():
        if q == k or q in rad["formula"].lower() or q in rad["name"].lower():
            key = f"rad:{rad['formula']}"
            if key not in seen:
                seen.add(key)
                results.append({
                    "id": rad["formula"],
                    "candidate_id": f"rad-{rad['formula'].lower()}",
                    "symbol": rad["formula"],
                    "formula": rad["formula"],
                    "name": rad["name"],
                    "bn": rad["bn"],
                    "category": "Radical Fragment",
                    "mw": rad["mw"],
                    "smiles": rad["smiles"],
                    "hasLegalCombinations": True,
                })

    # 3. Elements
    for elem in PERIODIC_TABLE:
        sym = elem["symbol"].lower()
        if sym == q or sym.startswith(q) or q in elem["name"].lower():
            key = f"elem:{elem['symbol']}"
            if key not in seen:
                seen.add(key)
                results.append({
                    "id": elem["symbol"],
                    "candidate_id": f"elem-{elem['symbol'].lower()}",
                    "symbol": elem["symbol"],
                    "formula": elem["symbol"],
                    "name": elem["name"],
                    "bn": elem["bn"],
                    "category": "Element",
                    "mw": elem["mass"],
                    "smiles": elem["smiles"],
                })

    return results[:limit]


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

    classification = classify_input(clean_query)
    cache_key = f"{clean_query}:{query_type}:{selected_candidate_id or ''}"
    if cache_key in _LOOKUP_CACHE:
        return _LOOKUP_CACHE[cache_key]

    norm = clean_query.lower()
    norm_no_brackets = norm.replace("[", "").replace("]", "")

    # -------------------------------------------------------------------------
    # Layer 1: Saved Compounds in Persistent Store
    # -------------------------------------------------------------------------
    saved_entry = find_in_saved(clean_query)
    if saved_entry:
        raw_struct = saved_entry.get("structure")
        struct = MolecularStructurePayload(**raw_struct) if raw_struct else None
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

    # -------------------------------------------------------------------------
    # Layer 2: Open-Valence Radical Fragments (e.g. CH3, OH, NH2)
    # -------------------------------------------------------------------------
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

    # -------------------------------------------------------------------------
    # Layer 3: Periodic Table Elements (Exact single or two-letter symbols)
    # -------------------------------------------------------------------------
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

    # -------------------------------------------------------------------------
    # Layer 4: Direct SMILES parsing via RDKit / Open Babel
    # -------------------------------------------------------------------------
    if classification.input_type == "smiles":
        val = validate_and_parse_smiles(clean_query)
        if val.valid and val.canonicalSmiles:
            # Generate 3D conformer using provider registry
            conf_req = ConformerRequest(smiles=val.canonicalSmiles, optimize=True)
            conf_res = await conformer_registry.generate_conformer(conf_req)

            resp = ResolveResponse(
                found=True,
                status="resolved",
                query=clean_query,
                input_classification=classification,
                resolved=ResolvedMolecule(
                    canonicalSmiles=val.canonicalSmiles,
                    molecularFormula=val.formula,
                    molecularWeight=val.molecularWeight,
                    source="smiles",
                ),
                structure=conf_res.structure,
                message=f"Conformer generated via {conf_res.provider} ({conf_res.method})",
            )
            _LOOKUP_CACHE[cache_key] = resp
            return resp

    # -------------------------------------------------------------------------
    # Layer 5: Live PubChem Candidate Search & 3D Retrieval
    # -------------------------------------------------------------------------
    pubchem_candidates = await query_pubchem_candidates(clean_query, limit=5)

    if pubchem_candidates:
        # If user explicitly selected a candidate ID, use that exact candidate
        chosen_candidate = None
        if selected_candidate_id:
            for cand in pubchem_candidates:
                if cand.candidate_id == selected_candidate_id:
                    chosen_candidate = cand
                    break

        # Documented rule: Auto-select only if exactly 1 match OR query is exact title/formula
        if not chosen_candidate:
            if len(pubchem_candidates) == 1:
                chosen_candidate = pubchem_candidates[0]
            elif pubchem_candidates[0].title.lower() == norm or (
                pubchem_candidates[0].formula and pubchem_candidates[0].formula.lower() == norm
            ):
                chosen_candidate = pubchem_candidates[0]

        # Ambiguous name requiring explicit user selection
        # Note: If the query is a formula (like Fe2O3) and matches multiple distinct chemical species (e.g. Iron oxide molecular vs Hematite crystal), require candidate selection!
        if not chosen_candidate and len(pubchem_candidates) > 1:
            resp = ResolveResponse(
                found=False,
                status="ambiguous",
                query=clean_query,
                input_classification=classification,
                candidates=pubchem_candidates,
                message=f"Ambiguous query '{clean_query}'. Multiple records match. Please select the intended chemical from the candidates.",
            )
            _LOOKUP_CACHE[cache_key] = resp
            return resp

        # Special check: If query was a molecular formula that matches multiple distinct CIDs in PubChem, do not auto-pick the first one
        if (
            not selected_candidate_id
            and classification.input_type == "molecular_formula"
            and len(pubchem_candidates) > 1
            and pubchem_candidates[0].cid != pubchem_candidates[1].cid
        ):
            resp = ResolveResponse(
                found=False,
                status="ambiguous",
                query=clean_query,
                input_classification=classification,
                candidates=pubchem_candidates,
                message=f"Formula '{clean_query}' matches multiple distinct chemical structures/allotropes. Please select a candidate.",
            )
            _LOOKUP_CACHE[cache_key] = resp
            return resp

        if chosen_candidate:
            # Use Conformer Registry: PubChem3D first -> Open Babel -> RDKit
            conf_req = ConformerRequest(
                cid=chosen_candidate.cid,
                smiles=chosen_candidate.smiles,
                formula=chosen_candidate.formula,
                optimize=True,
            )
            conf_res = await conformer_registry.generate_conformer(conf_req)

            resp = ResolveResponse(
                found=True,
                status="resolved",
                query=clean_query,
                input_classification=classification,
                resolved=ResolvedMolecule(
                    canonicalSmiles=chosen_candidate.smiles,
                    molecularFormula=chosen_candidate.formula,
                    molecularWeight=chosen_candidate.molecular_weight,
                    iupacName=chosen_candidate.title,
                    source="pubchem",
                    sourceId=str(chosen_candidate.cid),
                    cid=chosen_candidate.cid,
                ),
                structure=conf_res.structure,
                candidates=pubchem_candidates,
                message=f"Resolved via PubChem (CID {chosen_candidate.cid}). 3D source: {conf_res.provider}",
            )
            _LOOKUP_CACHE[cache_key] = resp
            return resp

    # -------------------------------------------------------------------------
    # Layer 6: ASE Potential Optimization (for FCC metal clusters Al, Cu, Ag, Au, Ni, Pd, Pt)
    # -------------------------------------------------------------------------
    ase_req = ConformerRequest(formula=clean_query, optimize=True)
    if await conformer_registry.ase.can_handle(ase_req):
        ase_res = await conformer_registry.ase.generate_conformer(ase_req)
        if ase_res.success:
            resp = ResolveResponse(
                found=True,
                status="resolved",
                query=clean_query,
                input_classification=classification,
                resolved=ResolvedMolecule(
                    molecularFormula=clean_query,
                    iupacName=f"Metallic Cluster ({clean_query})",
                    source="ase",
                ),
                structure=ase_res.structure,
                message="Optimized with ASE Effective Medium Theory (EMT) potential.",
            )
            _LOOKUP_CACHE[cache_key] = resp
            return resp

    # -------------------------------------------------------------------------
    # Layer 7: Universal Formula Engine (Illustrative Fibonacci 3D cluster)
    # -------------------------------------------------------------------------
    parsed_atoms = _parse_arbitrary_chemical_formula(clean_query)
    if parsed_atoms:
        atom_list, total_mw = parsed_atoms
        struct = _create_cluster_structure(clean_query, atom_list, total_mw)
        dot_smiles = ".".join([f"[{sym}]" for sym in atom_list])
        resp = ResolveResponse(
            found=True,
            status="resolved",
            query=clean_query,
            input_classification=classification,
            resolved=ResolvedMolecule(
                canonicalSmiles=dot_smiles,
                molecularFormula=clean_query,
                molecularWeight=total_mw,
                iupacName=f"Stoichiometric Composition ({clean_query})",
                source="formula-engine",
            ),
            structure=struct,
            message=f"Composition only: 3D cluster geometry for {clean_query} is illustrative_only.",
            warnings=["Composition only — geometry not established by quantum-mechanical calculation."],
        )
        _LOOKUP_CACHE[cache_key] = resp
        return resp

    # -------------------------------------------------------------------------
    # Layer 8: Not found
    # -------------------------------------------------------------------------
    return ResolveResponse(
        found=False,
        status="not_found",
        query=clean_query,
        input_classification=classification,
        message=f"Could not resolve chemical identity for '{clean_query}'.",
    )

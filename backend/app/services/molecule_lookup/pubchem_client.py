"""Comprehensive molecular search engine: Elements (He, Cu, Fe), Inorganic Salts (CuSO4, NaCl, H2O), Organics, Radicals (CH3), Saved Compounds, and PubChem."""

import asyncio
import re
from typing import Optional, Dict, Any, List
import httpx

from app.core.config import settings
from app.schemas.molecular import (
    ResolvedMolecule,
    ResolveResponse,
    AtomRecord,
    BondRecord,
    MolecularStructurePayload,
    StructureProvenance,
    LegalCombination,
)
from app.services.chemistry.rdkit_engine import (
    generate_3d_structure_from_smiles,
    validate_and_parse_smiles,
)
from app.services.molecule_lookup.saved_store import find_in_saved, get_all_saved

# ---------------------------------------------------------------------------
# 1. Periodic Table Elements Database (All standard chemical elements)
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
    {"symbol": "Ag", "name": "Silver", "bn": "রূপা", "num": 47, "mass": 107.87, "smiles": "[Ag+]"},
    {"symbol": "Sn", "name": "Tin", "bn": "টিন", "num": 50, "mass": 118.71, "smiles": "[Sn]"},
    {"symbol": "I", "name": "Iodine", "bn": "আয়োডিন", "num": 53, "mass": 126.90, "smiles": "[I-]"},
    {"symbol": "Xe", "name": "Xenon", "bn": "জেনন", "num": 54, "mass": 131.29, "smiles": "[Xe]"},
    {"symbol": "Ba", "name": "Barium", "bn": "বেরিয়াম", "num": 56, "mass": 137.33, "smiles": "[Ba+2]"},
    {"symbol": "Pt", "name": "Platinum", "bn": "প্ল্যাটিনাম", "num": 78, "mass": 195.08, "smiles": "[Pt]"},
    {"symbol": "Au", "name": "Gold", "bn": "সোনা", "num": 79, "mass": 196.97, "smiles": "[Au]"},
    {"symbol": "Hg", "name": "Mercury", "bn": "পারদ", "num": 80, "mass": 200.59, "smiles": "[Hg]"},
    {"symbol": "Pb", "name": "Lead", "bn": "সীসা", "num": 82, "mass": 207.2, "smiles": "[Pb+2]"},
    {"symbol": "U", "name": "Uranium", "bn": "ইউরেনিয়াম", "num": 92, "mass": 238.03, "smiles": "[U]"},
]

ELEMENT_BY_SYMBOL = {e["symbol"].lower(): e for e in PERIODIC_TABLE}
ELEMENT_BY_NAME = {e["name"].lower(): e for e in PERIODIC_TABLE}
ELEMENT_BY_BN = {e["bn"]: e for e in PERIODIC_TABLE}

# ---------------------------------------------------------------------------
# 2. Open-Valence Radicals & Fragments (e.g. CH3, OH, NH2)
# ---------------------------------------------------------------------------
RADICAL_LIBRARY: Dict[str, Dict[str, Any]] = {
    "ch3": {
        "formula": "CH3",
        "name": "Methyl Radical",
        "bn": "মিথাইল মূলক",
        "mw": 15.035,
        "smiles": "[CH3]",
        "aliases": ["ch3", "[ch3]", "methyl", "methyl radical", "মিথাইল"],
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
        "note": "Open-valence radical fragment (one unpaired electron). Explore legal saturated combinations.",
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
        "note": "Open-valence amino radical. Forms ammonia, methylamine, and hydrazines.",
    },
}

# ---------------------------------------------------------------------------
# 3. Legal Saturated Combinations for Radicals
# ---------------------------------------------------------------------------
LEGAL_COMBINATIONS_MAP: Dict[str, List[LegalCombination]] = {
    "ch3": [
        LegalCombination(formula="CH4", name="Methane", smiles="C", bn="মিথেন", description="Fully saturated alkane; simplest natural gas component."),
        LegalCombination(formula="C2H6", name="Ethane", smiles="CC", bn="ইথেন", description="Radical-radical homocoupling (CH3• + •CH3)."),
        LegalCombination(formula="CH3OH", name="Methanol", smiles="CO", bn="মিথানল", description="Methyl alcohol; basic solvent and energy carrier."),
        LegalCombination(formula="CH3Cl", name="Chloromethane", smiles="CCl", bn="মিথাইল ক্লোরাইড", description="Stable alkyl chloride reagent."),
        LegalCombination(formula="CH3COOH", name="Acetic Acid", smiles="CC(=O)O", bn="অ্যাসিটিক এসিড", description="Carboxylic acid; component of vinegar."),
        LegalCombination(formula="CH3Br", name="Bromomethane", smiles="CBr", bn="মিথাইল ব্রোমাইড", description="Alkyl halide electrophile in SN2 reactions."),
        LegalCombination(formula="CH3NH2", name="Methylamine", smiles="CN", bn="মিথাইলঅ্যামিন", description="Primary aliphatic amine nucleophile."),
        LegalCombination(formula="CH3COCH3", name="Acetone", smiles="CC(=O)C", bn="অ্যাসিটোন", description="Universal polar aprotic laboratory solvent."),
    ],
    "oh": [
        LegalCombination(formula="H2O", name="Water", smiles="O", bn="পানি", description="Hydrogen oxide; essential neutral polar solvent."),
        LegalCombination(formula="H2O2", name="Hydrogen Peroxide", smiles="OO", bn="হাইড্রোজেন পারক্সাইড", description="Stable oxygen-oxygen single bond oxidant."),
        LegalCombination(formula="CH3OH", name="Methanol", smiles="CO", bn="মিথানল", description="Hydroxyl linked to methyl group."),
        LegalCombination(formula="C2H5OH", name="Ethanol", smiles="CCO", bn="ইথানল", description="Aliphatic alcohol; solvent and biofuel."),
        LegalCombination(formula="NaOH", name="Sodium Hydroxide", smiles="[Na+].[OH-]", bn="সোডিয়াম হাইড্রোক্সাইড", description="Inorganic strong ionic base."),
    ],
    "nh2": [
        LegalCombination(formula="NH3", name="Ammonia", smiles="N", bn="অ্যামোনিয়া", description="Hydride of nitrogen; Lewis base."),
        LegalCombination(formula="CH3NH2", name="Methylamine", smiles="CN", bn="মিথাইলঅ্যামিন", description="Primary alkylamine."),
        LegalCombination(formula="N2H4", name="Hydrazine", smiles="NN", bn="হাইড্রাজিন", description="Diamino dimer; strong reducing agent."),
        LegalCombination(formula="NH2OH", name="Hydroxylamine", smiles="NO", bn="হাইড্রোক্সিলেমিন", description="Bifunctional amine-alcohol."),
    ],
}

# ---------------------------------------------------------------------------
# 4. Comprehensive Inorganic Salts and Laboratory Chemical Library
# ---------------------------------------------------------------------------
INORGANIC_AND_COMMON_CHEMICALS: Dict[str, Dict[str, Any]] = {
    # Salts & Minerals
    "cuso4": {
        "formula": "CuSO4",
        "name": "Copper(II) Sulfate",
        "bn": "কপার(II) সালফেট",
        "mw": 159.61,
        "smiles": "[Cu+2].[O-]S(=O)(=O)[O-]",
        "aliases": ["copper sulfate", "blue vitriol", "cuso4", "কপার সালফেট"],
        "atoms": [
            {"element": "Cu", "x": 0.0, "y": 0.0, "z": 0.0, "charge": 2},
            {"element": "S", "x": 2.4, "y": 0.0, "z": 0.0, "charge": 0},
            {"element": "O", "x": 2.4, "y": 1.45, "z": 0.0, "charge": -1},
            {"element": "O", "x": 2.4, "y": -1.45, "z": 0.0, "charge": -1},
            {"element": "O", "x": 3.4, "y": 0.0, "z": 1.05, "charge": 0},
            {"element": "O", "x": 1.4, "y": 0.0, "z": -1.05, "charge": 0},
        ],
        "bonds": [
            {"atomId1": "a2", "atomId2": "a3", "order": 1.5},
            {"atomId1": "a2", "atomId2": "a4", "order": 1.5},
            {"atomId1": "a2", "atomId2": "a5", "order": 2.0},
            {"atomId1": "a2", "atomId2": "a6", "order": 2.0},
        ],
    },
    "h2o": {
        "formula": "H2O",
        "name": "Water",
        "bn": "পানি",
        "mw": 18.015,
        "smiles": "O",
        "aliases": ["water", "aqua", "h2o", "জল", "পানি"],
        "atoms": [
            {"element": "O", "x": 0.0, "y": 0.0, "z": 0.117},
            {"element": "H", "x": 0.0, "y": 0.757, "z": -0.469},
            {"element": "H", "x": 0.0, "y": -0.757, "z": -0.469},
        ],
        "bonds": [
            {"atomId1": "a1", "atomId2": "a2", "order": 1.0},
            {"atomId1": "a1", "atomId2": "a3", "order": 1.0},
        ],
    },
    "nacl": {
        "formula": "NaCl",
        "name": "Sodium Chloride",
        "bn": "সোডিয়াম ক্লোরাইড (লবণ)",
        "mw": 58.44,
        "smiles": "[Na+].[Cl-]",
        "aliases": ["salt", "table salt", "sodium chloride", "nacl", "লবণ"],
        "atoms": [
            {"element": "Na", "x": -1.18, "y": 0.0, "z": 0.0, "charge": 1},
            {"element": "Cl", "x": 1.18, "y": 0.0, "z": 0.0, "charge": -1},
        ],
        "bonds": [{"atomId1": "a1", "atomId2": "a2", "order": 1.0}],
    },
    "cacl2": {
        "formula": "CaCl2",
        "name": "Calcium Chloride",
        "bn": "ক্যালসিয়াম ক্লোরাইড",
        "mw": 110.98,
        "smiles": "[Cl-].[Ca+2].[Cl-]",
        "aliases": ["calcium chloride", "cacl2"],
    },
    "h2so4": {
        "formula": "H2SO4",
        "name": "Sulfuric Acid",
        "bn": "সালফিউরিক এসিড",
        "mw": 98.079,
        "smiles": "OS(=O)(=O)O",
        "aliases": ["sulfuric acid", "h2so4", "সালফিউরিক এসিড"],
    },
    "hcl": {
        "formula": "HCl",
        "name": "Hydrochloric Acid",
        "bn": "হাইড্রোক্লোরিক এসিড",
        "mw": 36.46,
        "smiles": "Cl",
        "aliases": ["hydrochloric acid", "hcl"],
    },
    "hno3": {
        "formula": "HNO3",
        "name": "Nitric Acid",
        "bn": "নাইট্রিক এসিড",
        "mw": 63.01,
        "smiles": "[N+](=O)(O)[O-]",
        "aliases": ["nitric acid", "hno3"],
    },
    "naoh": {
        "formula": "NaOH",
        "name": "Sodium Hydroxide",
        "bn": "সোডিয়াম হাইড্রোক্সাইড (কস্টিক সোডা)",
        "mw": 39.997,
        "smiles": "[Na+].[OH-]",
        "aliases": ["sodium hydroxide", "caustic soda", "naoh"],
    },
    "caco3": {
        "formula": "CaCO3",
        "name": "Calcium Carbonate",
        "bn": "ক্যালসিয়াম কার্বনেট (চুনাপাথর)",
        "mw": 100.09,
        "smiles": "[Ca+2].[O-]C(=O)[O-]",
        "aliases": ["calcium carbonate", "limestone", "caco3"],
    },
    "fe2o3": {
        "formula": "Fe2O3",
        "name": "Iron(III) Oxide",
        "bn": "আয়রন(III) অক্সাইড (মরিচা)",
        "mw": 159.69,
        "smiles": "O=[Fe]O[Fe]=O",
        "aliases": ["iron oxide", "rust", "fe2o3"],
    },
    "co2": {
        "formula": "CO2",
        "name": "Carbon Dioxide",
        "bn": "কার্বন ডাই অক্সাইড",
        "mw": 44.01,
        "smiles": "O=C=O",
        "aliases": ["carbon dioxide", "co2"],
    },
    "nh3": {
        "formula": "NH3",
        "name": "Ammonia",
        "bn": "অ্যামোনিয়া",
        "mw": 17.031,
        "smiles": "N",
        "aliases": ["ammonia", "nh3"],
    },
    "ch4": {
        "formula": "CH4",
        "name": "Methane",
        "bn": "মিথেন",
        "mw": 16.04,
        "smiles": "C",
        "aliases": ["methane", "ch4"],
    },
    "c6h12o6": {
        "formula": "C6H12O6",
        "name": "D-Glucose",
        "bn": "গ্লুকোজ",
        "mw": 180.16,
        "smiles": "OC[C@H]1OC(O)[C@H](O)[C@@H](O)[C@@H]1O",
        "aliases": ["glucose", "dextrose", "c6h12o6"],
    },
    "ethanol": {
        "formula": "C2H6O",
        "name": "Ethanol",
        "bn": "ইথানল",
        "mw": 46.069,
        "smiles": "CCO",
        "aliases": ["ethanol", "ethyl alcohol", "cco"],
    },
    "acetic acid": {
        "formula": "C2H4O2",
        "name": "Acetic Acid",
        "bn": "অ্যাসিটিক এসিড",
        "mw": 60.052,
        "smiles": "CC(=O)O",
        "aliases": ["acetic acid", "vinegar", "cc(=o)o"],
    },
    "cyclopentadiene": {
        "formula": "C5H6",
        "name": "Cyclopentadiene",
        "bn": "সাইক্লোপেন্টাডাইন",
        "mw": 66.103,
        "smiles": "C1=CCC=C1",
        "aliases": ["cyclopentadiene", "c1=ccc=c1", "c1=cccc1"],
    },
    "maleic anhydride": {
        "formula": "C4H2O3",
        "name": "Maleic Anhydride",
        "bn": "ম্যালিয়িক অ্যানহাইড্রাইড",
        "mw": 98.057,
        "smiles": "O=C1C=CC(=O)O1",
        "aliases": ["maleic anhydride", "o=c1c=cc(=o)o1", "o=c1oc(=o)c=c1"],
    },
    "benzene": {
        "formula": "C6H6",
        "name": "Benzene",
        "bn": "বেনজিন",
        "mw": 78.114,
        "smiles": "c1ccccc1",
        "aliases": ["benzene", "c1ccccc1"],
    },
    "bromomethane": {
        "formula": "CH3Br",
        "name": "Bromomethane",
        "bn": "ব্রোমোমিথেন",
        "mw": 94.939,
        "smiles": "CBr",
        "aliases": ["bromomethane", "methyl bromide", "cbr"],
    },
    "methanol": {
        "formula": "CH3OH",
        "name": "Methanol",
        "bn": "মিথানল",
        "mw": 32.042,
        "smiles": "CO",
        "aliases": ["methanol", "wood alcohol", "ch3oh", "ch4o", "co"],
    },
    "ethane": {
        "formula": "C2H6",
        "name": "Ethane",
        "bn": "ইথেন",
        "mw": 30.07,
        "smiles": "CC",
        "aliases": ["ethane", "c2h6", "cc"],
    },
    "chloromethane": {
        "formula": "CH3Cl",
        "name": "Chloromethane",
        "bn": "মিথাইল ক্লোরাইড",
        "mw": 50.49,
        "smiles": "CCl",
        "aliases": ["chloromethane", "methyl chloride", "ch3cl", "ccl"],
    },
    "methylamine": {
        "formula": "CH3NH2",
        "name": "Methylamine",
        "bn": "মিথাইলঅ্যামিন",
        "mw": 31.057,
        "smiles": "CN",
        "aliases": ["methylamine", "ch3nh2", "cn", "ch5n"],
    },
    "acetone": {
        "formula": "CH3COCH3",
        "name": "Acetone",
        "bn": "অ্যাসিটোন",
        "mw": 58.08,
        "smiles": "CC(=O)C",
        "aliases": ["acetone", "propanone", "ch3coch3", "c3h6o", "cc(=o)c"],
    },
}

_LOOKUP_CACHE: Dict[str, ResolveResponse] = {}


def _create_single_atom_structure(element_data: Dict[str, Any]) -> MolecularStructurePayload:
    """Create a 3D structure for an isolated chemical atom."""
    symbol = element_data["symbol"]
    return MolecularStructurePayload(
        structureId=f"elem-{symbol.lower()}",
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
            toolVersion="1.0.0",
            createdAt="2026-11-09T00:00:00Z",
            method="Periodic Table Ground State",
        ),
    )


def _create_radical_structure(rad_data: Dict[str, Any]) -> MolecularStructurePayload:
    """Create a 3D structure for an open-valence radical fragment."""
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
        structureId=f"rad-{rad_data['formula'].lower()}",
        format="json-atoms-bonds",
        atoms=atom_records,
        bonds=bond_records,
        canonicalSmiles=rad_data["smiles"],
        formula=rad_data["formula"],
        molecularWeight=rad_data["mw"],
        coordinateUnits="angstrom",
        provenance=StructureProvenance(
            source="demo",
            toolVersion="1.0.0",
            createdAt="2026-11-09T00:00:00Z",
            method="Planar Radical Geometry",
        ),
    )


def get_legal_combinations(query: str) -> List[LegalCombination]:
    """Retrieve verified legal saturated molecules for a given radical or fragment query."""
    q = query.strip().lower().replace("[", "").replace("]", "")
    return LEGAL_COMBINATIONS_MAP.get(q, [])


def search_molecule_suggestions(query: str, limit: int = 10) -> List[Dict[str, Any]]:
    """Instant autocompletion search across saved items, elements, formulas, and compounds."""
    q = query.strip().lower()
    if not q:
        # Return common suggestions + saved items
        saved = get_all_saved()
        out = []
        for s in saved[:4]:
            out.append({
                "id": s["id"],
                "symbol": s["formula"],
                "formula": s["formula"],
                "name": s["name"],
                "bn": s.get("equation") or "সংরক্ষিত যৌগ",
                "category": "Saved Compound / Equation",
                "mw": s.get("structure", {}).get("molecularWeight", 0.0),
                "smiles": s["smiles"],
                "isSaved": True,
            })
        return out

    results: List[Dict[str, Any]] = []
    seen = set()

    # 1. Search persistent saved compounds and equations
    saved_items = get_all_saved()
    for s in saved_items:
        eq = s.get("equation", "").lower()
        if (
            q in s["formula"].lower()
            or q in s["name"].lower()
            or q in s["smiles"].lower()
            or (eq and q in eq)
        ):
            key = f"saved:{s['id']}"
            if key not in seen:
                seen.add(key)
                results.append({
                    "id": s["id"],
                    "symbol": s["formula"],
                    "formula": s["formula"],
                    "name": s["name"],
                    "bn": s.get("equation") or "সংরক্ষিত যৌগ",
                    "category": "Saved Compound / Equation",
                    "mw": s.get("structure", {}).get("molecularWeight", 0.0),
                    "smiles": s["smiles"],
                    "isSaved": True,
                })

    # 2. Check open-valence radicals (e.g. CH3, OH, NH2)
    for k, rad in RADICAL_LIBRARY.items():
        if q == k or q in rad["formula"].lower() or q in rad["name"].lower():
            key = f"rad:{rad['formula']}"
            if key not in seen:
                seen.add(key)
                results.append({
                    "id": rad["formula"],
                    "symbol": rad["formula"],
                    "formula": rad["formula"],
                    "name": rad["name"],
                    "bn": rad["bn"],
                    "category": "Radical Fragment (Open Valence)",
                    "mw": rad["mw"],
                    "smiles": rad["smiles"],
                    "hasLegalCombinations": True,
                })

    # 3. Exact or prefix match on elements (e.g. He, Cu, Fe, H)
    for elem in PERIODIC_TABLE:
        sym = elem["symbol"].lower()
        name = elem["name"].lower()
        bn = elem["bn"].lower()
        if sym == q or sym.startswith(q) or q in name or q in bn:
            key = f"elem:{elem['symbol']}"
            if key not in seen:
                seen.add(key)
                results.append({
                    "id": elem["symbol"],
                    "symbol": elem["symbol"],
                    "formula": elem["symbol"],
                    "name": elem["name"],
                    "bn": elem["bn"],
                    "category": "Element / Atom",
                    "mw": elem["mass"],
                    "smiles": elem["smiles"],
                })

    # 4. Match in inorganic and curated library (CuSO4, H2O, NaCl, etc.)
    for k, chem in INORGANIC_AND_COMMON_CHEMICALS.items():
        matched = False
        if q == k or q in chem["formula"].lower() or q in chem["name"].lower() or q in chem.get("bn", "").lower():
            matched = True
        elif any(q in alias for alias in chem.get("aliases", [])):
            matched = True

        if matched:
            key = f"chem:{chem['formula']}"
            if key not in seen:
                seen.add(key)
                results.append({
                    "id": chem["formula"],
                    "symbol": chem["formula"],
                    "formula": chem["formula"],
                    "name": chem["name"],
                    "bn": chem.get("bn", chem["name"]),
                    "category": "Compound / Molecule",
                    "mw": chem["mw"],
                    "smiles": chem["smiles"],
                })

    return results[:limit]


async def resolve_compound(query: str, query_type: str = "auto") -> ResolveResponse:
    """Resolve ANY chemical input: Atom (He), Radical (CH3), Formula (CuSO4, H2O), Name, Saved Equation, or SMILES."""
    clean_query = query.strip()
    if not clean_query:
        return ResolveResponse(
            found=False,
            query=query,
            message="Please enter a chemical formula, element, or SMILES.",
        )

    cache_key = f"{query_type}:{clean_query.lower()}"
    if cache_key in _LOOKUP_CACHE:
        return _LOOKUP_CACHE[cache_key]

    norm = clean_query.lower()
    norm_no_brackets = norm.replace("[", "").replace("]", "")

    # 0. Check persistent saved compounds and equations
    saved_entry = find_in_saved(clean_query)
    if saved_entry:
        raw_struct = saved_entry.get("structure")
        struct = MolecularStructurePayload(**raw_struct) if raw_struct else None
        resp = ResolveResponse(
            found=True,
            query=clean_query,
            resolved=ResolvedMolecule(
                canonicalSmiles=saved_entry.get("smiles"),
                molecularFormula=saved_entry.get("formula"),
                molecularWeight=struct.molecularWeight if struct else 0.0,
                iupacName=f"{saved_entry.get('name')} [Saved: {saved_entry.get('equation') or ''}]",
                source="saved-store",
                sourceId=saved_entry.get("id"),
            ),
            structure=struct,
            message=f"Retrieved from persistent library ({saved_entry.get('equation') or saved_entry.get('name')})",
        )
        _LOOKUP_CACHE[cache_key] = resp
        return resp

    # 1. Check open-valence radical fragments (e.g. CH3, OH, NH2)
    if norm_no_brackets in RADICAL_LIBRARY or norm in RADICAL_LIBRARY:
        rad = RADICAL_LIBRARY.get(norm_no_brackets) or RADICAL_LIBRARY.get(norm)
        if rad:
            struct = _create_radical_structure(rad)
            resp = ResolveResponse(
                found=True,
                query=clean_query,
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

    # 2. Check Periodic Table Element Symbol (Exact case match for 2-letter symbols like Co, Fe, Cu, He; or single letter H, C, O, N)
    elem = None
    for e in PERIODIC_TABLE:
        if e["symbol"] == clean_query or (len(clean_query) == 1 and e["symbol"].lower() == norm):
            elem = e
            break

    if elem:
        struct = _create_single_atom_structure(elem)
        resp = ResolveResponse(
            found=True,
            query=clean_query,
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

    # Check Element Name in English or Bengali
    if norm in ELEMENT_BY_NAME or clean_query in ELEMENT_BY_BN:
        elem = ELEMENT_BY_NAME.get(norm) or ELEMENT_BY_BN.get(clean_query)
        if elem:
            struct = _create_single_atom_structure(elem)
            resp = ResolveResponse(
                found=True,
                query=clean_query,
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

    # 3. Check Inorganic & Common Chemicals Library (CuSO4, H2O, NaCl, etc.)
    for k, chem in INORGANIC_AND_COMMON_CHEMICALS.items():
        if (
            norm == k
            or norm == chem["formula"].lower()
            or norm in [a.lower() for a in chem.get("aliases", [])]
        ):
            if "atoms" in chem:
                atom_records = [
                    AtomRecord(
                        atomId=f"a{idx + 1}",
                        element=a["element"],
                        x=a["x"],
                        y=a["y"],
                        z=a["z"],
                        formalCharge=a.get("charge", 0),
                    )
                    for idx, a in enumerate(chem["atoms"])
                ]
                bond_records = [
                    BondRecord(
                        bondId=f"b{b['atomId1']}-{b['atomId2']}",
                        atomId1=b["atomId1"],
                        atomId2=b["atomId2"],
                        order=b["order"],
                    )
                    for b in chem.get("bonds", [])
                ]
                struct = MolecularStructurePayload(
                    structureId=f"struct-{k}",
                    format="json-atoms-bonds",
                    atoms=atom_records,
                    bonds=bond_records,
                    canonicalSmiles=chem["smiles"],
                    formula=chem["formula"],
                    molecularWeight=chem["mw"],
                    coordinateUnits="angstrom",
                    provenance=StructureProvenance(
                        source="demo",
                        toolVersion="1.0.0",
                        createdAt="2026-11-09T00:00:00Z",
                        method="Inorganic Crystal/Coordination Geometry",
                    ),
                )
            else:
                try:
                    struct = generate_3d_structure_from_smiles(chem["smiles"])
                except Exception:
                    struct = None

            resp = ResolveResponse(
                found=True,
                query=clean_query,
                resolved=ResolvedMolecule(
                    canonicalSmiles=chem["smiles"],
                    molecularFormula=chem["formula"],
                    molecularWeight=chem["mw"],
                    iupacName=f"{chem['name']} ({chem.get('bn', '')})",
                    source="curated-library",
                ),
                structure=struct,
            )
            _LOOKUP_CACHE[cache_key] = resp
            return resp

    # 4. Check direct SMILES via RDKit
    val = validate_and_parse_smiles(clean_query)
    if val.valid and val.canonicalSmiles:
        try:
            struct = generate_3d_structure_from_smiles(val.canonicalSmiles)
            resp = ResolveResponse(
                found=True,
                query=clean_query,
                resolved=ResolvedMolecule(
                    canonicalSmiles=val.canonicalSmiles,
                    molecularFormula=val.formula,
                    molecularWeight=val.molecularWeight,
                    source="rdkit-smiles",
                ),
                structure=struct,
            )
            _LOOKUP_CACHE[cache_key] = resp
            return resp
        except Exception:
            pass

    # 5. Live PubChem PUG REST API query (by compound name or formula)
    if settings.PUBCHEM_ENABLED:
        try:
            urls = [
                f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{clean_query}/property/CanonicalSMILES,IsomericSMILES,MolecularFormula,MolecularWeight,IUPACName/JSON",
                f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/fastformula/{clean_query}/property/CanonicalSMILES,IsomericSMILES,MolecularFormula,MolecularWeight,IUPACName/JSON",
            ]
            async with httpx.AsyncClient(timeout=settings.PUBCHEM_TIMEOUT_SECONDS) as client:
                for url in urls:
                    try:
                        res = await client.get(url)
                        if res.status_code == 200:
                            data = res.json()
                            props = data.get("PropertyTable", {}).get("Properties", [])
                            if props:
                                p = props[0]
                                smiles = p.get("CanonicalSMILES") or p.get("IsomericSMILES")
                                formula = p.get("MolecularFormula")
                                mw = float(p.get("MolecularWeight", 0.0))
                                iupac = p.get("IUPACName")
                                cid = str(p.get("CID", ""))

                                struct = generate_3d_structure_from_smiles(smiles)
                                resp = ResolveResponse(
                                    found=True,
                                    query=clean_query,
                                    resolved=ResolvedMolecule(
                                        canonicalSmiles=smiles,
                                        molecularFormula=formula,
                                        molecularWeight=mw,
                                        iupacName=iupac,
                                        source="pubchem",
                                        sourceId=cid,
                                    ),
                                    structure=struct,
                                )
                                _LOOKUP_CACHE[cache_key] = resp
                                return resp
                    except Exception:
                        continue
        except Exception:
            pass

    return ResolveResponse(
        found=False,
        query=clean_query,
        message=f"Could not resolve '{clean_query}'. If this is a radical or fragment like CH3, you can view its 3D radical structure or explore its legal saturated combinations.",
    )

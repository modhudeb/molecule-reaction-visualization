"""Single source of truth for all 118 periodic-table elements, derived from ASE (ase.data).

Avoids duplicating hand-typed element tables, masses, covalent radii, or CPK/JMOL colors.
"""

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from ase.data import atomic_masses, atomic_names, chemical_symbols, covalent_radii, vdw_radii
from ase.data.colors import jmol_colors
from ase.formula import Formula

# Optional Bengali display-name overlay for common elements
_BN_NAMES: Dict[str, str] = {
    "H": "হাইড্রোজেন", "He": "হিলিয়াম", "Li": "লিথিয়াম", "Be": "বেরিলিয়াম",
    "B": "বোরন", "C": "কার্বন", "N": "নাইট্রোজেন", "O": "অক্সিজেন",
    "F": "ফ্লোরিন", "Ne": "নিয়ন", "Na": "সোডিয়াম", "Mg": "ম্যাগনেসিয়াম",
    "Al": "অ্যালুমিনিয়াম", "Si": "সিলিকন", "P": "ফসফরাস", "S": "সালফার",
    "Cl": "ক্লোরিন", "Ar": "আর্গন", "K": "পটাশিয়াম", "Ca": "ক্যালসিয়াম",
    "Sc": "স্ক্যান্ডিয়াম", "Ti": "টাইটানিয়াম", "V": "ভ্যানাডিয়াম", "Cr": "ক্রোমিয়াম",
    "Mn": "ম্যাঙ্গানিজ", "Fe": "লোহা", "Co": "কোবাল্ট", "Ni": "নিকেল",
    "Cu": "তামা", "Zn": "দস্তা", "Ga": "গ্যালিয়াম", "Ge": "জার্মেনিয়াম",
    "As": "আর্সেনিক", "Se": "সেলেনিয়াম", "Br": "ব্রোমিন", "Kr": "ক্রিপ্টন",
    "Rb": "রুবিডিয়াম", "Sr": "স্ট্রনসিয়াম", "Pd": "প্যালাডিয়াম", "Ag": "রূপা",
    "Sn": "টিন", "I": "আয়োডিন", "Xe": "জেনন", "Pt": "প্ল্যাটিনাম",
    "Au": "সোনা", "Hg": "পারদ", "Pb": "সীসা",
}

# Standard neutral-atom SMILES for single-atom representation (avoid assuming oxidation state!)
def _jmol_hex(z: int) -> str:
    if z < len(jmol_colors):
        r, g, b = jmol_colors[z]
        return "#{:02X}{:02X}{:02X}".format(int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))
    return "#A1A1AA"


ALL_ELEMENTS: List[Dict[str, Any]] = []
ELEMENT_BY_SYMBOL: Dict[str, Dict[str, Any]] = {}
VALID_ELEMENT_SYMBOLS: Set[str] = set()

for _z in range(1, len(chemical_symbols)):
    _sym = chemical_symbols[_z]
    _name = atomic_names[_z] or _sym
    if _name == "Darmastadtium":
        _name = "Darmstadtium"
    _mass = round(float(atomic_masses[_z]), 4)
    _cov = float(covalent_radii[_z]) if _z < len(covalent_radii) else 0.9
    _vdw = float(vdw_radii[_z]) if _z < len(vdw_radii) else 1.7
    _entry: Dict[str, Any] = {
        "symbol": _sym,
        "name": _name,
        "bn": _BN_NAMES.get(_sym, ""),
        "num": _z,
        "mass": _mass,
        "smiles": f"[{_sym}]",
        "covalentRadius": round(_cov if _cov > 0.1 else 0.9, 3),
        "vdwRadius": round(_vdw if _vdw == _vdw and _vdw > 0.1 else 1.7, 3),
        "color": _jmol_hex(_z),
    }
    ALL_ELEMENTS.append(_entry)
    ELEMENT_BY_SYMBOL[_sym] = _entry
    VALID_ELEMENT_SYMBOLS.add(_sym)


_DISALLOWED_FORMULA_CHARS = "+=#@/:\\[]"
# Unambiguous trailing charge forms:
# 1) spaced charge: "SO4 2-", "Cu 2+", "NH4 +"
# 2) monatomic ion: "Fe2+", "Cu2+", "Cl-", "O2-"
# 3) sign-first: "SO4-2", "Cu+2", "OH-"
# 4) compact polyatomic charge where charge digit is unambiguous after element symbol+digit?
#    Wait: "SO42-" -> base "SO4", charge -2; "PO43-" -> "PO4", -3; "CO32-" -> "CO3", -2;
#    "Cr2O72-" -> "Cr2O7", -2; "NH4+" -> "NH4", +1; "NO3-" -> "NO3", -1.
_SPACED_CHARGE_RE = re.compile(r"\s+(\d*)([+-])$")
_SIGN_FIRST_CHARGE_RE = re.compile(r"([+-])(\d*)$")
_MONATOMIC_CHARGE_RE = re.compile(r"^([A-Z][a-z]?)(\d*)([+-])$")
_COMPACT_POLY_CHARGE_RE = re.compile(r"^([A-Za-z0-9()·.]+?)(\d+)([+-])$")
_KNOWN_OXOANION_LAST_DIGIT_LEN: Dict[str, Tuple[str, int]] = {
    "SO42": ("SO4", 2),
    "SO32": ("SO3", 2),
    "CO32": ("CO3", 2),
    "PO43": ("PO4", 3),
    "CrO42": ("CrO4", 2),
    "Cr2O72": ("Cr2O7", 2),
    "S2O32": ("S2O3", 2),
    "C2O42": ("C2O4", 2),
    "SiO32": ("SiO3", 2),
    "HPO42": ("HPO4", 2),
    "O22": ("O2", 2),
}
_ISOTOPE_PREFIX_RE = re.compile(r"(?:^|[·.])\d{2,}(?!H2O(?![A-Za-z0-9]))[A-Z]")
_DT_ISOTOPE_RE = re.compile(r"[DT](?![a-z])")


def _extract_formula_and_charge(raw: str) -> Optional[Tuple[str, int]]:
    """Split trailing ionic charge from a formula without corrupting stoichiometry."""
    s = raw.strip()
    if not s:
        return None

    m = _SPACED_CHARGE_RE.search(s)
    if m:
        mag = int(m.group(1)) if m.group(1) else 1
        sign = 1 if m.group(2) == "+" else -1
        return s[: m.start()].strip(), sign * mag

    # Known compact polyatomic ions where count and charge digits run together (e.g. SO42-, PO43-, Cr2O72-)
    if s.endswith(("+", "-")):
        sign = 1 if s[-1] == "+" else -1
        body = s[:-1]
        if body in _KNOWN_OXOANION_LAST_DIGIT_LEN:
            base, mag = _KNOWN_OXOANION_LAST_DIGIT_LEN[body]
            return base, sign * mag

    m = _MONATOMIC_CHARGE_RE.match(s)
    if m:
        mag = int(m.group(2)) if m.group(2) else 1
        sign = 1 if m.group(3) == "+" else -1
        return m.group(1), sign * mag

    m = _SIGN_FIRST_CHARGE_RE.search(s)
    if m:
        mag = int(m.group(2)) if m.group(2) else 1
        sign = 1 if m.group(1) == "+" else -1
        return s[: m.start()].strip(), sign * mag

    # Remaining compact trailing unit charge (e.g. NH4+, NO3-, HCO3-, ClO-)
    if s.endswith(("+", "-")):
        sign = 1 if s[-1] == "+" else -1
        body = s[:-1]
        if body and not body[-1].isdigit():
            return body, sign
        m_poly = _COMPACT_POLY_CHARGE_RE.match(s)
        if m_poly:
            return f"{m_poly.group(1)}{m_poly.group(2)}", sign

    return s, 0


def parse_formula_with_charge(raw: str) -> Optional[Tuple[Dict[str, int], int]]:
    """Parse a chemical formula into ``(element_counts, formal_charge)`` using ASE's Formula parser.

    Preserves ionic charges (e.g. ``SO42-``, ``SO4 2-``, ``SO4-2``, ``Cu2+``, ``NH4+``), handles
    parentheses and hydrate dots (``·`` / ``.``), and rejects reaction strings, SMILES operators,
    isotope mass prefixes (``13C``, ``12C6H6``), deuterium/tritium symbols (``D``/``T``), dummy
    atom ``X``, unknown element symbols, and non-positive counts.
    """
    if not raw or not isinstance(raw, str):
        return None

    extracted = _extract_formula_and_charge(raw)
    if extracted is None:
        return None
    clean, charge = extracted

    if not clean or any(ch.isspace() for ch in clean):
        return None

    if any(ch in _DISALLOWED_FORMULA_CHARS for ch in clean):
        return None

    # Reject explicit isotope notations so mass numbers aren't parsed as multipliers (13C != C13)
    if _ISOTOPE_PREFIX_RE.search(clean) or _DT_ISOTOPE_RE.search(clean):
        return None

    segments = re.split(r"[·.]", clean)
    if any(not seg or seg.isdigit() for seg in segments):
        return None

    ase_expr = "+".join(segments)
    try:
        counts = Formula(ase_expr, strict=True).count()
    except (ValueError, KeyError):
        return None

    if not counts:
        return None

    validated: Dict[str, int] = {}
    for sym, cnt in counts.items():
        if sym not in VALID_ELEMENT_SYMBOLS or cnt <= 0:
            return None
        validated[sym] = int(cnt)

    return validated, charge


def parse_formula_counts(raw: str) -> Optional[Dict[str, int]]:
    """Parse and validate a chemical formula into element counts using ASE's Formula parser."""
    parsed = parse_formula_with_charge(raw)
    return parsed[0] if parsed is not None else None


def format_hill_formula(counts: Dict[str, int]) -> str:
    """Format element counts in standard Hill order (C first, H second, then alphabetical)."""
    if not counts:
        return ""
    parts: List[str] = []
    if "C" in counts:
        parts.append(f"C{counts['C'] if counts['C'] > 1 else ''}")
        if "H" in counts:
            parts.append(f"H{counts['H'] if counts['H'] > 1 else ''}")
        rest = sorted(k for k in counts if k not in ("C", "H"))
    else:
        rest = sorted(counts.keys())
    for sym in rest:
        cnt = counts[sym]
        parts.append(f"{sym}{cnt if cnt > 1 else ''}")
    return "".join(parts)


def reduce_formula_counts(counts: Dict[str, int]) -> Dict[str, int]:
    """Reduce element counts to their empirical (GCD-divided) stoichiometry via ASE."""
    if not counts:
        return {}
    reduced_formula, _ = Formula.from_dict(counts).reduce()
    return {sym: int(cnt) for sym, cnt in reduced_formula.count().items()}

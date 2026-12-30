"""Drug-likeness molecular standardization, tautomer canonicalization & pH protonation.

Uses:
- RDKit ``rdMolStandardize.TautomerEnumerator`` for bounded canonical tautomer generation.
- Optional ``Dimorphite-DL`` (https://github.com/durrantlab/dimorphite_dl) for pH-dependent
  protomer microspecies enumeration of organic drug-like small molecules.

Scientific guardrails:
- Never alters the user's raw input string.
- Never strips counterions or mutates multi-component salts / metal-containing complexes.
- Returns explicit provenance (source, method, pH range, formal charge) for every candidate.
"""

from typing import List, Optional, Set, Tuple
from rdkit import Chem
from rdkit.Chem import Descriptors, rdMolDescriptors
from rdkit.Chem.MolStandardize import rdMolStandardize

from app.schemas.molecular import PrepareSpeciesResponse, ProtomerCandidate

try:
    import dimorphite_dl
    from dimorphite_dl import protonate_smiles
    DIMORPHITE_AVAILABLE = True
    DIMORPHITE_VERSION = getattr(dimorphite_dl, "__version__", "unknown")
except ImportError:
    DIMORPHITE_AVAILABLE = False
    DIMORPHITE_VERSION = "none"

# Organic elements for which RDKit tautomer canonicalization & Dimorphite-DL are meaningful
_ORGANIC_ELEMENTS: Set[str] = {"H", "B", "C", "N", "O", "F", "P", "S", "Cl", "Br", "I"}


def _mol_candidate(
    mol: Chem.Mol,
    candidate_id: str,
    ph_min: float,
    ph_max: float,
    is_canonical_tautomer: bool,
    is_input: bool,
    method: str,
    source: str,
) -> ProtomerCandidate:
    smi = Chem.MolToSmiles(mol, canonical=True, isomericSmiles=True)
    return ProtomerCandidate(
        candidateId=candidate_id,
        smiles=smi,
        formula=rdMolDescriptors.CalcMolFormula(mol),
        molecularWeight=round(float(Descriptors.MolWt(mol)), 3),
        formalCharge=int(Chem.GetFormalCharge(mol)),
        phMin=round(ph_min, 2),
        phMax=round(ph_max, 2),
        isCanonicalTautomer=is_canonical_tautomer,
        isInput=is_input,
        method=method,
        source=source,
    )


def _canonicalize_tautomer(mol: Chem.Mol) -> Tuple[Chem.Mol, bool, Optional[str]]:
    """Return (canonical_tautomer_mol, changed, warning)."""
    input_smi = Chem.MolToSmiles(mol, canonical=True, isomericSmiles=True)
    try:
        enumerator = rdMolStandardize.TautomerEnumerator()
        enumerator.SetMaxTautomers(200)
        enumerator.SetMaxTransforms(500)
        canon = enumerator.Canonicalize(mol)
        if canon is None:
            return mol, False, "RDKit tautomer canonicalization returned no result; keeping input."
        Chem.SanitizeMol(canon)
        canon_smi = Chem.MolToSmiles(canon, canonical=True, isomericSmiles=True)
        return canon, (canon_smi != input_smi), None
    except Exception as exc:
        return mol, False, f"Tautomer canonicalization skipped ({type(exc).__name__})."


def standardize_and_protonate(
    smiles: str,
    ph: float = 7.4,
    ph_window: float = 0.5,
    canonicalize_tautomer: bool = True,
    include_protomers: bool = True,
    max_variants: int = 16,
) -> PrepareSpeciesResponse:
    """Standardize tautomer state and enumerate pH-relevant protomer microspecies."""
    clean_input = (smiles or "").strip()
    if not clean_input:
        raise ValueError("SMILES string cannot be empty.")

    target_ph = max(0.0, min(14.0, float(ph)))
    window = max(0.0, min(3.0, float(ph_window)))
    ph_min = round(max(0.0, target_ph - window), 2)
    ph_max = round(min(14.0, target_ph + window), 2)

    mol = Chem.MolFromSmiles(clean_input)
    if mol is None:
        raise ValueError("Could not parse SMILES string.")

    warnings: List[str] = []
    input_can_smi = Chem.MolToSmiles(mol, canonical=True, isomericSmiles=True)

    # Guardrail: do not alter salts, mixtures, or metal-containing/inorganic species
    is_multi = len(Chem.GetMolFrags(mol)) > 1 or "." in clean_input
    non_organic = sorted({a.GetSymbol() for a in mol.GetAtoms() if a.GetSymbol() not in _ORGANIC_ELEMENTS})
    if is_multi or non_organic:
        reason = (
            "Multi-component / salt structure — tautomer & pH protonation prep skipped to preserve counterions."
            if is_multi
            else f"Contains non-organic element(s) ({', '.join(non_organic)}) — organic pH protonation model not applicable."
        )
        warnings.append(reason)
        cand = _mol_candidate(
            mol=mol,
            candidate_id="input-0",
            ph_min=ph_min,
            ph_max=ph_max,
            is_canonical_tautomer=False,
            is_input=True,
            method="Unchanged input (outside organic protomer domain)",
            source="input",
        )
        return PrepareSpeciesResponse(
            inputSmiles=clean_input,
            canonicalTautomerSmiles=input_can_smi,
            tautomerChanged=False,
            targetPh=target_ph,
            phMin=ph_min,
            phMax=ph_max,
            dimorphiteAvailable=DIMORPHITE_AVAILABLE,
            dimorphiteVersion=DIMORPHITE_VERSION if DIMORPHITE_AVAILABLE else None,
            selectedSmiles=cand.smiles,
            protomers=[cand],
            warnings=warnings,
        )

    # 1. Tautomer canonicalization via RDKit rdMolStandardize
    taut_mol = mol
    taut_changed = False
    if canonicalize_tautomer:
        taut_mol, taut_changed, taut_warn = _canonicalize_tautomer(mol)
        if taut_warn:
            warnings.append(taut_warn)
    canon_taut_smi = Chem.MolToSmiles(taut_mol, canonical=True, isomericSmiles=True)

    candidates: List[ProtomerCandidate] = []
    seen: Set[str] = set()

    def _add(c: ProtomerCandidate) -> None:
        if c.smiles not in seen:
            seen.add(c.smiles)
            candidates.append(c)

    # 2. pH-dependent protomer enumeration via Dimorphite-DL
    dimorphite_smiles: List[str] = []
    if include_protomers:
        if DIMORPHITE_AVAILABLE:
            try:
                raw_variants = protonate_smiles(
                    canon_taut_smi,
                    ph_min=ph_min,
                    ph_max=ph_max,
                    precision=1.0,
                    max_variants=max(1, min(32, int(max_variants))),
                    validate_output=True,
                )
                for var_smi in raw_variants:
                    v_mol = Chem.MolFromSmiles(var_smi)
                    if v_mol is None:
                        continue
                    v_can = Chem.MolToSmiles(v_mol, canonical=True, isomericSmiles=True)
                    if v_can not in seen:
                        dimorphite_smiles.append(v_can)
                        _add(
                            _mol_candidate(
                                mol=v_mol,
                                candidate_id=f"protomer-{len(candidates) + 1}",
                                ph_min=ph_min,
                                ph_max=ph_max,
                                is_canonical_tautomer=(v_can == canon_taut_smi),
                                is_input=(v_can == input_can_smi),
                                method=f"Dimorphite-DL {DIMORPHITE_VERSION} (pH {ph_min:g}–{ph_max:g})",
                                source="dimorphite_dl",
                            )
                        )
            except Exception as exc:
                warnings.append(f"Dimorphite-DL protonation failed ({type(exc).__name__}); using RDKit tautomer only.")
        else:
            warnings.append("Dimorphite-DL is not installed; returning RDKit tautomer-standardized species only.")

    # Always include canonical tautomer (and note if input differed)
    if canon_taut_smi not in seen:
        _add(
            _mol_candidate(
                mol=taut_mol,
                candidate_id="tautomer-canon",
                ph_min=ph_min,
                ph_max=ph_max,
                is_canonical_tautomer=True,
                is_input=(canon_taut_smi == input_can_smi),
                method="RDKit rdMolStandardize CanonicalTautomer",
                source="rdkit_rdMolStandardize",
            )
        )

    if input_can_smi not in seen:
        _add(
            _mol_candidate(
                mol=mol,
                candidate_id="input-0",
                ph_min=ph_min,
                ph_max=ph_max,
                is_canonical_tautomer=False,
                is_input=True,
                method="Original input species",
                source="input",
            )
        )

    # Prefer the first predicted Dimorphite-DL protomer at target pH, otherwise canonical tautomer
    selected_smi = dimorphite_smiles[0] if dimorphite_smiles else canon_taut_smi

    return PrepareSpeciesResponse(
        inputSmiles=clean_input,
        canonicalTautomerSmiles=canon_taut_smi,
        tautomerChanged=taut_changed,
        targetPh=target_ph,
        phMin=ph_min,
        phMax=ph_max,
        dimorphiteAvailable=DIMORPHITE_AVAILABLE,
        dimorphiteVersion=DIMORPHITE_VERSION if DIMORPHITE_AVAILABLE else None,
        selectedSmiles=selected_smi,
        protomers=candidates,
        warnings=warnings,
    )

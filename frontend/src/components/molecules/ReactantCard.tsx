import React, { useState, useEffect, useRef, useCallback } from "react";
import {
  Trash2,
  Box,
  PenTool,
  AlertCircle,
  Copy,
  Check,
  Search,
  Sparkles,
  ChevronDown,
  ChevronUp,
  Bookmark,
  Loader2,
  ExternalLink,
  HelpCircle,
} from "lucide-react";
import {
  MolecularInput,
  LegalCombination,
  CandidateMatch,
  ResolveResponse,
  PrepareSpeciesResponse,
  ProtomerCandidate,
} from "../../types";
import { api, isAbortError } from "../../services/api";
import { Language, translations } from "../../lib/i18n";

type ResolutionStatus =
  | "idle"
  | "typing"
  | "resolving"
  | "resolved"
  | "ambiguous"
  | "invalid"
  | "failed";

interface ReactantCardProps {
  reactant: MolecularInput;
  index: number;
  isSelectedFor3D: boolean;
  onSelectFor3D: () => void;
  onUpdate: (updated: MolecularInput) => void;
  onRemove: () => void;
  onOpenSketcher: () => void;
  targetPh?: number;
  lang: Language;
}

export const ReactantCard: React.FC<ReactantCardProps> = ({
  reactant,
  index,
  isSelectedFor3D,
  onSelectFor3D,
  onUpdate,
  onRemove,
  onOpenSketcher,
  targetPh,
  lang,
}) => {
  // 1. rawInput: Original user-entered text (NEVER overwritten by canonical SMILES)
  const [rawInput, setRawInput] = useState<string>(reactant.inputValue || "");
  // 2. inputType: Detected input type
  const [detectedInputType, setDetectedInputType] = useState<string>("auto");
  // 8. resolutionStatus: idle, typing, resolving, resolved, ambiguous, invalid, failed
  const [resolutionStatus, setResolutionStatus] = useState<ResolutionStatus>("idle");

  const [isResolving, setIsResolving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [inputError, setInputError] = useState<string | null>(null);
  const [warningMessage, setWarningMessage] = useState<string | null>(null);

  // Suggestions Autocomplete state
  const [suggestions, setSuggestions] = useState<any[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [highlightedIndex, setHighlightedIndex] = useState<number>(-1);

  // Ambiguity / Candidate matches state
  const [ambiguousCandidates, setAmbiguousCandidates] = useState<CandidateMatch[]>([]);
  const [showAmbiguousModal, setShowAmbiguousModal] = useState(false);

  // Radicals state
  const [legalCombinations, setLegalCombinations] = useState<LegalCombination[]>([]);
  const [showLegalCombinations, setShowLegalCombinations] = useState(false);
  const [isRadicalFragment, setIsRadicalFragment] = useState(false);

  // pH / Tautomer species preparation state (Dimorphite-DL + RDKit rdMolStandardize)
  const [preparedSpecies, setPreparedSpecies] = useState<PrepareSpeciesResponse | null>(null);
  const [isPreparingSpecies, setIsPreparingSpecies] = useState(false);
  const [showProtomers, setShowProtomers] = useState(false);
  const effectivePh = typeof targetPh === "number" && Number.isFinite(targetPh) ? targetPh : 7.4;

  const handlePrepareSpecies = async () => {
    const smi = reactant.resolved?.canonicalSmiles;
    if (!smi || isPreparingSpecies) return;
    setIsPreparingSpecies(true);
    setInputError(null);
    try {
      const res = await api.prepareSpecies(smi, effectivePh);
      setPreparedSpecies(res);
      setShowProtomers(true);
      if (res.warnings?.length) {
        setWarningMessage(res.warnings[0]);
      }
    } catch (err: unknown) {
      setInputError(err instanceof Error ? err.message : "Failed to prepare pH species.");
    } finally {
      setIsPreparingSpecies(false);
    }
  };

  const handleSelectProtomer = async (cand: ProtomerCandidate) => {
    setIsPreparingSpecies(true);
    setInputError(null);
    try {
      const conf = await api.generateConformer(cand.smiles, false);
      // Keep rawInput completely untouched — only update resolved chemical microspecies & 3D structure
      onUpdate({
        ...reactant,
        resolved: {
          ...reactant.resolved,
          canonicalSmiles: cand.smiles,
          molecularFormula: cand.formula,
          molecularWeight: cand.molecularWeight,
          source: cand.source,
        },
        structure: conf.structure,
        preparedPh: effectivePh,
        protomerSource: cand.source,
        isValid: true,
      });
      setShowProtomers(false);
    } catch (err: unknown) {
      setInputError(err instanceof Error ? err.message : "Failed to generate 3D for selected protomer.");
    } finally {
      setIsPreparingSpecies(false);
    }
  };

  // Monotonically increasing request sequence ID & AbortController refs to prevent race conditions
  const requestIdRef = useRef<number>(0);
  const abortControllerRef = useRef<AbortController | null>(null);
  const searchRequestIdRef = useRef<number>(0);
  const searchAbortControllerRef = useRef<AbortController | null>(null);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const debounceTimerRef = useRef<any>(null);

  const cancelPendingSearch = useCallback(() => {
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }
    if (searchAbortControllerRef.current) {
      searchAbortControllerRef.current.abort();
      searchAbortControllerRef.current = null;
    }
    searchRequestIdRef.current += 1;
  }, []);

  const t = translations[lang];

  // Sync internal rawInput only when reactant.inputValue actually changes externally (e.g. Preset or Sketcher)
  const prevExternalInputRef = useRef<string | undefined>(reactant.inputValue);
  useEffect(() => {
    const prevExternal = prevExternalInputRef.current;
    prevExternalInputRef.current = reactant.inputValue;

    if (reactant.inputValue !== undefined && reactant.inputValue !== prevExternal) {
      setRawInput(reactant.inputValue);
      if (reactant.structure || reactant.resolved) {
        setResolutionStatus("resolved");
        setIsResolving(false);
        setInputError(null);
      } else if (!reactant.inputValue) {
        setResolutionStatus("idle");
        setIsResolving(false);
        setInputError(null);
      }
    }
  }, [reactant.inputValue, reactant.structure, reactant.resolved]);

  // Click outside listener for suggestions dropdown
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setShowSuggestions(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      cancelPendingSearch();
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
        abortControllerRef.current = null;
      }
      requestIdRef.current += 1;
    };
  }, [cancelPendingSearch]);

  // Centralized resolution function tied to exact request sequence ID
  const executeResolve = useCallback(
    async (queryToResolve: string, candidateId?: string, suggestionItem?: any) => {
      const trimmed = queryToResolve.trim();
      if (!trimmed) return;

      cancelPendingSearch();

      // Abort any ongoing request
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
      const controller = new AbortController();
      abortControllerRef.current = controller;

      // Increment sequence ID
      const currentReqId = ++requestIdRef.current;

      setIsResolving(true);
      setResolutionStatus("resolving");
      setInputError(null);
      setWarningMessage(null);
      setShowSuggestions(false);
      setHighlightedIndex(-1);

      try {
        const res: ResolveResponse = await api.resolveMolecule(
          trimmed,
          "auto",
          candidateId,
          controller.signal
        );

        // Discard response if a newer request was dispatched in the meantime
        if (currentReqId !== requestIdRef.current || controller.signal.aborted) {
          return;
        }

        if (res.input_classification?.input_type) {
          setDetectedInputType(res.input_classification.input_type);
        }

        // Case 1: Ambiguous query with multiple candidates
        if (res.status === "ambiguous" && res.candidates && res.candidates.length > 0) {
          setResolutionStatus("ambiguous");
          setAmbiguousCandidates(res.candidates);
          setShowAmbiguousModal(true);
          setInputError(res.message || "Multiple chemical matches found. Please choose.");
          return;
        }

        // Case 2: Successfully resolved molecule
        if (res.found && res.resolved) {
          setResolutionStatus("resolved");
          setShowAmbiguousModal(false);
          const formula = res.resolved.molecularFormula?.toUpperCase() || "";
          const isRad =
            res.resolved.source === "radical-library" ||
            formula === "CH3" ||
            formula === "OH" ||
            formula === "NH2";

          setIsRadicalFragment(isRad);
          if (isRad) {
            const combs = await api.getLegalCombinations(formula.toLowerCase(), controller.signal);
            if (currentReqId !== requestIdRef.current || controller.signal.aborted) return;
            setLegalCombinations(combs);
          } else {
            setLegalCombinations([]);
            setShowLegalCombinations(false);
          }

          if (res.warnings && res.warnings.length > 0) {
            setWarningMessage(res.warnings[0]);
          }

          // STRICT REQUIREMENT: The input field continues displaying exactly what the user typed (or selected label)
          // NEVER overwrite with canonical SMILES (e.g. CH4 stays CH4, not C; H2O stays H2O, not O)
          const effectiveInput = queryToResolve.trim();
          setRawInput(effectiveInput);

          onUpdate({
            ...reactant,
            inputValue: effectiveInput,
            displayName:
              res.resolved.iupacName ||
              suggestionItem?.chemicalName ||
              res.resolved.molecularFormula ||
              effectiveInput,
            resolved: res.resolved,
            structure: res.structure,
            isValid: true,
          });
        } else {
          // Check if valid local SMILES (e.g. CCO, C1CCCCC1)
          const valRes = await api.validateSmiles(trimmed, controller.signal);
          if (currentReqId !== requestIdRef.current || controller.signal.aborted) return;

          if (valRes.valid && valRes.canonicalSmiles && trimmed.length > 1) {
            const conf = await api.generateConformer(
              valRes.canonicalSmiles,
              false,
              controller.signal
            );
            if (currentReqId !== requestIdRef.current || controller.signal.aborted) return;

            setResolutionStatus("resolved");
            setIsRadicalFragment(false);
            setLegalCombinations([]);

            const effectiveInput = queryToResolve.trim();
            setRawInput(effectiveInput);

            onUpdate({
              ...reactant,
              inputValue: effectiveInput,
              displayName: res.resolved?.iupacName || effectiveInput,
              resolved: {
                canonicalSmiles: valRes.canonicalSmiles,
                molecularFormula: valRes.formula,
                molecularWeight: valRes.molecularWeight,
                source: "rdkit-smiles",
              },
              structure: conf.structure,
              isValid: true,
            });
          } else {
            // Scenario A: Invalid chemical input (e.g. FL5 while Methane is active)
            // Show error, mark status failed, and DO NOT replace the previously confirmed reactant or 3D viewer!
            setResolutionStatus("failed");
            setInputError(res.message || valRes.errorMessage || "Chemical not found or invalid formula.");
          }
        }
      } catch (err: unknown) {
        if (isAbortError(err, controller.signal) || currentReqId !== requestIdRef.current) return;
        const message =
          err instanceof Error ? err.message : "Chemical not found or invalid formula.";
        setResolutionStatus("failed");
        setInputError(message || "Chemical not found or invalid formula.");
      } finally {
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
        }
        if (currentReqId === requestIdRef.current && !controller.signal.aborted) {
          setIsResolving(false);
        }
      }
    },
    [cancelPendingSearch, onUpdate, reactant]
  );

  // Handle typing in input with debounced autocompletion
  const handleInputChange = (val: string) => {
    setRawInput(val);
    setResolutionStatus("typing");
    setInputError(null);
    setWarningMessage(null);
    setHighlightedIndex(-1);
    cancelPendingSearch();

    const trimmed = val.trim();
    if (trimmed.length >= 1) {
      const searchReqId = searchRequestIdRef.current;
      debounceTimerRef.current = setTimeout(async () => {
        debounceTimerRef.current = null;
        const controller = new AbortController();
        searchAbortControllerRef.current = controller;
        try {
          const matches = await api.searchMolecules(trimmed, controller.signal);
          if (searchReqId !== searchRequestIdRef.current || controller.signal.aborted) return;
          setSuggestions(matches);
          setShowSuggestions(matches.length > 0);
        } catch (err: unknown) {
          if (isAbortError(err, controller.signal) || searchReqId !== searchRequestIdRef.current) {
            return;
          }
          setSuggestions([]);
          setShowSuggestions(false);
        } finally {
          if (searchAbortControllerRef.current === controller) {
            searchAbortControllerRef.current = null;
          }
        }
      }, 200);
    } else {
      setSuggestions([]);
      setShowSuggestions(false);
    }
  };

  // Keyboard navigation & Enter handler: strictly prevents selecting stale candidates
  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    // Ignore if IME composition is active (e.g. Bengali / Asian languages)
    if (e.nativeEvent.isComposing) {
      return;
    }

    if (showSuggestions && suggestions.length > 0) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setHighlightedIndex((prev) => (prev < suggestions.length - 1 ? prev + 1 : 0));
        return;
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setHighlightedIndex((prev) => (prev > 0 ? prev - 1 : suggestions.length - 1));
        return;
      } else if (e.key === "Escape") {
        e.preventDefault();
        cancelPendingSearch();
        setShowSuggestions(false);
        setHighlightedIndex(-1);
        return;
      }
    }

    if (e.key === "Enter") {
      e.preventDefault();
      // If a candidate is highlighted in the dropdown, select that candidate
      if (showSuggestions && highlightedIndex >= 0 && highlightedIndex < suggestions.length) {
        const item = suggestions[highlightedIndex];
        const val = item.name || item.formula || item.symbol || item.id;
        setRawInput(val);
        executeResolve(val, item.candidate_id || (item.pubchemCID ? `pubchem-${item.pubchemCID}` : undefined), item);
      } else {
        // Otherwise, resolve the exact current rawInput text
        executeResolve(rawInput);
      }
    }
  };

  const handleSelectSuggestion = (sug: any) => {
    const val = sug.name || sug.formula || sug.symbol || sug.id;
    setRawInput(val);
    executeResolve(val, sug.candidate_id || (sug.pubchemCID ? `pubchem-${sug.pubchemCID}` : undefined), sug);
  };

  const handleSelectAmbiguousCandidate = (candidate: CandidateMatch) => {
    setShowAmbiguousModal(false);
    executeResolve(rawInput, candidate.candidate_id);
  };

  const handleSelectLegalCombination = (comb: LegalCombination) => {
    const val = comb.formula || comb.name || comb.smiles;
    setRawInput(val);
    executeResolve(val);
    setShowLegalCombinations(false);
  };

  const copySmiles = () => {
    const textToCopy = reactant.resolved?.canonicalSmiles || rawInput;
    navigator.clipboard.writeText(textToCopy);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  const provenance = reactant.structure?.provenance;

  return (
    <div
      className={`p-3.5 rounded-xl border transition-smooth bg-white dark:bg-black select-none ${
        isSelectedFor3D
          ? "border-zinc-900 dark:border-white ring-1 ring-zinc-900 dark:ring-white"
          : "border-zinc-200 dark:border-zinc-800 hover:border-zinc-300 dark:hover:border-zinc-700"
      }`}
    >
      {/* Top Header */}
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center space-x-2">
          <span className="w-5 h-5 rounded-md bg-zinc-100 dark:bg-zinc-900 text-zinc-900 dark:text-white text-xs font-mono font-bold flex items-center justify-center border border-zinc-200 dark:border-zinc-800">
            {index + 1}
          </span>
          <span className="text-xs font-medium text-zinc-800 dark:text-white font-sans truncate max-w-[140px]">
            {reactant.displayName || `Substrate #${index + 1}`}
          </span>
          {reactant.resolved?.molecularFormula && (
            <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded bg-zinc-100 dark:bg-zinc-900 text-zinc-700 dark:text-zinc-300 border border-zinc-200 dark:border-zinc-800">
              {reactant.resolved.molecularFormula}
            </span>
          )}
        </div>

        <div className="flex items-center space-x-1">
          {/* View in 3D */}
          <button
            onClick={onSelectFor3D}
            title={t.inspect3d}
            className={`px-2 py-1 text-[11px] font-medium rounded-lg flex items-center space-x-1 transition-smooth ${
              isSelectedFor3D
                ? "bg-zinc-900 text-white dark:bg-white dark:text-black font-semibold"
                : "text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-900"
            }`}
          >
            <Box className="w-3.5 h-3.5" />
            <span>{isSelectedFor3D ? t.viewing3d : t.inspect3d}</span>
          </button>

          {/* Sketch */}
          <button
            onClick={onOpenSketcher}
            title={t.draw}
            className="p-1.5 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-900 transition-smooth"
          >
            <PenTool className="w-3.5 h-3.5" />
          </button>

          {/* Remove */}
          <button
            onClick={onRemove}
            title={t.remove}
            className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-900 transition-smooth"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Input Field with Autocompletion */}
      <div className="relative" ref={dropdownRef}>
        <div className="flex items-center space-x-1.5">
          <label htmlFor={`reactant-input-${reactant.inputId}`} className="sr-only">
            Reactant {reactant.displayName || reactant.inputId}
          </label>
          <input
            id={`reactant-input-${reactant.inputId}`}
            name={`reactant-${reactant.inputId}`}
            type="text"
            data-testid="reactant-input"
            aria-label="Chemical name, formula, or SMILES"
            value={rawInput}
            placeholder="e.g. Aspirin, CuSO4, He, Fe2O3, CCO, Zn3..."
            onChange={(e) => handleInputChange(e.target.value)}
            onFocus={() => {
              if (suggestions.length > 0) setShowSuggestions(true);
            }}
            onKeyDown={handleKeyDown}
            className="flex-1 px-3 py-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-black text-xs font-mono text-zinc-900 dark:text-white placeholder-zinc-400 dark:placeholder-zinc-600 focus:outline-none focus:border-zinc-500 dark:focus:border-white transition-smooth"
          />

          <button
            onClick={() => executeResolve(rawInput)}
            disabled={isResolving || !rawInput.trim()}
            title="Search / Resolve"
            className="p-2 rounded-lg bg-zinc-100 dark:bg-zinc-900 hover:bg-zinc-200 dark:hover:bg-zinc-800 text-zinc-700 dark:text-white disabled:opacity-40 transition-smooth border border-zinc-200 dark:border-zinc-800 flex items-center justify-center"
          >
            {isResolving ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Search className="w-3.5 h-3.5" />
            )}
          </button>
        </div>

        {/* Autocomplete Dropdown with Accessible Arrow/Enter Navigation */}
        {showSuggestions && suggestions.length > 0 && (
          <div
            role="listbox"
            className="absolute top-full left-0 right-0 mt-1 z-30 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black shadow-lg overflow-hidden max-h-56 overflow-y-auto"
          >
            {suggestions.map((sug, idx) => {
              const isHighlighted = idx === highlightedIndex;
              return (
                <button
                  key={sug.candidate_id || sug.id || idx}
                  role="option"
                  aria-selected={isHighlighted}
                  type="button"
                  onClick={() => handleSelectSuggestion(sug)}
                  onMouseEnter={() => setHighlightedIndex(idx)}
                  className={`w-full text-left px-3 py-2 text-xs border-b border-zinc-100 dark:border-zinc-800/80 flex items-center justify-between transition-smooth ${
                    isHighlighted
                      ? "bg-zinc-100 dark:bg-zinc-800 font-semibold"
                      : "hover:bg-zinc-50 dark:hover:bg-zinc-900/90"
                  }`}
                >
                  <div className="flex items-center space-x-2">
                    {sug.isSaved ? (
                      <Bookmark className="w-3.5 h-3.5 text-zinc-400" />
                    ) : sug.hasLegalCombinations ? (
                      <Sparkles className="w-3.5 h-3.5 text-zinc-400" />
                    ) : null}
                    <div>
                      <div className="font-mono font-semibold text-zinc-900 dark:text-white">
                        {sug.formula || sug.symbol}
                        <span
                          className={`font-sans font-normal text-zinc-500 dark:text-zinc-400${
                            sug.formula || sug.symbol ? " ml-1.5" : ""
                          }`}
                        >
                          {sug.name}
                        </span>
                      </div>
                      {sug.bn && (
                        <div className="text-[10px] text-zinc-400 font-bangla">{sug.bn}</div>
                      )}
                    </div>
                  </div>
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded border border-zinc-200 dark:border-zinc-800 text-zinc-500">
                    {sug.category}
                  </span>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Ambiguous Name Selection Candidates Panel */}
      {showAmbiguousModal && ambiguousCandidates.length > 0 && (
        <div className="mt-2.5 p-2.5 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-900/80 text-xs space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-zinc-900 dark:text-white flex items-center space-x-1">
              <HelpCircle className="w-3.5 h-3.5 text-amber-500" />
              <span>Ambiguous Name: Choose Candidate</span>
            </span>
            <button
              onClick={() => setShowAmbiguousModal(false)}
              className="text-[10px] text-zinc-400 hover:text-zinc-900 dark:hover:text-white"
            >
              Dismiss
            </button>
          </div>
          <p className="text-[11px] text-zinc-500 dark:text-zinc-400">
            Multiple chemicals match &ldquo;{rawInput}&rdquo;. Please pick the exact structure:
          </p>
          <div className="space-y-1.5 max-h-40 overflow-y-auto pt-1">
            {ambiguousCandidates.map((cand) => (
              <button
                key={cand.candidate_id}
                type="button"
                onClick={() => handleSelectAmbiguousCandidate(cand)}
                className="w-full text-left p-2 rounded-lg border border-zinc-200 dark:border-zinc-800 hover:border-zinc-900 dark:hover:border-white bg-white dark:bg-black transition-smooth flex items-center justify-between"
              >
                <div>
                  <div className="font-semibold text-zinc-900 dark:text-white">{cand.title}</div>
                  <div className="text-[10px] font-mono text-zinc-500 dark:text-zinc-400">
                    {cand.formula} • {cand.molecular_weight?.toFixed(2)} g/mol
                  </div>
                </div>
                {cand.cid && (
                  <span className="text-[10px] font-mono text-zinc-400">CID {cand.cid}</span>
                )}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Radical / Open-Valence Notice & Legal Combinations */}
      {isRadicalFragment && (
        <div className="mt-2.5 p-2.5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60 text-xs space-y-1.5">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-1.5">
              <Sparkles className="w-3.5 h-3.5 text-zinc-700 dark:text-white" />
              <span className="font-semibold text-zinc-900 dark:text-white">
                {reactant.resolved?.molecularFormula} {t.radicalNotice}
              </span>
            </div>
            {legalCombinations.length > 0 && (
              <button
                type="button"
                onClick={() => setShowLegalCombinations(!showLegalCombinations)}
                className="text-[11px] font-semibold text-zinc-800 dark:text-white hover:underline flex items-center space-x-1"
              >
                <span>{showLegalCombinations ? "Hide Combinations" : "Legal Combinations"}</span>
                {showLegalCombinations ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
              </button>
            )}
          </div>
          <p className="text-[11px] text-zinc-500 dark:text-zinc-400 leading-relaxed">
            {reactant.structure?.is2dOnly ? "2D structure shown." : "Structure rendered."} An open valence has 1 unpaired electron. Explore stable saturated molecules below:
          </p>

          {showLegalCombinations && legalCombinations.length > 0 && (
            <div className="mt-2 grid grid-cols-2 gap-1.5 pt-1 border-t border-zinc-200 dark:border-zinc-800">
              {legalCombinations.map((comb, cIdx) => (
                <button
                  key={cIdx}
                  type="button"
                  onClick={() => handleSelectLegalCombination(comb)}
                  className="p-2 rounded-lg border border-zinc-200 dark:border-zinc-800 hover:border-zinc-400 dark:hover:border-white bg-white dark:bg-black text-left transition-smooth flex flex-col justify-between"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-bold text-zinc-900 dark:text-white text-xs">
                      {comb.formula}
                    </span>
                    {comb.bn && (
                      <span className="text-[10px] font-bangla text-zinc-400">{comb.bn}</span>
                    )}
                  </div>
                  <span className="text-[11px] text-zinc-600 dark:text-zinc-300 font-medium mt-0.5">
                    {comb.name}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Warnings & Notices (e.g. Composition only / illustrative notice) */}
      {warningMessage && (
        <div className="mt-2 p-2 rounded-lg border border-amber-200 dark:border-amber-900/60 bg-amber-50 dark:bg-amber-950/30 text-[11px] text-amber-800 dark:text-amber-300 flex items-start space-x-1.5">
          <AlertCircle className="w-3.5 h-3.5 flex-shrink-0 mt-0.5" />
          <span>{warningMessage}</span>
        </div>
      )}

      {/* Input Error */}
      {inputError && (
        <div className="flex items-center space-x-1 text-[11px] text-zinc-600 dark:text-zinc-400 mt-1.5">
          <AlertCircle className="w-3 h-3 flex-shrink-0" />
          <span>{inputError}</span>
        </div>
      )}

      {/* Structure Provenance & Validation Details Footer */}
      {reactant.resolved && (
        <div className="mt-2 pt-1.5 border-t border-zinc-100 dark:border-zinc-800/60 text-[11px] text-zinc-500 dark:text-zinc-400 space-y-1 font-mono">
          <div className="flex items-center justify-between gap-2">
            <span>{reactant.resolved.molecularWeight?.toFixed(2)} g/mol</span>
            <div className="flex items-center space-x-2.5">
              {reactant.resolved.canonicalSmiles && (
                <button
                  type="button"
                  data-testid="prepare-ph-species-btn"
                  onClick={handlePrepareSpecies}
                  disabled={isPreparingSpecies}
                  title={`Canonicalize tautomer & enumerate protomers at pH ${effectivePh}`}
                  className="flex items-center space-x-1 px-1.5 py-0.5 rounded border border-zinc-200 dark:border-zinc-800 hover:border-zinc-400 dark:hover:border-zinc-600 text-[10px] text-zinc-700 dark:text-zinc-300 disabled:opacity-50 transition-smooth"
                >
                  {isPreparingSpecies ? (
                    <Loader2 className="w-2.5 h-2.5 animate-spin" />
                  ) : (
                    <Sparkles className="w-2.5 h-2.5" />
                  )}
                  <span>pH {effectivePh}</span>
                </button>
              )}
              <button
                onClick={copySmiles}
                className="flex items-center space-x-1 hover:text-zinc-900 dark:hover:text-white transition-smooth"
              >
                {copied ? <Check className="w-3 h-3 text-zinc-900 dark:text-white" /> : <Copy className="w-3 h-3" />}
                <span>{copied ? t.copied : t.copySmiles}</span>
              </button>
            </div>
          </div>

          {/* Selectable Protomer / Tautomer Microspecies Picker */}
          {showProtomers && preparedSpecies && (
            <div
              data-testid="protomer-picker"
              className="mt-1.5 p-2 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60 space-y-1.5"
            >
              <div className="flex items-center justify-between text-[10px] text-zinc-500 dark:text-zinc-400">
                <span>
                  Microspecies (pH {preparedSpecies.phMin}–{preparedSpecies.phMax}
                  {preparedSpecies.dimorphiteAvailable ? ` · Dimorphite-DL` : ` · RDKit tautomer`})
                </span>
                <button
                  type="button"
                  onClick={() => setShowProtomers(false)}
                  className="hover:text-zinc-900 dark:hover:text-white"
                >
                  Close
                </button>
              </div>
              <div className="space-y-1">
                {preparedSpecies.protomers.map((cand) => {
                  const chargeLabel =
                    cand.formalCharge > 0
                      ? `+${cand.formalCharge}`
                      : String(cand.formalCharge);
                  const isActive = reactant.resolved?.canonicalSmiles === cand.smiles;
                  return (
                    <button
                      key={cand.candidateId}
                      type="button"
                      disabled={isPreparingSpecies}
                      onClick={() => handleSelectProtomer(cand)}
                      className={`w-full text-left px-2 py-1.5 rounded border text-[10px] transition-smooth flex items-center justify-between gap-2 ${
                        isActive
                          ? "border-zinc-900 dark:border-white bg-white dark:bg-black"
                          : "border-zinc-200 dark:border-zinc-800 hover:border-zinc-400 dark:hover:border-zinc-600 bg-white/70 dark:bg-black/60"
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="truncate text-zinc-900 dark:text-white font-mono">
                          {cand.smiles}
                        </div>
                        <div className="text-[9px] text-zinc-500 dark:text-zinc-400">
                          {cand.formula} · q={chargeLabel} · {cand.source}
                          {cand.isCanonicalTautomer ? " · canonical" : ""}
                          {cand.isInput ? " · input" : ""}
                        </div>
                      </div>
                      <span className="flex-shrink-0 px-1.5 py-0.5 rounded bg-zinc-100 dark:bg-zinc-800 text-zinc-700 dark:text-zinc-300 font-mono">
                        {chargeLabel}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Scientific Provenance Tag */}
          {provenance && (
            <div className="flex items-center justify-between pt-0.5 text-[10px]">
              <span className="flex items-center space-x-1">
                <span className="font-bold uppercase tracking-wider text-zinc-700 dark:text-zinc-300">
                  {provenance.source}
                </span>
                {provenance.force_field && (
                  <span className="text-zinc-400">({provenance.force_field})</span>
                )}
                {provenance.calculator && (
                  <span className="text-zinc-400">[{provenance.calculator}]</span>
                )}
              </span>

              {provenance.source_record_url && (
                <a
                  href={provenance.source_record_url}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center space-x-0.5 text-zinc-500 hover:text-zinc-900 dark:hover:text-white underline"
                >
                  <span>
                    {provenance.source === "cod"
                      ? "COD Crystal"
                      : provenance.source === "materials_project"
                        ? "Materials Project"
                        : provenance.source === "pubchem"
                          ? "PubChem 3D"
                          : "Source Record"}
                  </span>
                  <ExternalLink className="w-2.5 h-2.5" />
                </a>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

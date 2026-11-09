import React, { useState, useEffect, useRef } from "react";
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
} from "lucide-react";
import { MolecularInput, LegalCombination } from "../../types";
import { api } from "../../services/api";
import { Language, translations } from "../../lib/i18n";

interface ReactantCardProps {
  reactant: MolecularInput;
  index: number;
  isSelectedFor3D: boolean;
  onSelectFor3D: () => void;
  onUpdate: (updated: MolecularInput) => void;
  onRemove: () => void;
  onOpenSketcher: () => void;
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
  lang,
}) => {
  const [isResolving, setIsResolving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [inputError, setInputError] = useState<string | null>(null);

  // Suggestions Autocomplete
  const [suggestions, setSuggestions] = useState<any[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Legal combinations state for radicals (e.g. CH3, OH, NH2)
  const [legalCombinations, setLegalCombinations] = useState<LegalCombination[]>([]);
  const [showLegalCombinations, setShowLegalCombinations] = useState(false);
  const [isRadicalFragment, setIsRadicalFragment] = useState(false);

  const t = translations[lang];

  // Close suggestions on outside click
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setShowSuggestions(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  // Fetch suggestions when typing
  const handleInputChange = async (val: string) => {
    onUpdate({
      ...reactant,
      inputValue: val,
      isValid: false,
    });
    setInputError(null);

    if (val.trim().length >= 1) {
      try {
        const matches = await api.searchMolecules(val.trim());
        setSuggestions(matches);
        setShowSuggestions(matches.length > 0);
      } catch {
        setSuggestions([]);
      }
    } else {
      setSuggestions([]);
      setShowSuggestions(false);
    }
  };

  const handleResolve = async (val: string) => {
    if (!val.trim()) return;
    setIsResolving(true);
    setInputError(null);
    setShowSuggestions(false);

    try {
      const res = await api.resolveMolecule(val.trim());
      if (res.found && res.resolved) {
        const formula = res.resolved.molecularFormula?.toUpperCase() || "";
        const isRad =
          res.resolved.source === "radical-library" ||
          formula === "CH3" ||
          formula === "OH" ||
          formula === "NH2";

        setIsRadicalFragment(isRad);

        if (isRad) {
          const combs = await api.getLegalCombinations(formula.toLowerCase());
          setLegalCombinations(combs);
        } else {
          setLegalCombinations([]);
          setShowLegalCombinations(false);
        }

        onUpdate({
          ...reactant,
          inputValue: res.resolved.canonicalSmiles || val,
          displayName: res.resolved.iupacName || reactant.displayName || val,
          resolved: res.resolved,
          structure: res.structure || reactant.structure,
          isValid: true,
        });
      } else {
        const valRes = await api.validateSmiles(val.trim());
        if (valRes.valid && valRes.canonicalSmiles) {
          const conf = await api.generateConformer(valRes.canonicalSmiles);
          setIsRadicalFragment(false);
          setLegalCombinations([]);
          onUpdate({
            ...reactant,
            inputValue: valRes.canonicalSmiles,
            resolved: {
              canonicalSmiles: valRes.canonicalSmiles,
              molecularFormula: valRes.formula,
              molecularWeight: valRes.molecularWeight,
            },
            structure: conf.structure,
            isValid: true,
          });
        } else {
          setInputError(valRes.errorMessage || res.message || "Unrecognized formula.");
        }
      }
    } catch (err: any) {
      setInputError(err.message || "Resolution error.");
    } finally {
      setIsResolving(false);
    }
  };

  const handleSelectSuggestion = (sug: any) => {
    const val = sug.smiles || sug.formula || sug.id;
    handleResolve(val);
  };

  const handleSelectLegalCombination = (comb: LegalCombination) => {
    handleResolve(comb.formula || comb.smiles);
    setShowLegalCombinations(false);
  };

  const copySmiles = () => {
    const textToCopy = reactant.resolved?.canonicalSmiles || reactant.inputValue;
    navigator.clipboard.writeText(textToCopy);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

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
          <span className="text-xs font-medium text-zinc-800 dark:text-white font-sans">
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
          <input
            type="text"
            value={reactant.inputValue}
            placeholder="e.g. CH3, CuSO4, He, H2O, C1=CCC=C1, or equation..."
            onChange={(e) => handleInputChange(e.target.value)}
            onFocus={() => {
              if (suggestions.length > 0) setShowSuggestions(true);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") handleResolve(reactant.inputValue);
            }}
            className="flex-1 px-3 py-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-black text-xs font-mono text-zinc-900 dark:text-white placeholder-zinc-400 dark:placeholder-zinc-600 focus:outline-none focus:border-zinc-500 dark:focus:border-white transition-smooth"
          />

          <button
            onClick={() => handleResolve(reactant.inputValue)}
            disabled={isResolving || !reactant.inputValue.trim()}
            title="Search / Resolve"
            className="p-2 rounded-lg bg-zinc-100 dark:bg-zinc-900 hover:bg-zinc-200 dark:hover:bg-zinc-800 text-zinc-700 dark:text-white disabled:opacity-40 transition-smooth border border-zinc-200 dark:border-zinc-800"
          >
            <Search className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Autocomplete Dropdown */}
        {showSuggestions && suggestions.length > 0 && (
          <div className="absolute top-full left-0 right-0 mt-1 z-30 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black shadow-lg overflow-hidden max-h-56 overflow-y-auto">
            {suggestions.map((sug, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => handleSelectSuggestion(sug)}
                className="w-full text-left px-3 py-2 text-xs border-b border-zinc-100 dark:border-zinc-800/80 hover:bg-zinc-50 dark:hover:bg-zinc-900/90 flex items-center justify-between transition-smooth"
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
                      <span className="font-sans font-normal text-zinc-500 dark:text-zinc-400 ml-1.5">
                        {sug.name}
                      </span>
                    </div>
                    {sug.bn && (
                      <div className="text-[10px] text-zinc-400 font-bangla">
                        {sug.bn}
                      </div>
                    )}
                  </div>
                </div>
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded border border-zinc-200 dark:border-zinc-800 text-zinc-500">
                  {sug.category}
                </span>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Radical / Open-Valence Notice & Legal Combinations Button */}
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
            3D structure rendered. An open valence has 1 unpaired electron. You can explore stable, legal saturated compounds below:
          </p>

          {/* Legal Combinations Grid */}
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
                      <span className="text-[10px] font-bangla text-zinc-400">
                        {comb.bn}
                      </span>
                    )}
                  </div>
                  <span className="text-[11px] text-zinc-600 dark:text-zinc-300 font-medium mt-0.5">
                    {comb.name}
                  </span>
                  {comb.description && (
                    <span className="text-[10px] text-zinc-400 line-clamp-1 mt-0.5">
                      {comb.description}
                    </span>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Error & Info */}
      {inputError && (
        <div className="flex items-center space-x-1 text-[11px] text-zinc-600 dark:text-zinc-400 mt-1.5">
          <AlertCircle className="w-3 h-3 flex-shrink-0" />
          <span>{inputError}</span>
        </div>
      )}

      {/* Footer Info */}
      {reactant.resolved && (
        <div className="flex items-center justify-between text-[11px] text-zinc-500 dark:text-zinc-400 mt-2 pt-1 border-t border-zinc-100 dark:border-zinc-800/60 font-mono">
          <span>{reactant.resolved.molecularWeight?.toFixed(2)} g/mol</span>
          <button
            onClick={copySmiles}
            className="flex items-center space-x-1 hover:text-zinc-900 dark:hover:text-white transition-smooth"
          >
            {copied ? <Check className="w-3 h-3 text-zinc-900 dark:text-white" /> : <Copy className="w-3 h-3" />}
            <span>{copied ? t.copied : t.copySmiles}</span>
          </button>
        </div>
      )}
    </div>
  );
};

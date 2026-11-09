import React, { useState, useEffect, useRef } from "react";
import { Search, Plus, Sparkles, Loader2, X } from "lucide-react";
import { api } from "../../services/api";
import { Language, translations } from "../../lib/i18n";

interface MoleculeSearchBarProps {
  onSelectMolecule: (item: { formula: string; name: string; smiles?: string }) => void;
  onAddEmpty: () => void;
  lang: Language;
}

export const MoleculeSearchBar: React.FC<MoleculeSearchBarProps> = ({
  onSelectMolecule,
  onAddEmpty,
  lang,
}) => {
  const [query, setQuery] = useState("");
  const [suggestions, setSuggestions] = useState<any[]>([]);
  const [isOpen, setIsOpen] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const t = translations[lang];

  useEffect(() => {
    if (!query.trim()) {
      setSuggestions([]);
      setIsOpen(false);
      return;
    }

    const timer = setTimeout(async () => {
      setIsLoading(true);
      try {
        const results = await api.searchMolecules(query.trim());
        setSuggestions(results);
        setIsOpen(results.length > 0);
      } catch {
        setSuggestions([]);
      } finally {
        setIsLoading(false);
      }
    }, 180);

    return () => clearTimeout(timer);
  }, [query]);

  // Click outside to dismiss suggestions
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const handleSelect = (item: any) => {
    onSelectMolecule({
      formula: item.formula || item.symbol,
      name: lang === "bn" ? item.bn || item.name : item.name,
      smiles: item.smiles,
    });
    setQuery("");
    setIsOpen(false);
  };

  const handleManualSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    onSelectMolecule({
      formula: query.trim(),
      name: query.trim(),
    });
    setQuery("");
    setIsOpen(false);
  };

  return (
    <div ref={containerRef} className="relative w-full">
      <form onSubmit={handleManualSubmit} className="flex items-center space-x-2">
        <div className="relative flex-1">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t.searchPlaceholder}
            className="w-full pl-9 pr-8 py-2.5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 text-sm text-zinc-900 dark:text-zinc-100 placeholder-zinc-400 dark:placeholder-zinc-500 focus:outline-none focus:border-zinc-500 dark:focus:border-zinc-400 transition-smooth"
          />
          <Search className="absolute left-3 top-3 w-4 h-4 text-zinc-400" />
          {query && (
            <button
              type="button"
              onClick={() => {
                setQuery("");
                setIsOpen(false);
              }}
              className="absolute right-3 top-3 text-zinc-400 hover:text-zinc-600 dark:hover:text-zinc-200"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>

        <button
          type="submit"
          disabled={!query.trim()}
          className="px-4 py-2.5 rounded-xl bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900 hover:bg-zinc-800 dark:hover:bg-zinc-200 disabled:opacity-40 text-xs font-semibold transition-smooth shrink-0"
        >
          {t.searchButton}
        </button>

        <button
          type="button"
          onClick={onAddEmpty}
          title={t.addReactant}
          className="px-3.5 py-2.5 rounded-xl border border-zinc-200 dark:border-zinc-800 hover:bg-zinc-100 dark:hover:bg-zinc-800 text-zinc-800 dark:text-zinc-200 text-xs font-semibold flex items-center space-x-1.5 transition-smooth shrink-0"
        >
          <Plus className="w-4 h-4" />
          <span className="hidden sm:inline">{t.addReactant}</span>
        </button>
      </form>

      {/* Dropdown Suggestions */}
      {isOpen && suggestions.length > 0 && (
        <div className="absolute top-full left-0 right-0 mt-1.5 z-50 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 shadow-xl overflow-hidden animate-fadeIn max-h-72 overflow-y-auto">
          {suggestions.map((item, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => handleSelect(item)}
              className="w-full px-4 py-2.5 text-left flex items-center justify-between hover:bg-zinc-50 dark:hover:bg-zinc-800/60 border-b border-zinc-100 dark:border-zinc-800/40 last:border-0 transition-smooth"
            >
              <div className="flex items-center space-x-3">
                <span className="w-7 h-7 rounded-lg bg-zinc-100 dark:bg-zinc-800 text-zinc-900 dark:text-zinc-100 text-xs font-mono font-bold flex items-center justify-center border border-zinc-200 dark:border-zinc-700">
                  {item.symbol || item.formula}
                </span>
                <div>
                  <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">
                    {lang === "bn" ? item.bn || item.name : item.name}
                  </div>
                  <div className="text-[11px] text-zinc-500 font-mono">
                    {item.formula}
                  </div>
                </div>
              </div>

              <div className="text-right">
                <span className="text-[10px] uppercase font-semibold text-zinc-400 block">
                  {item.category}
                </span>
                <span className="text-[10px] text-zinc-500 font-mono">
                  {item.mw?.toFixed(2)} g/mol
                </span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

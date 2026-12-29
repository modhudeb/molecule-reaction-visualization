import React, { useState } from "react";
import { ChevronDown, ChevronUp, Sliders, Thermometer, Droplets } from "lucide-react";
import { ReactionConditions } from "../../types";
import { Language, translations } from "../../lib/i18n";

interface ConditionsPanelProps {
  conditions: ReactionConditions;
  onChange: (updated: ReactionConditions) => void;
  lang: Language;
}

export const ConditionsPanel: React.FC<ConditionsPanelProps> = ({ conditions, onChange, lang }) => {
  const [showAdvanced, setShowAdvanced] = useState(false);
  const t = translations[lang];

  return (
    <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black p-4 space-y-3.5 transition-smooth">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-serif tracking-tight text-zinc-900 dark:text-white font-medium">
          {t.conditions}
        </h3>
        <span className="text-[11px] text-zinc-400 font-mono">Dynamic Parameters</span>
      </div>

      {/* Main Parameters */}
      <div className="grid grid-cols-2 gap-2.5">
        {/* Temperature */}
        <div className="space-y-1">
          <label htmlFor="cond-temperature" className="text-xs text-zinc-600 dark:text-zinc-400 font-medium flex items-center space-x-1">
            <Thermometer className="w-3.5 h-3.5 text-zinc-400" />
            <span>{t.temperature}</span>
          </label>
          <div className="flex items-center rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60 px-2.5 py-1.5 focus-within:border-zinc-500 dark:focus-within:border-white transition-smooth">
            <input
              id="cond-temperature"
              name="temperature"
              type="number"
              value={conditions.temperature?.value ?? 25}
              onChange={(e) => {
                const parsed = parseFloat(e.target.value);
                onChange({
                  ...conditions,
                  temperature: {
                    value: Number.isNaN(parsed) ? 0 : parsed,
                    unit: conditions.temperature?.unit ?? "C",
                  },
                });
              }}
              className="w-full bg-transparent text-xs text-zinc-900 dark:text-white focus:outline-none font-mono"
            />
            <span className="text-xs text-zinc-500 font-mono">
              {conditions.temperature?.unit === "K" ? "K" : "°C"}
            </span>
          </div>
        </div>

        {/* Solvent */}
        <div className="space-y-1">
          <label htmlFor="cond-solvent" className="text-xs text-zinc-600 dark:text-zinc-400 font-medium flex items-center space-x-1">
            <Droplets className="w-3.5 h-3.5 text-zinc-400" />
            <span>{t.solvent}</span>
          </label>
          <input
            id="cond-solvent"
            name="solvent"
            type="text"
            placeholder="e.g. Benzene, Toluene, H2O"
            value={conditions.solventIds[0] || ""}
            onChange={(e) =>
              onChange({
                ...conditions,
                solventIds: e.target.value ? [e.target.value] : [],
              })
            }
            className="w-full px-2.5 py-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60 text-xs text-zinc-900 dark:text-white placeholder-zinc-400 dark:placeholder-zinc-600 focus:outline-none focus:border-zinc-500 dark:focus:border-white transition-smooth"
          />
        </div>
      </div>

      {/* Catalyst */}
      <div className="space-y-1">
        <label htmlFor="cond-catalyst" className="text-xs text-zinc-600 dark:text-zinc-400 font-medium">
          {t.catalyst}
        </label>
        <input
          id="cond-catalyst"
          name="catalyst"
          type="text"
          placeholder="e.g. None, H2SO4, AlCl3, Lewis Acid"
          value={conditions.catalystIds[0] || ""}
          onChange={(e) =>
            onChange({
              ...conditions,
              catalystIds: e.target.value ? [e.target.value] : [],
            })
          }
          className="w-full px-2.5 py-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60 text-xs text-zinc-900 dark:text-white placeholder-zinc-400 dark:placeholder-zinc-600 focus:outline-none focus:border-zinc-500 dark:focus:border-white transition-smooth"
        />
      </div>

      {/* Advanced Knobs Toggle */}
      <div className="pt-1.5 border-t border-zinc-100 dark:border-zinc-800">
        <button
          onClick={() => setShowAdvanced(!showAdvanced)}
          className="flex items-center justify-between w-full py-1 text-xs text-zinc-500 hover:text-zinc-800 dark:hover:text-white transition-smooth"
        >
          <span>{t.advanced}</span>
          {showAdvanced ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
        </button>

        {showAdvanced && (
          <div className="mt-2 grid grid-cols-2 gap-2 animate-fadeIn pt-1">
            <div className="space-y-1">
              <label htmlFor="cond-pressure" className="text-[11px] text-zinc-500 dark:text-zinc-400">{t.pressure}</label>
              <div className="flex items-center rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60 px-2.5 py-1 focus-within:border-zinc-500 dark:focus-within:border-white transition-smooth">
                <input
                  id="cond-pressure"
                  name="pressure"
                  type="number"
                  value={conditions.pressure?.value ?? 1.0}
                  onChange={(e) => {
                    const parsed = parseFloat(e.target.value);
                    onChange({
                      ...conditions,
                      pressure: {
                        value: Number.isNaN(parsed) ? 1.0 : parsed,
                        unit: conditions.pressure?.unit ?? "atm",
                      },
                    });
                  }}
                  className="w-full bg-transparent text-xs text-zinc-900 dark:text-white focus:outline-none font-mono"
                />
                <span className="text-[11px] text-zinc-400 font-mono">atm</span>
              </div>
            </div>

            <div className="space-y-1">
              <label htmlFor="cond-ph" className="text-[11px] text-zinc-500 dark:text-zinc-400">pH</label>
              <input
                id="cond-ph"
                name="ph"
                type="number"
                step="0.1"
                placeholder="7.0"
                value={conditions.ph ?? ""}
                onChange={(e) =>
                  onChange({
                    ...conditions,
                    ph: e.target.value ? parseFloat(e.target.value) : undefined,
                  })
                }
                className="w-full px-2.5 py-1 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60 text-xs text-zinc-900 dark:text-white placeholder-zinc-400 dark:placeholder-zinc-600 focus:outline-none focus:border-zinc-500 dark:focus:border-white font-mono transition-smooth"
              />
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

import React from "react";
import { Language } from "../../lib/i18n";
import { ReactionConditions } from "../../types";

export interface PresetReaction {
  id: string;
  name: string;
  nameBn: string;
  equation: string;
  reactants: Array<{
    name: string;
    smiles: string;
    formula?: string;
    cid?: number;
    candidate_id?: string;
    role: "reactant" | "reagent";
  }>;
  conditions: ReactionConditions;
}

export const PRESET_REACTIONS: PresetReaction[] = [
  {
    id: "diels-alder",
    name: "Diels-Alder Addition",
    nameBn: "ডিলস-অল্ডার সংযোজন",
    equation: "C₅H₆ + C₄H₂O₃ → C₉H₈O₃",
    reactants: [
      {
        name: "Cyclopentadiene",
        smiles: "C1=CCC=C1",
        formula: "C5H6",
        cid: 7612,
        candidate_id: "pubchem-7612",
        role: "reactant",
      },
      {
        name: "Maleic Anhydride",
        smiles: "O=C1C=CC(=O)O1",
        formula: "C4H2O3",
        cid: 7923,
        candidate_id: "pubchem-7923",
        role: "reactant",
      },
    ],
    conditions: {
      temperature: { value: 25, unit: "C" },
      pressure: { value: 1.0, unit: "atm" },
      solventIds: ["Benzene"],
      catalystIds: [],
    },
  },
  {
    id: "fischer-esterification",
    name: "Fischer Esterification",
    nameBn: "ফিশার এস্টারিফিকেশন",
    equation: "CH₃COOH + C₂H₅OH ⇌ CH₃COOC₂H₅ + H₂O",
    reactants: [
      {
        name: "Acetic Acid",
        smiles: "CC(=O)O",
        formula: "C2H4O2",
        cid: 176,
        candidate_id: "pubchem-176",
        role: "reactant",
      },
      {
        name: "Ethanol",
        smiles: "CCO",
        formula: "C2H6O",
        cid: 702,
        candidate_id: "pubchem-702",
        role: "reactant",
      },
    ],
    conditions: {
      temperature: { value: 70, unit: "C" },
      solventIds: ["Neat"],
      catalystIds: ["H2SO4"],
    },
  },
  {
    id: "sn2-substitution",
    name: "SN2 Substitution",
    nameBn: "এসএন২ প্রতিস্থাপন",
    equation: "CH₃Br + OH⁻ → CH₃OH + Br⁻",
    reactants: [
      {
        name: "Bromomethane",
        smiles: "CBr",
        formula: "CH3Br",
        cid: 6323,
        candidate_id: "pubchem-6323",
        role: "reactant",
      },
      {
        name: "Hydroxide",
        smiles: "[OH-]",
        formula: "HO-",
        cid: 961,
        candidate_id: "pubchem-961",
        role: "reactant",
      },
    ],
    conditions: {
      temperature: { value: 20, unit: "C" },
      solventIds: ["DMSO"],
      catalystIds: [],
    },
  },
];

interface PresetSelectorProps {
  onSelectPreset: (preset: PresetReaction) => void;
  onSelectCustom: () => void;
  activePresetId?: string;
  lang: Language;
}

export const PresetSelector: React.FC<PresetSelectorProps> = ({
  onSelectPreset,
  onSelectCustom,
  activePresetId,
  lang,
}) => {
  const isCustomActive = activePresetId === "custom";
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
      <button
        type="button"
        data-testid="preset-custom"
        onClick={onSelectCustom}
        className={`px-4 py-3 rounded-xl text-left border transition-smooth select-none ${
          isCustomActive
            ? "bg-zinc-900 text-white dark:bg-white dark:text-black border-zinc-900 dark:border-white font-semibold shadow-sm"
            : "bg-white dark:bg-black border-zinc-200 dark:border-zinc-800 text-zinc-900 dark:text-white hover:border-zinc-400 dark:hover:border-zinc-700"
        }`}
      >
        <div className={`text-xs font-semibold tracking-tight ${lang === 'bn' ? 'font-bangla' : 'font-sans'}`}>
          {lang === "bn" ? "কাস্টম" : "Custom"}
        </div>
        <div
          className={`text-[11px] font-mono mt-1 ${
            isCustomActive ? "text-zinc-300 dark:text-zinc-700" : "text-zinc-500 dark:text-zinc-400"
          }`}
        >
          {lang === "bn" ? "যেকোনো বিক্রিয়ক ও শর্ত দিন" : "Any reactants & conditions"}
        </div>
      </button>

      {PRESET_REACTIONS.map((preset) => {
        const isActive = activePresetId === preset.id;
        return (
          <button
            key={preset.id}
            type="button"
            data-testid={`preset-${preset.id}`}
            onClick={() => onSelectPreset(preset)}
            className={`px-4 py-3 rounded-xl text-left border transition-smooth select-none ${
              isActive
                ? "bg-zinc-900 text-white dark:bg-white dark:text-black border-zinc-900 dark:border-white font-semibold shadow-sm"
                : "bg-white dark:bg-black border-zinc-200 dark:border-zinc-800 text-zinc-900 dark:text-white hover:border-zinc-400 dark:hover:border-zinc-700"
            }`}
          >
            <div className={`text-xs font-semibold tracking-tight ${lang === 'bn' ? 'font-bangla' : 'font-sans'}`}>
              {lang === "bn" ? preset.nameBn : preset.name}
            </div>
            <div
              className={`text-[11px] font-mono mt-1 ${
                isActive ? "text-zinc-300 dark:text-zinc-700" : "text-zinc-500 dark:text-zinc-400"
              }`}
            >
              {preset.equation}
            </div>
          </button>
        );
      })}
    </div>
  );
};

import React, { useState, useEffect } from "react";
import {
  Play,
  Pause,
  SkipBack,
  SkipForward,
  ChevronDown,
  ChevronUp,
  Download,
  Copy,
  Check,
  Bookmark,
  BookmarkCheck,
} from "lucide-react";
import { ReactionResult, AtomRecord } from "../../types";
import { MoleculeViewer3D } from "../molecules/MoleculeViewer3D";
import { Language, translations } from "../../lib/i18n";
import { api } from "../../services/api";

interface ResultsViewProps {
  result: ReactionResult;
  onReset: () => void;
  theme: "light" | "dark";
  lang: Language;
}

export const ResultsView: React.FC<ResultsViewProps> = ({ result, onReset, theme, lang }) => {
  const [currentFrameIndex, setCurrentFrameIndex] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playbackSpeed, setPlaybackSpeed] = useState<number>(1.0);
  const [activeTab, setActiveTab] = useState<"pathway" | "products">("pathway");

  const [showAtomMapping, setShowAtomMapping] = useState(false);
  const [showBondChanges, setShowBondChanges] = useState(false);
  const [showExport, setShowExport] = useState(false);
  const [showProvenance, setShowProvenance] = useState(false);
  const [copied, setCopied] = useState(false);

  // Save structure state
  const [saved, setSaved] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  const t = translations[lang];
  const frames = result.trajectory?.frames || [];
  const maxFrames = frames.length;

  const handleSaveStructure = async (productIndex = 0) => {
    const prod = result.products[productIndex] || result.products[0];
    if (!prod) return;
    setIsSaving(true);
    try {
      await api.saveCompound({
        name: prod.name || result.mechanismName || "Adduct",
        formula: prod.formula || "Adduct",
        smiles: prod.smiles || "",
        structure: prod.structure,
        equation: result.reactionEquation,
        notes: `Generated via ${result.mechanismName}`,
      });
      setSaved(true);
      setSaveMessage(t.savedSuccess);
      setTimeout(() => setSaveMessage(null), 5000);
    } catch {
      setSaveMessage("Failed to save structure.");
    } finally {
      setIsSaving(false);
    }
  };

  useEffect(() => {
    if (!isPlaying || maxFrames === 0) return;

    const intervalTime = Math.max(120, 600 / playbackSpeed);
    const timer = setInterval(() => {
      setCurrentFrameIndex((prev) => {
        if (prev >= maxFrames - 1) {
          setIsPlaying(false);
          return maxFrames - 1;
        }
        return prev + 1;
      });
    }, intervalTime);

    return () => clearInterval(timer);
  }, [isPlaying, maxFrames, playbackSpeed]);

  const currentFrame = frames[currentFrameIndex] || null;

  const downloadJson = () => {
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `reaction-result-${result.sourceJobId}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const copySummary = () => {
    const summary = `${result.mechanismName}\n${result.reactionEquation}\nProducts: ${result.products
      .map((p) => `${p.name} (${p.smiles})`)
      .join(", ")}`;
    navigator.clipboard.writeText(summary);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="space-y-5 animate-fadeIn">
      {/* 1. Reaction Header Banner (Flat minimal, NO gradients) */}
      <div className="p-5 sm:p-6 rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black transition-smooth">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center space-x-2 mb-1.5">
              <span className="px-2 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wider bg-zinc-100 dark:bg-zinc-900 text-zinc-800 dark:text-white border border-zinc-200 dark:border-zinc-800">
                {result.isIllustrative ? "Illustrative Fixture" : "Completed"}
              </span>
              <span className="text-[11px] font-mono text-zinc-400">
                #{result.sourceJobId.slice(0, 8)}
              </span>
            </div>

            <h2 className={`text-2xl sm:text-3xl font-serif tracking-tight text-zinc-900 dark:text-white font-normal ${lang === 'bn' ? 'font-bangla' : ''}`}>
              {result.mechanismName || "Chemical Transformation"}
            </h2>
            <p className="text-sm font-mono text-zinc-600 dark:text-zinc-400 mt-1">
              {result.reactionEquation}
            </p>
          </div>

          <div className="flex items-center flex-wrap gap-2">
            {/* Save Structure Button */}
            <button
              onClick={() => handleSaveStructure(0)}
              disabled={isSaving || saved}
              title={t.saveStructure}
              className={`px-3.5 py-1.5 rounded-lg border text-xs font-semibold flex items-center space-x-1.5 transition-smooth ${
                saved
                  ? "border-zinc-300 dark:border-zinc-800 bg-zinc-100 dark:bg-zinc-900 text-zinc-800 dark:text-white"
                  : "border-zinc-900 dark:border-white bg-zinc-900 text-white dark:bg-white dark:text-black hover:bg-zinc-800 dark:hover:bg-zinc-200"
              }`}
            >
              {saved ? <BookmarkCheck className="w-3.5 h-3.5" /> : <Bookmark className="w-3.5 h-3.5" />}
              <span>{saved ? "Saved to Library" : t.saveStructure}</span>
            </button>

            <button
              onClick={copySummary}
              className="px-3.5 py-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 hover:bg-zinc-100 dark:hover:bg-zinc-900 text-zinc-700 dark:text-white text-xs font-medium flex items-center space-x-1.5 transition-smooth"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-zinc-900 dark:text-white" /> : <Copy className="w-3.5 h-3.5" />}
              <span>{copied ? t.copied : "Copy"}</span>
            </button>

            <button
              onClick={onReset}
              className="px-4 py-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 hover:bg-zinc-100 dark:hover:bg-zinc-900 text-zinc-900 dark:text-white text-xs font-semibold transition-smooth"
            >
              {t.newReaction}
            </button>
          </div>
        </div>

        {saveMessage && (
          <div className="mt-3 px-3 py-2 rounded-lg bg-zinc-100 dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 text-xs text-zinc-800 dark:text-white font-mono animate-fadeIn">
            {saveMessage}
          </div>
        )}
      </div>

      {/* Illustrative / Warning Banner */}
      {(result.isIllustrative || (result.warnings && result.warnings.length > 0)) && (
        <div
          data-testid="results-warning-banner"
          className="px-4 py-2.5 rounded-xl border border-amber-300/60 dark:border-amber-800/60 bg-amber-50/80 dark:bg-amber-950/30 text-xs text-amber-800 dark:text-amber-300 space-y-1"
        >
          {result.warnings && result.warnings.length > 0 ? (
            result.warnings.map((w, i) => <div key={i}>{w}</div>)
          ) : (
            <div>Illustrative reference fixture — values are not live DFT/IRC calculations.</div>
          )}
        </div>
      )}

      {/* 2. Linked Reaction Conditions Banner */}
      {result.appliedConditions && (
        <div className="p-4 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs transition-smooth">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-zinc-600 dark:text-zinc-400">
            <span className="font-semibold text-zinc-900 dark:text-white font-serif tracking-tight">
              Applied Conditions:
            </span>
            <span>
              Temperature: <strong className="text-zinc-900 dark:text-white font-mono">{result.appliedConditions.temperature}</strong>
            </span>
            <span className="hidden sm:inline text-zinc-300 dark:text-zinc-700">•</span>
            <span>
              Pressure: <strong className="text-zinc-900 dark:text-white font-mono">{result.appliedConditions.pressure}</strong>
            </span>
            <span className="hidden sm:inline text-zinc-300 dark:text-zinc-700">•</span>
            <span>
              Solvent: <strong className="text-zinc-900 dark:text-white">{Array.isArray(result.appliedConditions.solvents) && result.appliedConditions.solvents.length > 0 ? result.appliedConditions.solvents.join(", ") : "Neat"}</strong>
            </span>
            <span className="hidden sm:inline text-zinc-300 dark:text-zinc-700">•</span>
            <span>
              Catalyst: <strong className="text-zinc-900 dark:text-white">{Array.isArray(result.appliedConditions.catalysts) && result.appliedConditions.catalysts.length > 0 ? result.appliedConditions.catalysts.join(", ") : "None"}</strong>
            </span>
            <span className="hidden sm:inline text-zinc-300 dark:text-zinc-700">•</span>
            <span>
              pH: <strong className="text-zinc-900 dark:text-white font-mono">{result.appliedConditions.ph}</strong>
            </span>
          </div>
          <span className="text-[10px] font-mono text-zinc-500 border border-zinc-200 dark:border-zinc-800 px-2 py-0.5 rounded self-start md:self-auto">
            {result.isIllustrative ? "Illustrative Model" : "Conditions Applied"}
          </span>
        </div>
      )}

      {/* 3. Key Metrics (Flat minimal cards) */}
      {result.metrics.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          {result.metrics.map((metric, idx) => (
            <div
              key={idx}
              className="p-3.5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black space-y-1 transition-smooth"
            >
              <div className="text-[10px] font-semibold text-zinc-400 uppercase tracking-wider">
                {metric.name}
              </div>
              <div className="text-lg sm:text-xl font-bold text-zinc-900 dark:text-white font-mono">
                {metric.value > 0 ? `+${metric.value}` : metric.value}{" "}
                <span className="text-xs font-normal text-zinc-500">{metric.unit}</span>
              </div>
              {metric.interpretation && (
                <div className="text-[11px] text-zinc-500 dark:text-zinc-400 leading-tight line-clamp-2">
                  {metric.interpretation}
                </div>
              )}
              {metric.method && (
                <div className="text-[9px] font-mono text-zinc-400 truncate" title={metric.method}>
                  {metric.method}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* 4. 3D Viewer & Pathway Player */}
      <div className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black overflow-hidden">
        {/* Mode Tabs */}
        <div className="flex items-center justify-between px-4 sm:px-6 py-3 border-b border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-black">
          <div className="flex items-center space-x-1.5">
            <button
              onClick={() => setActiveTab("pathway")}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-smooth ${
                activeTab === "pathway"
                  ? "bg-zinc-900 text-white dark:bg-white dark:text-black font-semibold"
                  : "text-zinc-600 dark:text-zinc-400 hover:bg-zinc-200 dark:hover:bg-zinc-900"
              }`}
            >
              {t.pathway}
            </button>
            <button
              onClick={() => setActiveTab("products")}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-smooth ${
                activeTab === "products"
                  ? "bg-zinc-900 text-white dark:bg-white dark:text-black font-semibold"
                  : "text-zinc-600 dark:text-zinc-400 hover:bg-zinc-200 dark:hover:bg-zinc-900"
              }`}
            >
              {t.products} ({result.products.length})
            </button>
          </div>

          <span className="text-[11px] font-mono text-zinc-500">
            {!result.isIllustrative
              ? "Computed Trajectory"
              : result.trajectory?.provenance || "Illustrative Pathway (Not DFT/IRC)"}
          </span>
        </div>

        {/* 3D Canvas */}
        <div className="p-3 bg-zinc-50 dark:bg-black">
          {activeTab === "pathway" ? (
            <div className="space-y-3">
              <MoleculeViewer3D
                trajectoryAtoms={currentFrame?.atoms || result.products[0]?.structure.atoms}
                structure={result.products[0]?.structure}
                title={
                  currentFrame?.description ||
                  `Reaction Step ${currentFrameIndex + 1}/${maxFrames}`
                }
                subtitle={
                  currentFrame?.energyRelKcal !== undefined
                    ? `Relative Energy: ${currentFrame.energyRelKcal > 0 ? "+" : ""}${currentFrame.energyRelKcal} kcal/mol`
                    : undefined
                }
                height="460px"
                theme={theme}
                lang={lang}
              />

              {/* Timeline Player (Flat minimal) */}
              {maxFrames > 1 && (
                <div className="p-3 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="flex items-center space-x-1.5">
                    <button
                      onClick={() => setCurrentFrameIndex(0)}
                      title="Rewind"
                      className="p-1.5 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-smooth"
                    >
                      <SkipBack className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => setIsPlaying(!isPlaying)}
                      className="px-3 py-1.5 rounded-lg bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900 hover:bg-zinc-800 dark:hover:bg-zinc-200 text-xs font-semibold flex items-center space-x-1.5 transition-smooth"
                    >
                      {isPlaying ? (
                        <>
                          <Pause className="w-3.5 h-3.5" />
                          <span>{t.pause}</span>
                        </>
                      ) : (
                        <>
                          <Play className="w-3.5 h-3.5" />
                          <span>{t.play}</span>
                        </>
                      )}
                    </button>
                    <button
                      onClick={() => setCurrentFrameIndex(maxFrames - 1)}
                      title="Forward"
                      className="p-1.5 rounded-lg text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-smooth"
                    >
                      <SkipForward className="w-4 h-4" />
                    </button>

                    {/* Speed Selector */}
                    <div className="flex items-center space-x-1 pl-2 border-l border-zinc-200 dark:border-zinc-800">
                      {[0.5, 1.0, 2.0].map((s) => (
                        <button
                          key={s}
                          onClick={() => setPlaybackSpeed(s)}
                          className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold transition-smooth ${
                            playbackSpeed === s
                              ? "bg-zinc-200 dark:bg-zinc-800 text-zinc-900 dark:text-zinc-100"
                              : "text-zinc-400 hover:text-zinc-600 dark:hover:text-zinc-200"
                          }`}
                        >
                          {s}x
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Range Scrubber */}
                  <div className="flex-1 flex items-center space-x-2.5 px-1">
                    <span className="text-[11px] font-mono text-zinc-400">
                      {(currentFrameIndex + 1).toString().padStart(2, "0")}
                    </span>
                    <input
                      type="range"
                      min={0}
                      max={maxFrames - 1}
                      value={currentFrameIndex}
                      onChange={(e) => {
                        setIsPlaying(false);
                        setCurrentFrameIndex(parseInt(e.target.value));
                      }}
                      className="w-full accent-zinc-900 dark:accent-zinc-100 cursor-pointer h-1 bg-zinc-200 dark:bg-zinc-800 rounded-lg appearance-none"
                    />
                    <span className="text-[11px] font-mono text-zinc-400">
                      {maxFrames.toString().padStart(2, "0")}
                    </span>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {result.products.map((prod, idx) => (
                <div key={idx} className="p-3.5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-2">
                  <div className="flex items-center justify-between">
                    <div>
                      <h4 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{prod.name}</h4>
                      <p className="text-[11px] font-mono text-zinc-500">{prod.smiles}</p>
                    </div>
                    {prod.yieldPercent !== undefined && (
                      <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-zinc-100 dark:bg-zinc-800 text-zinc-700 dark:text-zinc-300">
                        {prod.yieldPercent}%
                      </span>
                    )}
                  </div>
                  <MoleculeViewer3D
                    structure={prod.structure}
                    height="300px"
                    title={prod.formula || "Structure"}
                    theme={theme}
                    lang={lang}
                  />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* 4. Collapsible Deep-Dives */}
      <div className="space-y-2">
        {/* Accordion 1: Atom Mapping */}
        {result.atomMapping && result.atomMapping.length > 0 && (
          <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 overflow-hidden">
            <button
              onClick={() => setShowAtomMapping(!showAtomMapping)}
              className="flex items-center justify-between w-full px-5 py-3 text-xs font-semibold text-zinc-800 dark:text-zinc-200 hover:bg-zinc-50 dark:hover:bg-zinc-800/50 transition-smooth"
            >
              <span>{t.atomMapping} ({result.atomMapping.length} Atoms)</span>
              {showAtomMapping ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
            </button>

            {showAtomMapping && (
              <div className="p-4 border-t border-zinc-100 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 animate-fadeIn overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="border-b border-zinc-200 dark:border-zinc-800 text-zinc-400">
                      <th className="py-1.5 px-3">Reactant Atom</th>
                      <th className="py-1.5 px-3">Product Atom</th>
                      <th className="py-1.5 px-3">Reactant Index</th>
                      <th className="py-1.5 px-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800/40">
                    {result.atomMapping.map((item, idx) => (
                      <tr key={idx} className="hover:bg-zinc-100/60 dark:hover:bg-zinc-900/60 transition-smooth">
                        <td className="py-1.5 px-3 text-zinc-900 dark:text-white font-semibold">{item.reactantAtomId}</td>
                        <td className="py-1.5 px-3 text-zinc-600 dark:text-zinc-400">{item.productAtomId || "—"}</td>
                        <td className="py-1.5 px-3 text-zinc-500">#{item.reactantMoleculeIndex + 1}</td>
                        <td className="py-1.5 px-3">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase ${
                              item.status === "transformed"
                                ? "bg-zinc-200 text-zinc-900 dark:bg-white dark:text-black font-semibold"
                                : "bg-zinc-100 text-zinc-800 dark:bg-zinc-800 dark:text-zinc-300"
                            }`}
                          >
                            {item.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* Accordion 2: Bond Changes */}
        {result.bondChanges && result.bondChanges.length > 0 && (
          <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black overflow-hidden">
            <button
              onClick={() => setShowBondChanges(!showBondChanges)}
              className="flex items-center justify-between w-full px-5 py-3 text-xs font-semibold text-zinc-800 dark:text-white hover:bg-zinc-50 dark:hover:bg-zinc-900/50 transition-smooth"
            >
              <span>{t.bondChanges} ({result.bondChanges.length})</span>
              {showBondChanges ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
            </button>

            {showBondChanges && (
              <div className="p-4 border-t border-zinc-100 dark:border-zinc-800 bg-zinc-50 dark:bg-black animate-fadeIn grid grid-cols-1 sm:grid-cols-2 gap-2">
                {result.bondChanges.map((change, idx) => (
                  <div
                    key={idx}
                    className="p-2.5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 flex items-start space-x-2.5"
                  >
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase mt-0.5 ${
                        change.change === "formed"
                          ? "bg-zinc-200 text-zinc-900 dark:bg-white dark:text-black font-semibold"
                          : "bg-zinc-100 text-zinc-800 dark:bg-zinc-800 dark:text-zinc-300"
                      }`}
                    >
                      {change.change.replace("_", " ")}
                    </span>
                    <div className="text-xs">
                      <div className="font-mono text-zinc-900 dark:text-white font-semibold">
                        {change.atomId1} — {change.atomId2}
                      </div>
                      {change.description && (
                        <div className="text-zinc-500 dark:text-zinc-400 text-[11px] mt-0.5">{change.description}</div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Accordion 3: Data Export */}
        <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black overflow-hidden">
          <button
            onClick={() => setShowExport(!showExport)}
            className="flex items-center justify-between w-full px-5 py-3 text-xs font-semibold text-zinc-800 dark:text-white hover:bg-zinc-50 dark:hover:bg-zinc-900/50 transition-smooth"
          >
            <span>{t.exportData}</span>
            {showExport ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
          </button>

          {showExport && (
            <div className="p-4 border-t border-zinc-100 dark:border-zinc-800 bg-zinc-50 dark:bg-black animate-fadeIn flex flex-wrap gap-2">
              <button
                onClick={downloadJson}
                className="px-3.5 py-2 rounded-lg bg-zinc-900 text-white dark:bg-white dark:text-black hover:bg-zinc-800 dark:hover:bg-zinc-200 text-xs font-semibold flex items-center space-x-1.5 transition-smooth"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Result JSON</span>
              </button>

              {result.products.map((prod, idx) => (
                <button
                  key={idx}
                  disabled={!prod.structure.content}
                  onClick={() => {
                    if (!prod.structure.content) return;
                    const blob = new Blob([prod.structure.content], { type: "text/plain" });
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = `${prod.name || "molecule"}.sdf`;
                    a.click();
                    URL.revokeObjectURL(url);
                  }}
                  className="px-3.5 py-2 rounded-lg border border-zinc-200 dark:border-zinc-800 hover:bg-zinc-100 dark:hover:bg-zinc-900 disabled:opacity-40 disabled:cursor-not-allowed text-zinc-700 dark:text-white text-xs font-medium flex items-center space-x-1.5 transition-smooth"
                >
                  <Download className="w-3.5 h-3.5 text-zinc-400" />
                  <span>{prod.name} (SDF)</span>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Accordion 4: Provenance */}
        <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black overflow-hidden">
          <button
            onClick={() => setShowProvenance(!showProvenance)}
            className="flex items-center justify-between w-full px-5 py-3 text-xs font-semibold text-zinc-800 dark:text-white hover:bg-zinc-50 dark:hover:bg-zinc-900/50 transition-smooth"
          >
            <span>{t.provenance}</span>
            {showProvenance ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
          </button>

          {showProvenance && (
            <div className="p-4 border-t border-zinc-100 dark:border-zinc-800 bg-zinc-50 dark:bg-black animate-fadeIn text-xs text-zinc-500 space-y-1.5">
              <div>
                <strong className="text-zinc-800 dark:text-white">Model:</strong> {result.provenance.modelName} (v{result.provenance.modelVersion})
              </div>
              <div>
                <strong className="text-zinc-800 dark:text-white">Provider:</strong> {result.provenance.provider}
              </div>
              <div>
                <strong className="text-zinc-800 dark:text-white">Date:</strong> {new Date(result.provenance.generatedAt).toLocaleString()}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

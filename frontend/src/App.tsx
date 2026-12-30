import React, { useState, useEffect, useRef } from "react";
import {
  Plus,
  Play,
  Layers,
  FlaskConical,
} from "lucide-react";
import {
  MolecularInput,
  ReactionConditions,
  ReactionResult,
  JobStatusResponse,
  CapabilitiesResponse,
} from "./types";
import { api } from "./services/api";
import { Language, translations } from "./lib/i18n";
import { Header } from "./components/common/Header";
import { ToastContainer, ToastMessage } from "./components/common/Toast";
import { ReactantCard } from "./components/molecules/ReactantCard";
import { MoleculeViewer3D } from "./components/molecules/MoleculeViewer3D";
import { StructureSketcherModal } from "./components/molecules/StructureSketcherModal";
import { ConditionsPanel } from "./components/conditions/ConditionsPanel";
import { PresetSelector, PRESET_REACTIONS, PresetReaction } from "./components/reaction/PresetSelector";
import { JobProgressModal } from "./components/reaction/JobProgressModal";
import { ResultsView } from "./components/reaction/ResultsView";

export function App() {
  const [capabilities, setCapabilities] = useState<CapabilitiesResponse | null>(null);

  // Theme & Language State
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    return (localStorage.getItem("theme") as "light" | "dark") || "dark";
  });
  const [lang, setLang] = useState<Language>(() => {
    return (localStorage.getItem("lang") as Language) || "en";
  });

  const t = translations[lang];

  // Apply theme to html element
  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    localStorage.setItem("theme", theme);
  }, [theme]);

  // Save lang to localStorage
  useEffect(() => {
    localStorage.setItem("lang", lang);
  }, [lang]);

  // Keyboard shortcut for language toggle (Alt+L)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && (e.key === "l" || e.key === "L")) {
        e.preventDefault();
        setLang((prev) => (prev === "en" ? "bn" : "en"));
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  // Multiple Reactants State
  const [reactants, setReactants] = useState<MolecularInput[]>([
    {
      inputId: "r1",
      role: "reactant",
      displayName: "Cyclopentadiene",
      inputType: "smiles",
      inputValue: "C1=CCC=C1",
      coefficient: 1,
    },
    {
      inputId: "r2",
      role: "reactant",
      displayName: "Maleic Anhydride",
      inputType: "smiles",
      inputValue: "O=C1C=CC(=O)O1",
      coefficient: 1,
    },
  ]);

  // Reaction Conditions State
  const [conditions, setConditions] = useState<ReactionConditions>({
    temperature: { value: 25, unit: "C" },
    pressure: { value: 1.0, unit: "atm" },
    solventIds: ["Benzene"],
    catalystIds: [],
  });

  const [activePresetId, setActivePresetId] = useState<string>("diels-alder");
  const [selected3DIndex, setSelected3DIndex] = useState<number>(0);
  const [sketcherOpen, setSketcherOpen] = useState(false);
  const [sketcherTargetIdx, setSketcherTargetIdx] = useState<number>(0);

  // Job & Simulation State
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [activeJob, setActiveJob] = useState<JobStatusResponse | null>(null);
  const [result, setResult] = useState<ReactionResult | null>(null);

  // Toast notifications
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const presetRequestIdRef = useRef(0);
  const jobUnsubRef = useRef<(() => void) | null>(null);
  const toastSeqRef = useRef(0);

  useEffect(() => {
    return () => {
      if (jobUnsubRef.current) {
        jobUnsubRef.current();
        jobUnsubRef.current = null;
      }
    };
  }, []);

  const addToast = (type: "success" | "error" | "info", title: string, message: string) => {
    const id = `${Date.now()}-${++toastSeqRef.current}`;
    setToasts((prev) => [...prev, { id, type, title, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4000);
  };

  // Custom Workspace Selection (blank reactants, neutral conditions, cancels pending preset/job calls)
  const handleSelectCustom = () => {
    presetRequestIdRef.current += 1;
    if (jobUnsubRef.current) {
      jobUnsubRef.current();
      jobUnsubRef.current = null;
    }
    setActiveJob(null);
    setIsSubmitting(false);
    setResult(null);
    setActivePresetId("custom");
    setReactants([
      {
        inputId: `custom-${Date.now()}`,
        role: "reactant",
        displayName: "Reactant #1",
        inputType: "smiles",
        inputValue: "",
        coefficient: 1,
      },
    ]);
    setConditions({
      temperature: { value: 25, unit: "C" },
      pressure: { value: 1.0, unit: "atm" },
      solventIds: [],
      catalystIds: [],
      ph: 7.4,
    });
    setSelected3DIndex(0);
    addToast("info", "Custom Workspace", "Enter any reactants, formulas, or SMILES.");
  };

  // Preset Selection with race-condition & stale-response protection
  const handleSelectPreset = async (preset: PresetReaction) => {
    const currentReqId = ++presetRequestIdRef.current;
    if (jobUnsubRef.current) {
      jobUnsubRef.current();
      jobUnsubRef.current = null;
    }
    setActiveJob(null);
    setIsSubmitting(false);
    setActivePresetId(preset.id);
    setResult(null);

    const newReactants: MolecularInput[] = preset.reactants.map((pr, idx) => ({
      inputId: `r${idx + 1}`,
      role: pr.role,
      displayName: pr.name,
      inputType: "smiles",
      inputValue: pr.smiles,
      coefficient: 1,
      isValid: true,
    }));

    setReactants(newReactants);
    setConditions(preset.conditions);
    setSelected3DIndex(0);

    addToast("info", "Loaded Benchmark", preset.name);

    // Concurrently resolve each demo reactant through production API
    await Promise.all(
      preset.reactants.map(async (pr, idx) => {
        try {
          const cidQuery = pr.candidate_id?.startsWith("pubchem-")
            ? pr.candidate_id.replace("pubchem-", "")
            : pr.candidate_id;
          const res = await api.resolveMolecule(
            cidQuery || pr.smiles,
            cidQuery ? "cid" : "smiles",
            pr.candidate_id
          );
          if (presetRequestIdRef.current !== currentReqId) return;

          if (res.structure) {
            setReactants((curr) =>
              curr.map((r, i) =>
                i === idx
                  ? {
                      ...r,
                      structure: res.structure,
                      resolved: res.resolved,
                      isValid: true,
                    }
                  : r
              )
            );
          }
        } catch {
          // If candidate_id fails, fallback to standard smiles resolution
          try {
            const fallbackRes = await api.resolveMolecule(pr.smiles, "smiles");
            if (presetRequestIdRef.current !== currentReqId) return;
            if (fallbackRes.structure) {
              setReactants((curr) =>
                curr.map((r, i) =>
                  i === idx
                    ? {
                        ...r,
                        structure: fallbackRes.structure,
                        resolved: fallbackRes.resolved,
                        isValid: true,
                      }
                    : r
                )
              );
            }
          } catch {
            if (presetRequestIdRef.current === currentReqId) {
              setReactants((curr) =>
                curr.map((r, i) => (i === idx ? { ...r, isValid: false } : r))
              );
              addToast("error", "Preset Lookup Failed", `Could not load ${pr.name}.`);
            }
          }
        }
      })
    );
  };

  // Initial load: capabilities & default benchmark (guarded against React StrictMode double-mount)
  const hasLoadedInitialRef = useRef(false);
  useEffect(() => {
    if (hasLoadedInitialRef.current) return;
    hasLoadedInitialRef.current = true;
    api.getCapabilities().then(setCapabilities);
    handleSelectPreset(PRESET_REACTIONS[0]);
  }, []);

  // Add blank reactant
  const handleAddEmptyReactant = () => {
    const newIdx = reactants.length + 1;
    setActivePresetId("custom");
    setReactants((prev) => [
      ...prev,
      {
        inputId: `r${Date.now()}`,
        role: "reactant",
        displayName: `Substrate #${newIdx}`,
        inputType: "smiles",
        inputValue: "",
        coefficient: 1,
      },
    ]);
    setSelected3DIndex(reactants.length);
  };

  // Remove reactant
  const handleRemoveReactant = (idx: number) => {
    if (reactants.length <= 1) {
      addToast("info", "Notice", "At least one reactant is required.");
      return;
    }
    setActivePresetId("custom");
    const filtered = reactants.filter((_, i) => i !== idx);
    setReactants(filtered);
    if (selected3DIndex >= filtered.length) {
      setSelected3DIndex(0);
    }
  };

  // Submit Simulation
  const handleRunSimulation = async () => {
    const emptyReactant = reactants.find((r) => !r.inputValue.trim());
    if (emptyReactant) {
      addToast("error", "Missing Formula", "Please provide a chemical formula or SMILES for all reactants.");
      return;
    }

    setIsSubmitting(true);
    setResult(null);

    try {
      const submission = await api.submitReaction(reactants, conditions);
      setActiveJob({
        jobId: submission.jobId,
        status: "queued",
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
        progressPct: 5,
        currentStageMessage: "Simulation job initialized.",
        events: [],
      });

      if (jobUnsubRef.current) {
        jobUnsubRef.current();
        jobUnsubRef.current = null;
      }

      jobUnsubRef.current = api.subscribeToJob(
        submission.jobId,
        (progress) => setActiveJob(progress),
        (finalResult) => {
          jobUnsubRef.current = null;
          setActiveJob(null);
          setIsSubmitting(false);
          setResult(finalResult);
          addToast("success", "Simulation Completed", finalResult.mechanismName || "Reaction pathway computed.");
        },
        (errorMsg) => {
          jobUnsubRef.current = null;
          setActiveJob(null);
          setIsSubmitting(false);
          addToast("error", "Simulation Error", errorMsg);
        }
      );
    } catch (err: any) {
      setIsSubmitting(false);
      setActiveJob(null);
      addToast("error", "Error", err.message || "Failed to submit calculation.");
    }
  };

  const handleCancelSimulation = () => {
    if (jobUnsubRef.current) {
      jobUnsubRef.current();
      jobUnsubRef.current = null;
    }
    if (activeJob) {
      api.cancelJob(activeJob.jobId).catch(() => {});
    }
    setActiveJob(null);
    setIsSubmitting(false);
  };

  const handleResetWorkbench = () => {
    if (jobUnsubRef.current) {
      jobUnsubRef.current();
      jobUnsubRef.current = null;
    }
    setIsSubmitting(false);
    setResult(null);
    setActiveJob(null);
    handleSelectPreset(PRESET_REACTIONS[0]);
  };

  const handleRetry3DForCurrent = async () => {
    const currentIdx = selected3DIndex;
    const current = reactants[currentIdx];
    if (!current) return;
    const targetInputId = current.inputId;
    const reqId = presetRequestIdRef.current;
    const target = current.resolved?.canonicalSmiles || current.inputValue;
    if (!target) return;
    try {
      const res = await api.resolveMolecule(target, "auto");
      if (presetRequestIdRef.current !== reqId) return;
      if (res.structure) {
        setReactants((prev) =>
          prev.map((r) =>
            r.inputId === targetInputId
              ? { ...r, structure: res.structure, resolved: res.resolved }
              : r
          )
        );
        addToast("success", "3D Regenerated", `Successfully generated 3D structure for ${current.displayName || target}`);
      }
    } catch (e: unknown) {
      if (presetRequestIdRef.current !== reqId) return;
      addToast("error", "3D Retry Failed", e instanceof Error ? e.message : "Could not generate 3D conformer");
    }
  };

  const currentSelectedStructure = reactants[selected3DIndex]?.structure;

  return (
    <div className={`min-h-screen bg-zinc-50 dark:bg-black text-zinc-900 dark:text-white flex flex-col transition-colors duration-200 ${lang === 'bn' ? 'font-bangla' : 'font-sans'}`}>
      {/* Toast Alert Container */}
      <ToastContainer toasts={toasts} onDismiss={(id) => setToasts((t) => t.filter((x) => x.id !== id))} />

      {/* Modern Minimal Header */}
      <Header
        capabilities={capabilities}
        onReset={handleResetWorkbench}
        theme={theme}
        onToggleTheme={() => setTheme(theme === "dark" ? "light" : "dark")}
        lang={lang}
        onToggleLang={() => setLang(lang === "en" ? "bn" : "en")}
      />

      {/* 2D Structure Sketcher Modal */}
      <StructureSketcherModal
        isOpen={sketcherOpen}
        onClose={() => setSketcherOpen(false)}
        lang={lang}
        onApply={(smiles, name) => {
          const targetIdx = sketcherTargetIdx;
          const targetInputId = reactants[targetIdx]?.inputId;
          const reqId = presetRequestIdRef.current;
          setActivePresetId("custom");
          setReactants((curr) =>
            curr.map((r, idx) =>
              idx === targetIdx
                ? {
                    ...r,
                    inputValue: smiles,
                    displayName: name || r.displayName,
                    structure: undefined,
                    resolved: undefined,
                    isValid: undefined,
                  }
                : r
            )
          );
          api
            .resolveMolecule(smiles, "smiles")
            .then((res) => {
              if (presetRequestIdRef.current !== reqId) return;
              if (res.structure) {
                setReactants((curr) =>
                  curr.map((r) =>
                    r.inputId === targetInputId
                      ? { ...r, structure: res.structure, resolved: res.resolved, isValid: true }
                      : r
                  )
                );
              }
            })
            .catch((err: unknown) => {
              if (presetRequestIdRef.current !== reqId) return;
              addToast(
                "error",
                "Sketch Resolution Failed",
                err instanceof Error ? err.message : "Could not resolve sketched SMILES."
              );
            });
          addToast("success", "Structure Applied", smiles);
        }}
      />

      {/* Job Progress Modal */}
      <JobProgressModal jobStatus={activeJob} onCancel={handleCancelSimulation} lang={lang} />

      {/* Main Content Area */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-5 space-y-6">
        {result ? (
          <ResultsView result={result} onReset={() => setResult(null)} theme={theme} lang={lang} />
        ) : (
          <>
            {/* 1. Custom + Concise Reaction Benchmarks */}
            <PresetSelector
              onSelectPreset={handleSelectPreset}
              onSelectCustom={handleSelectCustom}
              activePresetId={activePresetId}
              lang={lang}
            />

            {/* 2. Viewport-Level Width 3D Molecular Stage */}
            <section className="space-y-2.5">
              <div className="flex items-center justify-between px-1">
                <div className="flex items-center space-x-2">
                  <span className="text-xs font-serif tracking-tight text-zinc-900 dark:text-white font-medium uppercase">
                    3D Molecular Stage
                  </span>
                  <span className="text-xs text-zinc-400 dark:text-zinc-600">•</span>
                  <span className="text-xs font-mono text-zinc-600 dark:text-zinc-400">
                    {reactants[selected3DIndex]?.displayName || `Reactant #${selected3DIndex + 1}`}
                  </span>
                </div>

                <div className="flex items-center space-x-1.5">
                  {reactants.map((r, idx) => (
                    <button
                      key={r.inputId}
                      onClick={() => setSelected3DIndex(idx)}
                      className={`px-2.5 py-1 rounded-lg text-xs font-mono transition-smooth ${
                        selected3DIndex === idx
                          ? "bg-zinc-900 text-white dark:bg-white dark:text-black font-semibold border border-zinc-900 dark:border-white shadow-sm"
                          : "border border-zinc-200 dark:border-zinc-800 text-zinc-600 dark:text-zinc-400 hover:border-zinc-400 dark:hover:border-zinc-600"
                      }`}
                    >
                      {r.resolved?.molecularFormula || r.displayName || `#${idx + 1}`}
                    </button>
                  ))}
                </div>
              </div>

              {/* Viewport-level wide 3D Canvas */}
              <div className="w-full">
                <MoleculeViewer3D
                  structure={currentSelectedStructure}
                  title={reactants[selected3DIndex]?.displayName || "Molecular Geometry"}
                  subtitle={reactants[selected3DIndex]?.resolved?.molecularFormula}
                  height="460px"
                  theme={theme}
                  lang={lang}
                  onRetry3D={handleRetry3DForCurrent}
                />
              </div>
            </section>

            {/* 3. Lower Split Workbench: Multiple Reactants Manager (7 cols) | Conditions & Run (5 cols) */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
              {/* Left: Multiple Reactants Manager */}
              <div className="lg:col-span-7 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-serif tracking-tight text-zinc-900 dark:text-white font-medium">
                    {t.reactants} ({reactants.length})
                  </h3>
                  <button
                    onClick={handleAddEmptyReactant}
                    className="text-xs text-zinc-500 hover:text-zinc-900 dark:hover:text-white font-medium flex items-center space-x-1 transition-smooth px-2.5 py-1 rounded-lg border border-zinc-200 dark:border-zinc-800 hover:bg-zinc-100 dark:hover:bg-zinc-900"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>{t.addReactant}</span>
                  </button>
                </div>

                <div className="space-y-2.5">
                  {reactants.map((reactant, idx) => (
                    <ReactantCard
                      key={reactant.inputId}
                      reactant={reactant}
                      index={idx}
                      isSelectedFor3D={selected3DIndex === idx}
                      onSelectFor3D={() => setSelected3DIndex(idx)}
                      onUpdate={(updated) => {
                        if (updated.inputValue !== reactant.inputValue) {
                          setActivePresetId("custom");
                        }
                        const copy = [...reactants];
                        copy[idx] = updated;
                        setReactants(copy);
                      }}
                      onRemove={() => handleRemoveReactant(idx)}
                      onOpenSketcher={() => {
                        setSketcherTargetIdx(idx);
                        setSketcherOpen(true);
                      }}
                      targetPh={conditions.ph}
                      lang={lang}
                    />
                  ))}
                </div>
              </div>

              {/* Right: Conditions Panel & Simulation Action */}
              <div className="lg:col-span-5 space-y-4">
                <ConditionsPanel conditions={conditions} onChange={setConditions} lang={lang} />

                {/* Flat, Modern Simulation Button (Zero Gradient, Strict 3-Color Dark Mode) */}
                <button
                  onClick={handleRunSimulation}
                  disabled={isSubmitting}
                  className="w-full py-3.5 px-4 rounded-xl bg-zinc-900 text-white dark:bg-white dark:text-black hover:bg-zinc-800 dark:hover:bg-zinc-200 disabled:opacity-40 text-xs font-semibold tracking-wider transition-smooth flex items-center justify-center space-x-2 border border-zinc-900 dark:border-white shadow-sm"
                >
                  <Play className="w-3.5 h-3.5 fill-current" />
                  <span>{isSubmitting ? t.simulating : t.simulate}</span>
                </button>
              </div>
            </div>
          </>
        )}
      </main>

      {/* Clean Minimal Footer */}
      <footer className="border-t border-zinc-200 dark:border-zinc-800 py-5 text-center text-xs text-zinc-400 dark:text-zinc-500">
        <div className="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
          <span className="font-serif tracking-tight text-zinc-600 dark:text-zinc-400">
            Molecular Reaction Workbench
          </span>
          <span className="font-mono text-[11px]">
            RDKit ETKDGv3 • Universal Search & Persistent Molecule Library
          </span>
        </div>
      </footer>
    </div>
  );
}

export default App;

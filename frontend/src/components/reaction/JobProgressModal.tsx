import React, { useEffect, useState } from "react";
import { Loader2, X, Check } from "lucide-react";
import { JobStatusResponse, ReactionJobStatus } from "../../types";
import { Language, translations } from "../../lib/i18n";

interface JobProgressModalProps {
  jobStatus: JobStatusResponse | null;
  onCancel: () => void;
  lang?: Language;
}

const STAGES: { key: ReactionJobStatus; label: string; labelBn: string }[] = [
  { key: "queued", label: "Queued", labelBn: "অপেক্ষারত" },
  { key: "preparing", label: "3D Embedding", labelBn: "ত্রিমাত্রিক বিন্যাস" },
  { key: "predicting", label: "Transition States", labelBn: "ক্রান্তিকালীন অবস্থা" },
  { key: "simulating", label: "Trajectory Integration", labelBn: "গতিপথ গণনা" },
  { key: "assembling", label: "Synthesizing Adduct", labelBn: "ফলাফল প্রস্তুত" },
];

export const JobProgressModal: React.FC<JobProgressModalProps> = ({ jobStatus, onCancel, lang = "en" }) => {
  const [elapsedSec, setElapsedSec] = useState<number>(0);
  const t = translations[lang];

  const isActive =
    jobStatus !== null &&
    jobStatus.status !== "completed" &&
    jobStatus.status !== "failed" &&
    jobStatus.status !== "cancelled";

  useEffect(() => {
    if (!isActive) {
      setElapsedSec(0);
      return;
    }
    setElapsedSec(0);
    const timer = setInterval(() => {
      setElapsedSec((prev) => parseFloat((prev + 0.1).toFixed(1)));
    }, 100);
    return () => clearInterval(timer);
  }, [isActive, jobStatus?.jobId]);

  if (!isActive || !jobStatus) return null;

  const currentStageIndex = STAGES.findIndex((s) => s.key === jobStatus.status);
  const activeIdx = currentStageIndex >= 0 ? currentStageIndex : 0;
  const progressPct = jobStatus.progressPct ?? Math.min(95, (activeIdx + 1) * 20);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm animate-fadeIn">
      <div className="relative w-full max-w-md rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-black p-6 shadow-2xl space-y-5">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="w-8 h-8 rounded-lg bg-zinc-100 dark:bg-zinc-900 text-zinc-900 dark:text-white flex items-center justify-center border border-zinc-200 dark:border-zinc-800">
              <Loader2 className="w-4 h-4 animate-spin" />
            </div>
            <div>
              <h3 className="text-base font-serif tracking-tight text-zinc-900 dark:text-white">
                {t.simulating}
              </h3>
              <p className="text-[11px] text-zinc-400 font-mono mt-0.5">
                {elapsedSec}s elapsed
              </p>
            </div>
          </div>

          <button
            onClick={onCancel}
            title={t.cancel}
            className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-900 dark:hover:text-white hover:bg-zinc-100 dark:hover:bg-zinc-900 transition-smooth"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Progress Bar (Flat, zero gradient) */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between text-xs">
            <span className="text-zinc-500 dark:text-zinc-400 font-medium">Status</span>
            <span className="font-mono font-bold text-zinc-900 dark:text-white">{progressPct}%</span>
          </div>
          <div className="w-full h-1.5 rounded-full bg-zinc-100 dark:bg-zinc-900 overflow-hidden">
            <div
              className="h-full bg-zinc-900 dark:bg-white transition-smooth"
              style={{ width: `${progressPct}%` }}
            />
          </div>
        </div>

        {/* Live Message */}
        <div className="p-3 rounded-lg bg-zinc-50 dark:bg-zinc-900/60 border border-zinc-100 dark:border-zinc-800 text-xs text-zinc-700 dark:text-zinc-300 font-mono truncate">
          {jobStatus.currentStageMessage}
        </div>

        {/* Stages */}
        <div className="space-y-1.5">
          {STAGES.map((stage, idx) => {
            const isCompleted = idx < activeIdx;
            const isCurrent = idx === activeIdx;
            return (
              <div
                key={stage.key}
                className={`flex items-center justify-between text-xs px-2.5 py-1.5 rounded-lg transition-smooth ${
                  isCurrent
                    ? "bg-zinc-100 dark:bg-zinc-900 font-medium text-zinc-900 dark:text-white"
                    : isCompleted
                    ? "text-zinc-700 dark:text-zinc-300"
                    : "text-zinc-400 dark:text-zinc-600"
                }`}
              >
                <div className="flex items-center space-x-2">
                  <div
                    className={`w-3.5 h-3.5 rounded-full flex items-center justify-center text-[9px] ${
                      isCompleted
                        ? "bg-zinc-800 text-white dark:bg-white dark:text-black font-bold"
                        : isCurrent
                        ? "bg-zinc-900 text-white dark:bg-white dark:text-black font-bold"
                        : "bg-zinc-200 dark:bg-zinc-800 text-zinc-500 dark:text-zinc-400"
                    }`}
                  >
                    {isCompleted ? <Check className="w-2.5 h-2.5" /> : idx + 1}
                  </div>
                  <span>{lang === "bn" ? stage.labelBn : stage.label}</span>
                </div>

                <span className="text-[10px] font-mono text-zinc-400">
                  {isCompleted ? "Done" : isCurrent ? "Active" : "Wait"}
                </span>
              </div>
            );
          })}
        </div>

        {/* Cancel Action */}
        <div className="pt-1 flex justify-end">
          <button
            onClick={onCancel}
            className="px-3.5 py-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 hover:bg-zinc-100 dark:hover:bg-zinc-900 text-zinc-700 dark:text-white text-xs font-medium transition-smooth"
          >
            {t.cancel}
          </button>
        </div>
      </div>
    </div>
  );
};

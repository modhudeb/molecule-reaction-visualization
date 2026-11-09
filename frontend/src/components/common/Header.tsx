import React from "react";
import { Sun, Moon, RotateCcw, Globe } from "lucide-react";
import { Language, translations } from "../../lib/i18n";
import { CapabilitiesResponse } from "../../types";

interface HeaderProps {
  capabilities: CapabilitiesResponse | null;
  onReset: () => void;
  theme: "light" | "dark";
  onToggleTheme: () => void;
  lang: Language;
  onToggleLang: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  capabilities,
  onReset,
  theme,
  onToggleTheme,
  lang,
  onToggleLang,
}) => {
  const t = translations[lang];

  return (
    <header className="sticky top-0 z-40 w-full border-b border-zinc-200 dark:border-zinc-800 bg-white/95 dark:bg-black/95 backdrop-blur-sm transition-colors duration-200">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        {/* Left: Brand with Tall Serif typography */}
        <div className="flex items-center space-x-3">
          <div className="w-8 h-8 rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-100 dark:bg-black flex items-center justify-center p-1">
            <img src="/favicon.svg" alt="Logo" className="w-5 h-5" />
          </div>
          <div>
            <h1 className={`text-xl sm:text-2xl font-serif tracking-tight text-zinc-900 dark:text-white leading-none ${lang === 'bn' ? 'font-bangla' : ''}`}>
              {t.title}
            </h1>
            <p className="text-[11px] text-zinc-500 dark:text-zinc-400 font-sans mt-0.5 hidden sm:block">
              {t.subtitle}
            </p>
          </div>
        </div>

        {/* Right: Controls (Theme, Language, Reset) */}
        <div className="flex items-center space-x-2">
          {/* Language Toggle */}
          <button
            onClick={onToggleLang}
            title="Switch Language / ভাষা পরিবর্তন (Hotkey: Alt+L)"
            className="px-2.5 py-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 hover:bg-zinc-100 dark:hover:bg-zinc-900 text-xs font-medium text-zinc-700 dark:text-white flex items-center space-x-1.5 transition-smooth"
          >
            <Globe className="w-3.5 h-3.5 text-zinc-400" />
            <span className="font-semibold">{lang === "en" ? "বাংলা" : "EN"}</span>
          </button>

          {/* Theme Toggle */}
          <button
            onClick={onToggleTheme}
            title={theme === "dark" ? t.lightTheme : t.darkTheme}
            className="p-2 rounded-lg border border-zinc-200 dark:border-zinc-800 hover:bg-zinc-100 dark:hover:bg-zinc-900 text-zinc-700 dark:text-white transition-smooth"
          >
            {theme === "dark" ? (
              <Sun className="w-4 h-4 text-white" />
            ) : (
              <Moon className="w-4 h-4 text-zinc-700" />
            )}
          </button>

          {/* Reset */}
          <button
            onClick={onReset}
            title={t.resetWorkbench}
            className="px-3 py-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 hover:bg-zinc-100 dark:hover:bg-zinc-900 text-xs font-medium text-zinc-700 dark:text-white flex items-center space-x-1.5 transition-smooth"
          >
            <RotateCcw className="w-3.5 h-3.5 text-zinc-400" />
            <span className="hidden md:inline">{t.resetWorkbench}</span>
          </button>
        </div>
      </div>
    </header>
  );
};

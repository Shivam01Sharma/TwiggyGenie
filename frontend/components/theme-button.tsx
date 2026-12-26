"use client";

import { Icon } from "./icons";

export function switchTheme() {
  const root = document.documentElement;
  const dark = getComputedStyle(root).colorScheme.includes("light dark")
    ? window.matchMedia("(prefers-color-scheme: dark)").matches
    : root.dataset.theme === "dark";
  root.dataset.theme = dark ? "light" : "dark";
  document.cookie = `theme=${root.dataset.theme}; path=/; max-age=31536000; samesite=lax`;
}

export function ThemeButton({ className = "" }: { className?: string }) {
  return (
    <button
      type="button"
      className={`btn lively px-3 ${className}`}
      onClick={switchTheme}
      aria-label="Switch light or dark mode"
    >
      <Icon name="theme" />
    </button>
  );
}

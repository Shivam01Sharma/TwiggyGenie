"use client";

function switchTheme() {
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
      className={`btn px-3 ${className}`}
      onClick={switchTheme}
      aria-label="Switch light or dark mode"
    >
      <svg viewBox="0 0 24 24" className="size-6" aria-hidden="true">
        <circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" strokeWidth="2" />
        <path d="M12 4a8 8 0 0 1 0 16Z" fill="currentColor" />
      </svg>
    </button>
  );
}

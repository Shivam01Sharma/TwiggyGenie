"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "./bits";

const LINKS = [
  ["/", "Chat"],
  ["/orders", "Orders"],
  ["/profile", "Profile"],
  ["/connect", "Connect"],
];

function switchTheme() {
  const root = document.documentElement;
  const dark = getComputedStyle(root).colorScheme.includes("light dark")
    ? window.matchMedia("(prefers-color-scheme: dark)").matches
    : root.dataset.theme === "dark";
  root.dataset.theme = dark ? "light" : "dark";
  document.cookie = `theme=${root.dataset.theme}; path=/; max-age=31536000; samesite=lax`;
}

export function Header() {
  const path = usePathname();
  return (
    <header className="flex flex-wrap items-center justify-between gap-x-4 border-b border-line px-4 py-2 sm:px-8">
      <Link href="/" className="rounded-lg">
        <Logo />
      </Link>
      <button
        className="btn px-3 sm:order-last"
        onClick={switchTheme}
        aria-label="Switch light or dark mode"
      >
        <svg viewBox="0 0 24 24" className="size-6" aria-hidden="true">
          <circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" strokeWidth="2" />
          <path d="M12 4a8 8 0 0 1 0 16Z" fill="currentColor" />
        </svg>
      </button>
      <nav aria-label="Main" className="flex w-full gap-1 sm:ml-auto sm:w-auto">
        {LINKS.map(([href, label]) => (
          <Link
            key={href}
            href={href}
            aria-current={path === href ? "page" : undefined}
            className="flex min-h-11 grow items-center justify-center rounded-xl px-3 text-soft hover:text-ink aria-[current]:bg-leaf-soft aria-[current]:font-semibold aria-[current]:text-ink"
          >
            {label}
          </Link>
        ))}
      </nav>
    </header>
  );
}

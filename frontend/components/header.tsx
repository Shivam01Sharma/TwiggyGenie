"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "./bits";
import { ThemeButton } from "./theme-button";

const LINKS = [
  ["/", "Home"],
  ["/explore", "Explore"],
  ["/genie", "Genie"],
  ["/deals", "Deals"],
  ["/group", "Together"],
  ["/orders", "Orders"],
  ["/profile", "Profile"],
  ["/connect", "Connect"],
];

export function Header() {
  const path = usePathname();
  return (
    <header className="sticky top-0 z-20 flex shrink-0 items-center gap-1 border-b border-line bg-card px-3 py-2 sm:px-8">
      <Link href="/" className="mr-auto rounded-lg">
        <Logo compact />
      </Link>
      <nav aria-label="Main" className="flex sm:gap-1">
        {LINKS.map(([href, label]) => (
          <Link
            key={href}
            href={href}
            aria-current={path === href || path.startsWith(`${href}/`) ? "page" : undefined}
            // A small screen has no room for a fifth link. There it is on the chat and orders pages.
            data-wide={href === "/group" ? "" : undefined}
            className="flex min-h-11 max-md:data-wide:hidden items-center rounded-xl px-2.5 font-semibold text-ink hover:text-leaf aria-[current]:bg-leaf-soft aria-[current]:text-leaf sm:px-3"
          >
            {label}
          </Link>
        ))}
      </nav>
      {/* On a phone it is on the profile page. */}
      <ThemeButton className="hidden sm:inline-flex" />
    </header>
  );
}

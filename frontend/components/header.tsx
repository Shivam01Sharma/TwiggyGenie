"use client";

import Link from "next/link";
import { Logo } from "./bits";
import { CartButton, CartSheet } from "./cart-button";
import { TopMenu } from "./menu";
import { ThemeButton } from "./theme-button";

export function Header() {
  return (
    <>
      <header className="sticky top-0 z-20 shrink-0 border-b border-line bg-card pt-[env(safe-area-inset-top)]">
        <div className="wrap flex min-h-16 items-center gap-2">
          <Link href="/" className="rounded-lg">
            <Logo compact />
          </Link>
          <TopMenu />
          {/* Search and a bell will stand here, in front of the others. */}
          <div className="flex items-center gap-1 max-md:ml-auto">
            <CartButton />
            <ThemeButton />
          </div>
        </div>
      </header>
      <CartSheet />
    </>
  );
}

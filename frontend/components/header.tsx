"use client";

import Link from "next/link";
import type { Me } from "@/lib/types";
import { Logo } from "./bits";
import { CartButton, CartSheet } from "./cart-button";
import { TopMenu } from "./menu";
import { ProfileMenu } from "./profile-menu";

export function Header({ me }: { me: Me }) {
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
            <ProfileMenu name={me.profile.name} account={me.email} />
          </div>
        </div>
      </header>
      <CartSheet />
    </>
  );
}

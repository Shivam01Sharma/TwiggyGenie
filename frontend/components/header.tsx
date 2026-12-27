"use client";

import Link from "next/link";
import type { Me } from "@/lib/types";
import { Logo } from "./bits";
import { CartButton, CartSheet } from "./cart-button";
import { TopMenu } from "./menu";
import { Bell } from "./notifications";
import { ProfileMenu } from "./profile-menu";
import { SearchButton, SearchDialog } from "./search";

export function Header({ me }: { me: Me }) {
  return (
    <>
      <header className="sticky top-0 z-20 shrink-0 border-b border-line bg-card pt-[env(safe-area-inset-top)]">
        <div className="wrap flex min-h-16 items-center gap-2 md:grid md:grid-cols-[1fr_auto_1fr]">
          <Link href="/" className="justify-self-start rounded-lg">
            <Logo compact />
          </Link>
          <TopMenu />
          <div className="flex items-center gap-0.5 justify-self-end max-md:ml-auto lg:gap-1">
            <SearchButton />
            <Bell />
            <CartButton />
            <ProfileMenu name={me.profile.name} account={me.email} />
          </div>
        </div>
      </header>
      <CartSheet />
      <SearchDialog />
    </>
  );
}

"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { logOut } from "@/lib/session";
import { Icon } from "./icons";
import { switchTheme } from "./theme-button";

const ROW =
  "lively flex min-h-12 w-full items-center gap-3 rounded-xl px-3 text-left font-semibold hover:bg-well";

/** The browser's own popover: Escape and a click outside close it, and the focus goes back. */
export function ProfileMenu({ name, account }: { name: string | null; account: string | null }) {
  const menu = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const close = () => menu.current?.hidePopover();
  return (
    <>
      <button
        type="button"
        popoverTarget="profile-menu"
        aria-expanded={open}
        aria-label="Profile menu"
        className="lively grid size-11 place-items-center rounded-full border border-line bg-well hover:text-leaf aria-expanded:border-leaf aria-expanded:text-leaf"
      >
        <Icon name="person" />
      </button>
      <div
        ref={menu}
        id="profile-menu"
        popover="auto"
        onToggle={(e) => setOpen(e.newState === "open")}
        className="profile-menu w-72 max-w-[calc(100%-2rem)] rounded-2xl border border-line bg-card p-2 text-ink shadow-lg"
      >
        <p className="border-b border-line px-3 pt-1 pb-2.5 leading-snug wrap-anywhere">
          {name && <span className="block font-semibold">{name}</span>}
          <span className="block text-base text-soft">
            {account ?? "Guest visit. Log in to order: your cart comes with you."}
          </span>
        </p>
        <ul className="pt-1.5">
          {!account && (
            <li>
              <Link className={ROW} href="/login" onClick={close}>
                <Icon name="lock" /> Log in or sign up
              </Link>
            </li>
          )}
          <li>
            <Link className={ROW} href="/profile" onClick={close}>
              <Icon name="person" /> Profile
            </Link>
          </li>
          <li>
            <Link className={ROW} href="/favourites" onClick={close}>
              <Icon name="heart" /> Favourites
            </Link>
          </li>
          <li>
            <Link className={ROW} href="/help" onClick={close}>
              <Icon name="help" /> Help
            </Link>
          </li>
          {/* The bar at the bottom of a phone has no room for it. */}
          <li className="md:hidden">
            <Link className={ROW} href="/group" onClick={close}>
              <Icon name="together" /> Together
            </Link>
          </li>
          <li>
            <button type="button" className={ROW} onClick={switchTheme}>
              <Icon name="theme" /> Theme
              <span className="ml-auto text-base font-normal text-soft">light or dark</span>
            </button>
          </li>
          <li>
            <button type="button" className={ROW} onClick={logOut}>
              <Icon name="leave" /> Log out
            </button>
          </li>
        </ul>
      </div>
    </>
  );
}

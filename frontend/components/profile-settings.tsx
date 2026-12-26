"use client";

import { request, restartAt } from "@/lib/api";
import type { Me } from "@/lib/types";
import { useGenie } from "./genie-provider";
import { ProfileForm } from "./profile-form";
import { NewCode } from "./recovery";
import { ThemeButton } from "./theme-button";

export function ProfileSettings({ me }: { me: Me }) {
  const { invalidatePreview } = useGenie();
  async function logout() {
    await request("/api/session/logout", { method: "POST" }).catch(() => null);
    sessionStorage.clear();
    restartAt("/login");
  }
  return (
    <>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-4xl">Your profile</h1>
          <p className="wrap-anywhere text-soft">
            {me.is_guest
              ? "Guest visit. Logging out ends it, and its orders cannot be opened again."
              : me.email}
          </p>
        </div>
        <span className="flex gap-2">
          <ThemeButton className="border-line bg-card sm:hidden" />
          <button className="btn btn-quiet" onClick={logout}>
            Log out
          </button>
        </span>
      </header>
      <ProfileForm me={me} onSaved={invalidatePreview} />
      {me.email && <NewCode />}
    </>
  );
}

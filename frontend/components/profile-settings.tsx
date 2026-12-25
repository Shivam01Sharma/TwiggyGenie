"use client";

import { request, restartAt } from "@/lib/api";
import type { Me } from "@/lib/types";
import { useGenie } from "./genie-provider";
import { ProfileForm } from "./profile-form";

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
          <p className="break-all text-soft">{me.email}</p>
        </div>
        <button className="btn btn-quiet" onClick={logout}>
          Log out
        </button>
      </header>
      <ProfileForm me={me} onSaved={invalidatePreview} />
    </>
  );
}

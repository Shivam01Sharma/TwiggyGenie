"use client";

import type { Me } from "@/lib/types";
import { useGenie } from "./genie-provider";
import { ProfileForm } from "./profile-form";
import { NewCode } from "./recovery";

export function ProfileSettings({ me }: { me: Me }) {
  const { invalidatePreview } = useGenie();
  return (
    <>
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="title">Your profile</h1>
          <p className="wrap-anywhere text-soft">
            {me.is_guest
              ? "Guest visit. Logging out ends it, and its orders cannot be opened again."
              : me.email}
          </p>
        </div>
      </header>
      <ProfileForm me={me} onSaved={invalidatePreview} />
      {me.email && <NewCode />}
    </>
  );
}

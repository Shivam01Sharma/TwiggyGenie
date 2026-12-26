"use client";

import type { Me } from "@/lib/types";
import { useGenie } from "./genie-provider";
import { ProfileForm } from "./profile-form";
import { NewCode } from "./recovery";

export function ProfileSettings({ me }: { me: Me }) {
  const { invalidatePreview } = useGenie();
  return (
    <>
      <ProfileForm me={me} onSaved={invalidatePreview} />
      {me.email && <NewCode />}
    </>
  );
}

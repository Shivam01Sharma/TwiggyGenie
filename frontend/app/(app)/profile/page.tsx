import type { Metadata } from "next";
import { ProfileSettings } from "@/components/profile-settings";
import { requireReady } from "@/lib/server";

export const metadata: Metadata = { title: "Profile" };

export default async function ProfilePage() {
  const me = await requireReady();
  return (
    <main className="w-full grow px-4 py-8 sm:px-8">
      <div className="mx-auto grid max-w-2xl gap-8">
        <ProfileSettings me={me} />
      </div>
    </main>
  );
}

import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { ProfileSettings } from "@/components/profile-settings";
import { getMe } from "@/lib/server";

export const metadata: Metadata = { title: "Profile" };

export default async function ProfilePage() {
  const me = await getMe();
  if (!me) redirect("/login");
  return (
    <main className="min-h-0 grow overflow-y-auto px-4 py-8 sm:px-8">
      <div className="mx-auto grid max-w-2xl gap-8">
        <ProfileSettings me={me} />
      </div>
    </main>
  );
}

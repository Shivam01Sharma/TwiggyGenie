import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Art } from "@/components/art/art";
import { GroupStart, PastGroups } from "@/components/group-start";
import { getMine, requireMe } from "@/lib/server";
import type { GroupSummary } from "@/lib/types";

export const metadata: Metadata = { title: "Order together" };

export default async function StartGroup() {
  const me = await requireMe();
  const groups = (await getMine<GroupSummary[]>("groups")) ?? [];
  const open = groups.find((g) => g.status === "open");
  if (open) redirect(`/group/${open.id}`);
  return (
    <main className="relative min-h-0 grow overflow-y-auto px-4 py-8 sm:px-8">
      <div className="mx-auto grid max-w-5xl grid-cols-[minmax(0,1fr)] gap-6">
        <header className="grid gap-2">
          <Art name="tickets" className="w-32" />
          <h1 className="text-4xl">Order together</h1>
          <p className="max-w-prose text-soft">
            Choose a restaurant and send the link. Friends add their own dishes without an account.
            Every dish is checked against their allergies and yours, and only you can order.
          </p>
        </header>
        <GroupStart name={me.profile.name} />
        <PastGroups groups={groups} />
      </div>
    </main>
  );
}

import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { GroupStart, PastGroups } from "@/components/group-start";
import { PageHead } from "@/components/page";
import { getMine, requireReady } from "@/lib/server";
import type { GroupSummary } from "@/lib/types";

export const metadata: Metadata = { title: "Order together" };

export default async function StartGroup() {
  const me = await requireReady();
  const groups = (await getMine<GroupSummary[]>("groups")) ?? [];
  const open = groups.find((g) => g.status === "open");
  if (open) redirect(`/group/${open.id}`);
  return (
    <main className="wrap page relative">
      <PageHead
        art="tickets"
        title="Order together"
        intro="Choose a restaurant and send the link. Friends add their own dishes without an account.
          Every dish is checked against their allergies and yours, and only you can order."
      />
      <GroupStart name={me.profile.name} />
      <PastGroups groups={groups} />
    </main>
  );
}

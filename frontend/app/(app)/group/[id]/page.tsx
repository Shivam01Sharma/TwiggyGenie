import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { HostRoom } from "@/components/group-host";
import { getMine, requireReady } from "@/lib/server";
import type { Group } from "@/lib/types";

export const metadata: Metadata = { title: "Group order" };

export default async function HostGroup({ params }: PageProps<"/group/[id]">) {
  await requireReady();
  const { id } = await params;
  const group = await getMine<Group>(`groups/${encodeURIComponent(id)}`);
  if (!group) notFound();
  return (
    <main className="wrap page relative">
      <HostRoom key={group.id} first={group} />
    </main>
  );
}

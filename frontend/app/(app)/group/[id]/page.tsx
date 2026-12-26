import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { HostRoom } from "@/components/group-host";
import { getMine, requireMe } from "@/lib/server";
import type { Group } from "@/lib/types";

export const metadata: Metadata = { title: "Group order" };

export default async function HostGroup({ params }: PageProps<"/group/[id]">) {
  await requireMe();
  const { id } = await params;
  const group = await getMine<Group>(`groups/${encodeURIComponent(id)}`);
  if (!group) notFound();
  return (
    <main className="relative min-h-0 grow overflow-y-auto px-4 py-8 sm:px-8">
      <HostRoom key={group.id} first={group} />
    </main>
  );
}

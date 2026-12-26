import type { Metadata } from "next";
import { Chat } from "@/components/chat";
import { requireReady } from "@/lib/server";

export const metadata: Metadata = { title: "Genie" };

export default async function GeniePage() {
  const me = await requireReady();
  return <Chat name={me.profile.name} />;
}

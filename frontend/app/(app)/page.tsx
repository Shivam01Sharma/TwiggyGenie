import { Chat } from "@/components/chat";
import { getMe } from "@/lib/server";

export default async function Home() {
  return <Chat name={(await getMe())?.profile.name ?? null} />;
}

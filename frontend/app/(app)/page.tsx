import { Chat } from "@/components/chat";
import { Landing } from "@/components/landing";
import { getMe } from "@/lib/server";

export default async function Home() {
  const me = await getMe();
  return me ? <Chat name={me.profile.name} /> : <Landing />;
}

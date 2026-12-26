import { Suspense } from "react";
import { AskGenie, HomeIdeas, UnderWay } from "@/components/home";
import { Landing } from "@/components/landing";
import { CardSkeletons } from "@/components/page";
import { getMe, getMine, requireReady } from "@/lib/server";
import type { Suggestions } from "@/lib/types";

export default async function Home() {
  if (!(await getMe())) return <Landing />;
  const { profile } = await requireReady();
  return (
    <main className="wrap page">
      <AskGenie name={profile.name} />
      <UnderWay />
      <Suspense fallback={<CardSkeletons label="Looking for ideas…" />}>
        <Ideas />
      </Suspense>
    </main>
  );
}

/** Fetched here and not in the browser, so that Back finds the page as tall as it was. */
async function Ideas() {
  // An extra, as in the chat: without an answer the page goes on without it.
  const found = await getMine<Suggestions>("suggestions").catch(() => null);
  return found && <HomeIdeas found={found} />;
}

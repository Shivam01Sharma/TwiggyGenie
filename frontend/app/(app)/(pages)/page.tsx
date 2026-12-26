import Link from "next/link";
import { Suspense } from "react";
import { Art } from "@/components/art/art";
import { AskGenie, HomeIdeas, UnderWay } from "@/components/home";
import { Landing } from "@/components/landing";
import { CardSkeletons } from "@/components/page";
import { getMe, getMine, requireReady } from "@/lib/server";
import type { Suggestions } from "@/lib/types";

const PLACES = [
  ["/explore", "street", "Explore", "Every restaurant and dish in your city"],
  ["/deals", "ticket", "Deals", "The lowest prices of the menus"],
  ["/group", "tickets", "Together", "One order with your friends"],
];

export default async function Home() {
  if (!(await getMe())) return <Landing />;
  const { profile } = await requireReady();
  return (
    <main className="wrap page">
      <AskGenie name={profile.name} />
      <UnderWay />
      <ul className="grid gap-4 sm:grid-cols-3">
        {PLACES.map(([href, art, title, text]) => (
          <li key={href} className="reveal">
            <Link href={href} className="card dish flex h-full items-center gap-4 sm:max-lg:flex-col sm:max-lg:items-start sm:max-lg:gap-2 hover:border-leaf">
              <span className="dish-pic shrink-0">
                <Art name={art} className="w-20" />
              </span>
              <span>
                <span className="heading block">{title}</span>
                <span className="text-soft">{text}</span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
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

"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { call } from "@/lib/api";
import { exploreHref } from "@/lib/explore";
import { rupees } from "@/lib/format";
import { ANSWERS, find, PAGES } from "@/lib/help";
import type { ExploreDishes, ExploreRestaurants } from "@/lib/types";
import { Icon, type IconName } from "./icons";

const DIALOG = "search-dialog";
const WAIT_MS = 220;
const MOST = 5;

type Hit = { href: string; title: string; note?: string };
type Food = { query: string; restaurants: Hit[]; dishes: Hit[]; failed?: boolean };

export function openSearch() {
  const dialog = document.getElementById(DIALOG) as HTMLDialogElement | null;
  if (!dialog || dialog.open) return;
  dialog.showModal();
  dialog.querySelector("input")?.select();
}

export function SearchButton() {
  return (
    <button
      type="button"
      className="lively grid size-11 place-items-center rounded-full hover:text-leaf"
      aria-label="Search"
      aria-keyshortcuts="Control+K"
      title="Search (Ctrl+K)"
      onClick={openSearch}
    >
      <Icon name="search" className="size-6.5" />
    </button>
  );
}

async function searchFood(query: string): Promise<Food> {
  const q = encodeURIComponent(query);
  const [places, food] = await Promise.all([
    call<ExploreRestaurants>(`explore/restaurants?query=${q}`),
    call<ExploreDishes>(`explore/dishes?query=${q}&limit=${MOST}`),
  ]);
  return {
    query,
    restaurants: places.restaurants.slice(0, MOST).map((r) => ({
      href: `/restaurant/${r.id}`,
      title: r.name,
      note: r.is_open ? r.cuisine : `${r.cuisine}, closed now`,
    })),
    dishes: food.dishes.map((d) => ({
      href: `/restaurant/${d.restaurant.id}?q=${encodeURIComponent(d.name)}`,
      title: d.name,
      note: [
        rupees(d.price),
        d.restaurant.name,
        !d.restaurant.is_open ? "closed now" : !d.safe_for_you && "not safe for you",
      ]
        .filter(Boolean)
        .join(", "),
    })),
  };
}

/** One search for food, pages and help. Ctrl+K or Cmd+K opens it on every page. */
export function SearchDialog() {
  const dialog = useRef<HTMLDialogElement>(null);
  const router = useRouter();
  const path = usePathname();
  const [text, setText] = useState("");
  const [food, setFood] = useState<Food | null>(null);
  const query = text.trim();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== "k") return;
      e.preventDefault();
      // Never over another question that waits for an answer.
      if (dialog.current?.open) dialog.current.close();
      else if (!document.querySelector("dialog[open]")) openSearch();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => dialog.current?.close(), [path]);
  useEffect(() => {
    if (query.length < 2) return;
    let old = false;
    const timer = setTimeout(() => {
      searchFood(query).then(
        (found) => !old && setFood(found),
        () => !old && setFood({ query, restaurants: [], dishes: [], failed: true }),
      );
    }, WAIT_MS);
    return () => {
      old = true;
      clearTimeout(timer);
    };
  }, [query]);

  const ready = query.length >= 2 ? food : null;
  const waiting = query.length >= 2 && food?.query !== query;
  const pages = find(PAGES, query).slice(0, MOST);
  const answers = find(ANSWERS, query)
    .slice(0, MOST)
    .map(({ id, title }) => ({ title, href: `/help?topic=${id}` }));
  const groups: [title: string, icon: IconName, hits: Hit[]][] = [
    ["Restaurants", "home", ready?.restaurants ?? []],
    ["Dishes", "genie", ready?.dishes ?? []],
    ["Pages", "explore", query ? pages : PAGES.slice(1, 6)],
    ["Help", "help", answers],
  ];
  const close = () => dialog.current?.close();
  const nothing = Boolean(query) && !waiting && groups.every(([, , hits]) => !hits.length);

  /** The arrow keys walk through the results, and back up into the box. */
  function walk(e: React.KeyboardEvent) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const stops = [...dialog.current!.querySelectorAll<HTMLElement>("input, a")];
    const at = stops.indexOf(document.activeElement as HTMLElement);
    e.preventDefault();
    stops[Math.min(Math.max(at + (e.key === "ArrowDown" ? 1 : -1), 0), stops.length - 1)]?.focus();
  }
  return (
    <dialog
      ref={dialog}
      id={DIALOG}
      aria-label="Search"
      className="ask mx-auto mt-[max(1rem,8dvh)] max-h-[80dvh] w-[min(38rem,calc(100%-2rem))] overflow-hidden rounded-3xl bg-card text-ink"
      onClick={(e) => e.target === e.currentTarget && close()}
      onKeyDown={walk}
    >
      <div className="grid max-h-[80dvh] grid-rows-[auto_minmax(0,1fr)]">
        <form
          role="search"
          className="flex items-center gap-2 border-b border-line p-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (!query) return;
            const first = waiting ? null : groups.flatMap(([, , hits]) => hits)[0];
            router.push(first?.href ?? exploreHref({ q: query }));
            close();
          }}
        >
          <input
            type="search"
            className="field"
            aria-label="Search restaurants, dishes, pages and help"
            placeholder="Restaurants, dishes, pages, help"
            value={text}
            maxLength={100}
            autoComplete="off"
            enterKeyHint="search"
            autoFocus
            onChange={(e) => setText(e.target.value)}
          />
          <button type="button" className="btn btn-quiet min-h-12 px-3" onClick={close}>
            Close
          </button>
        </form>
        <div className="overflow-y-auto overscroll-contain p-3">
          <p role="status" className={waiting || nothing || ready?.failed ? "px-2 py-1" : "sr-only"}>
            {waiting
              ? "Searching…"
              : ready?.failed
                ? "The food search did not answer. Try again."
                : nothing
                  ? `Nothing found for “${query}”.`
                  : ""}
          </p>
          {groups.map(
            ([title, icon, hits]) =>
              hits.length > 0 && (
                <section key={title} aria-label={title} className="pb-2">
                  <h2 className="px-2 text-lg">{title}</h2>
                  <ul>
                    {hits.map((hit, i) => (
                      <li key={hit.href + i}>
                        <Link
                          className="flex min-h-12 items-center gap-3 rounded-xl px-2 py-1 leading-snug hover:bg-well"
                          href={hit.href}
                          onClick={close}
                        >
                          <Icon name={icon} className="size-5 text-soft" />
                          <span className="min-w-0 wrap-anywhere">
                            <span className="block font-semibold">{hit.title}</span>
                            {hit.note && <span className="block text-base text-soft">{hit.note}</span>}
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              ),
          )}
          {ready && ready.restaurants.length + ready.dishes.length > 0 && (
            <Link
              className="btn btn-quiet w-full"
              href={exploreHref({ q: ready.query })}
              onClick={close}
            >
              See all food for “{ready.query}”
            </Link>
          )}
        </div>
      </div>
    </dialog>
  );
}

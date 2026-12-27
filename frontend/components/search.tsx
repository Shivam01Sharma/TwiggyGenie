"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { call } from "@/lib/api";
import { exploreHref } from "@/lib/explore";
import { day, rupees, STATUS } from "@/lib/format";
import { ANSWERS, find, PAGES, TASKS, touches } from "@/lib/help";
import type { ExploreDishes, ExploreRestaurants, Favourites, Order } from "@/lib/types";
import { DishArt } from "./art/art";
import { useAskGenie } from "./ask-about";
import { Icon, type IconName } from "./icons";

const DIALOG = "search-dialog";
const WAIT_MS = 220;
const MOST = 5;

/** `food` is what its picture shows: a dish, or only a cuisine. */
type Hit = { href: string; title: string; note?: string; food?: [dish: string, cuisine: string] };
type Known = Hit & { words: string };
type Food = {
  query: string;
  restaurants: Hit[];
  dishes: Hit[];
  cuisines: string[];
  failed?: boolean;
};
type Mine = { orders: Known[]; favourites: Known[] };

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
  // The server drops filler words. For "my order" that leaves nothing, and it lists all food.
  const meant = [query, ...Object.values(food.searched_as)].join(" ");
  const about = (r: { id: string; name: string; cuisine: string }, dish = "") =>
    touches(`${dish} ${r.name} ${r.cuisine} ${r.id}`, meant);
  if (!food.dishes.some((d) => about(d.restaurant, d.name))) food.dishes = [];
  if (!food.dishes.length && !places.restaurants.some((r) => about(r))) places.restaurants = [];
  return {
    query,
    restaurants: places.restaurants.slice(0, MOST).map((r) => ({
      href: `/restaurant/${r.id}`,
      title: r.name,
      note: r.is_open ? r.cuisine : `${r.cuisine}, closed now`,
      food: ["", r.cuisine],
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
      food: [d.name, d.restaurant.cuisine],
    })),
    cuisines: places.available_cuisines,
  };
}

/** The user's own things. What does not answer is left out, and the rest still works. */
async function loadMine(): Promise<Mine> {
  const [orders, hearts] = await Promise.all([
    call<Order[]>("orders?limit=50").catch(() => []),
    call<Favourites>("favourites").catch(() => null),
  ]);
  return {
    orders: orders.map((o) => ({
      href: "/orders",
      title: o.items.map((i) => `${i.quantity} × ${i.name}`).join(", "),
      note: `${o.restaurant_name}, ${rupees(o.total)}, ${day(o.placed_at)}, ${STATUS[o.status].toLowerCase()}`,
      words: `${o.restaurant_name} ${STATUS[o.status]} order orders my ${o.id}`,
    })),
    favourites: [
      ...(hearts?.dishes ?? []).map((d) => ({
        href: `/restaurant/${d.restaurant.id}?q=${encodeURIComponent(d.name)}`,
        title: d.name,
        note: `${rupees(d.price)}, ${d.restaurant.name}`,
        words: `${d.restaurant.name} favourite favourites favorite saved heart`,
        food: [d.name, d.restaurant.cuisine] as [string, string],
      })),
      ...(hearts?.restaurants ?? []).map((r) => ({
        href: `/restaurant/${r.id}`,
        title: r.name,
        note: r.cuisine,
        words: `${r.cuisine} favourite favourites favorite saved heart`,
        food: ["", r.cuisine] as [string, string],
      })),
    ],
  };
}

/** One search for everything: food, own orders and favourites, pages and help. Ctrl+K or Cmd+K opens it on every page. */
export function SearchDialog() {
  const dialog = useRef<HTMLDialogElement>(null);
  const router = useRouter();
  const path = usePathname();
  const [text, setText] = useState("");
  const [food, setFood] = useState<Food | null>(null);
  const [mine, setMine] = useState<Mine>({ orders: [], favourites: [] });
  const loadedAt = useRef(0);
  const ask = useAskGenie();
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
        () => !old && setFood({ query, restaurants: [], dishes: [], cuisines: [], failed: true }),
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
  const cuisines = find(
    (ready?.cuisines ?? []).map((name) => ({ title: name, words: "food cuisine" })),
    query,
  ).map(
    ({ title }): Hit => ({ href: exploreHref({ cuisine: title }), title, food: ["", title] }),
  );
  type Group = [title: string, icon: IconName, hits: Hit[]];
  const places: Group = ["Restaurants", "home", ready?.restaurants ?? []];
  const dishes: Group = ["Dishes", "genie", ready?.dishes ?? []];
  // Restaurants also match by what they sell. A place goes first only if no dish has that name.
  const called = (hits: Hit[]) => find(hits.map((h) => ({ ...h, words: "" })), query).length > 0;
  const named = called(places[2]) && !called(dishes[2]);
  const groups: Group[] = [
    ["Cuisines", "explore", cuisines],
    ...(named ? [places, dishes] : [dishes, places]),
    ["Your orders", "orders", find(mine.orders, query).slice(0, 3)],
    ["Your favourites", "heart", find(mine.favourites, query).slice(0, 3)],
    ["Things to do", "genie", query ? find(TASKS, query).slice(0, MOST) : TASKS.slice(0, 4)],
    ["Pages", "explore", query ? pages : PAGES.slice(1, 6)],
    ["Help", "help", answers],
  ];
  const close = () => dialog.current?.close();
  const nothing = Boolean(query) && !waiting && groups.every(([, , hits]) => !hits.length);

  /** The arrow keys walk through the results, and back up into the box. */
  function walk(e: React.KeyboardEvent) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const stops = [...dialog.current!.querySelectorAll<HTMLElement>("input, a, button.btn-saffron")];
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
            aria-label="Search dishes, restaurants, orders, pages and help"
            placeholder="Search anything"
            value={text}
            maxLength={100}
            autoComplete="off"
            enterKeyHint="search"
            autoFocus
            // Fresh every time the search is opened: an order may be new.
            onFocus={() => {
              if (Date.now() - loadedAt.current < 10_000) return;
              loadedAt.current = Date.now();
              void loadMine().then(setMine);
            }}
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
                  ? `Nothing in your city for “${query}”. Genie can suggest something close.`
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
                          {hit.food ? (
                            <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-well">
                              <DishArt dish={hit.food[0]} cuisine={hit.food[1]} className="w-9" />
                            </span>
                          ) : (
                            <span className="grid size-10 shrink-0 place-items-center">
                              <Icon name={icon} className="size-5 text-soft" />
                            </span>
                          )}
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
          {query && (
            <button
              type="button"
              className="btn btn-saffron mt-2 w-full wrap-anywhere"
              onClick={() => {
                ask(query);
                close();
                router.push("/genie");
              }}
            >
              <Icon name="genie" />
              Ask Genie “{query}”
            </button>
          )}
        </div>
      </div>
    </dialog>
  );
}

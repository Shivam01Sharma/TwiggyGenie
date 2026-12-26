"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useOptimistic, useRef, useTransition } from "react";
import { activeFilters, exploreHref, type FilterKey, type Filters } from "@/lib/explore";
import { DishArt } from "./art/art";
import { ActiveFilters, Choice, FilterBox, Toggle } from "./filters";

const TYPING_MS = 250;
const NOTHING = { q: "", cuisine: "", veg: "", open: "", price: "", rating: "", time: "", spice: "" } as const;

/**
 * Search, tabs and filters around a list that the server draws. Everything is in the address, so
 * Back and a shared link show the same list. The controls answer at once, before the list does.
 */
export function ExploreShell({
  filters,
  counts,
  cuisines,
  children,
}: {
  filters: Filters;
  counts: { restaurants: number; dishes: number };
  cuisines: string[];
  children: React.ReactNode;
}) {
  const router = useRouter();
  const [loading, startLoading] = useTransition();
  const [now, setNow] = useOptimistic(filters);
  const field = useRef<HTMLInputElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const sent = useRef(filters.q); // the search that was asked for last

  // Back, a link or a cleared chip changes the search too. Never overwrite what is being typed.
  useEffect(() => {
    if (filters.q === sent.current) return;
    sent.current = filters.q;
    if (field.current && !timer.current) field.current.value = filters.q;
  }, [filters.q]);
  useEffect(() => () => clearTimeout(timer.current), []);

  function go(change: Partial<Filters>, typing = false) {
    clearTimeout(timer.current);
    timer.current = undefined;
    const q = change.q ?? field.current?.value.trim() ?? now.q;
    const next = { ...now, ...change, q };
    if (change.q === "" && field.current) field.current.value = "";
    sent.current = q;
    startLoading(() => {
      setNow(next);
      // One step back leaves the search as a whole, not letter by letter.
      const move = typing && now.q ? router.replace : router.push;
      move(exploreHref(next), { scroll: false });
    });
  }
  function onType() {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => go({ q: field.current!.value.trim() }, true), TYPING_MS);
  }

  const active = activeFilters(now);
  const folded = active.filter(({ key }) => key !== "q" && key !== "cuisine").length;
  const tabs = [
    { tab: "", label: "Restaurants", total: counts.restaurants },
    { tab: "dishes", label: "Dishes", total: counts.dishes },
  ] as const;
  return (
    <>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
        <form
          action="/explore"
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            go({}, true);
          }}
        >
          <label className="grid gap-1">
            <span className="font-semibold">Find a dish or a restaurant</span>
            <input
              ref={field}
              className="field"
              type="search"
              name="q"
              defaultValue={filters.q}
              maxLength={100}
              placeholder="For example biryani"
              autoComplete="off"
              enterKeyHint="search"
              onChange={onType}
            />
          </label>
        </form>
        <div
          role="group"
          aria-label="Cuisines"
          className="strip -mx-4 flex gap-1 overflow-x-auto px-4 py-1 sm:mx-0 sm:flex-wrap sm:gap-2 sm:px-0"
        >
          {["", ...cuisines].map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={now.cuisine === name}
              className="dish group grid w-22 shrink-0 justify-items-center gap-1 rounded-2xl py-2 text-center text-base leading-tight aria-pressed:bg-leaf-soft aria-pressed:font-semibold aria-pressed:text-leaf"
              onClick={() => go({ cuisine: name })}
            >
              <span className="dish-pic grid size-16 place-items-center rounded-full border border-line bg-card group-aria-pressed:border-leaf">
                <DishArt dish="" cuisine={name} className="w-13" />
              </span>
              {name || "All"}
            </button>
          ))}
        </div>
        <FilterBox active={folded}>
          <Toggle on={now.veg === "1"} onChange={(on) => go({ veg: on ? "1" : "" })}>
            Veg only
          </Toggle>
          <Toggle on={now.open === "1"} onChange={(on) => go({ open: on ? "1" : "" })}>
            Open now
          </Toggle>
          {(["price", "rating", "time", "spice", "sort"] as const).map((key) => (
            <Choice key={key} of={key} value={now[key]} onChange={(value) => go({ [key]: value })} />
          ))}
        </FilterBox>
        <ActiveFilters
          list={active}
          onRemove={(key: FilterKey) => go({ [key]: "" })}
          onClear={() => go(NOTHING)}
        />
      </div>
      <nav id="lists" aria-label="Lists" className="border-b border-line">
        <ul className="flex">
          {tabs.map(({ tab, label, total }) => (
            <li key={label} className="grow sm:grow-0">
              <Link
                href={exploreHref({ ...now, tab })}
                scroll={false}
                aria-current={filters.tab === tab ? "page" : undefined}
                className="flex min-h-12 items-center justify-center gap-2 border-b-4 border-transparent px-4 pb-1 text-lg font-semibold text-soft hover:text-ink aria-[current]:border-leaf aria-[current]:text-leaf sm:px-6"
              >
                {label}
                <span className="rounded-full bg-well px-2 text-base tabular-nums">{total}</span>
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <div
        aria-busy={loading}
        className={`grid grid-cols-[minmax(0,1fr)] gap-6 transition-opacity ${loading ? "opacity-60" : ""}`}
      >
        {children}
      </div>
    </>
  );
}

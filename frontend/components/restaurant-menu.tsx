"use client";

import { useSearchParams } from "next/navigation";
import { useRef } from "react";
import { activeFilters, type Filters, readFilters } from "@/lib/explore";
import { count } from "@/lib/format";
import { groupMenu, narrow } from "@/lib/menu";
import type { Menu } from "@/lib/types";
import { Problem } from "./bits";
import { CategoryBar } from "./category-bar";
import { DishCard } from "./dish-card";
import { GRID } from "./dish-grid";
import { ActiveFilters, Choice, FilterBox, Toggle } from "./filters";
import { EmptyState } from "./page";
import { useAdd } from "./use-add";

/** The whole menu is here already, so search and filters answer without the server. */
export function RestaurantMenu({ menu, shut }: { menu: Menu; shut: string | null }) {
  const { restaurant, dishes } = menu;
  const params = useSearchParams();
  const asked = readFilters((key) => params.get(key) ?? undefined);
  // Those that make no sense inside one menu are not offered here.
  const filters: Filters = { ...asked, tab: "", cuisine: "", open: "" };
  const adder = useAdd();
  const field = useRef<HTMLInputElement>(null);

  /** In the address for a reload and a shared link. Back leaves the restaurant at once. */
  function change(next: Partial<Filters>) {
    const set = Object.entries({ ...filters, ...next }).filter(([, value]) => value);
    const query = new URLSearchParams(set).toString();
    window.history.replaceState(null, "", query ? `?${query}` : window.location.pathname);
    if (next.q === "" && field.current) field.current.value = "";
  }
  const shown = narrow(dishes, filters);
  const groups = groupMenu(shown, filters.sort);
  const active = activeFilters(filters);
  const clear = () =>
    change({ q: "", veg: "", price: "", rating: "", time: "", spice: "" });
  return (
    <section aria-labelledby="menu-title" className="grid grid-cols-[minmax(0,1fr)] gap-5">
      <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
        <h2 id="menu-title" className="heading">
          Menu
        </h2>
        <input
          ref={field}
          className="field max-w-xl"
          type="search"
          aria-label={`Search the menu of ${restaurant.name}`}
          placeholder="Search this menu"
          defaultValue={filters.q}
          maxLength={100}
          autoComplete="off"
          enterKeyHint="search"
          onChange={(e) => change({ q: e.target.value.trimStart() })}
        />
        <FilterBox active={active.filter(({ key }) => key !== "q").length}>
          <Toggle on={filters.veg === "1"} onChange={(on) => change({ veg: on ? "1" : "" })}>
            Veg only
          </Toggle>
          {(["price", "rating", "time", "spice", "sort"] as const).map((key) => (
            <Choice
              key={key}
              of={key}
              value={filters[key]}
              onChange={(value) => change({ [key]: value })}
            />
          ))}
        </FilterBox>
        <ActiveFilters list={active} onRemove={(key) => change({ [key]: "" })} onClear={clear} />
        <p role="status" className="text-soft">
          {active.length
            ? `${shown.length} of ${count(dishes.length, "dish", "dishes")}`
            : count(dishes.length, "dish", "dishes")}
        </p>
      </div>
      {groups.length ? (
        <>
          <CategoryBar groups={groups} />
          {groups.map(({ kind, id, dishes: list }) => (
            <section
              key={id}
              id={id}
              aria-labelledby={`${id}-title`}
              className="grid scroll-mt-20 grid-cols-[minmax(0,1fr)] gap-3 pb-4"
            >
              <h2 id={`${id}-title`} tabIndex={-1} className="text-2xl outline-none">
                {kind}
              </h2>
              <ul className={GRID}>
                {list.map((dish) => (
                  <li key={dish.id} className="reveal">
                    <DishCard
                      dish={{ ...dish, restaurant }}
                      adder={adder}
                      shut={shut}
                      heading="h3"
                    />
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </>
      ) : (
        <EmptyState art="plate" title="Nothing on this menu matches">
          <button className="btn btn-main" onClick={clear}>
            See the whole menu
          </button>
        </EmptyState>
      )}
      <Problem error={adder.error} />
      {adder.dialog}
    </section>
  );
}

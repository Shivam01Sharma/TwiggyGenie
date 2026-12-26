import type { Metadata } from "next";
import Form from "next/form";
import Link from "next/link";
import { DishArt } from "@/components/art/art";
import { Notices } from "@/components/bits";
import { DishCards } from "@/components/dish-cards";
import { EmptyState, PageHead } from "@/components/page";
import { foundDish } from "@/lib/found";
import { getMine, requireReady } from "@/lib/server";
import type { SearchResult } from "@/lib/types";

export const metadata: Metadata = { title: "Explore" };

const one = (value: string | string[] | undefined) =>
  (typeof value === "string" ? value : "").trim().slice(0, 100);

/** The search is in the address, so Back and a shared link show the same list. */
export default async function Explore({ searchParams }: PageProps<"/explore">) {
  await requireReady();
  const asked = await searchParams;
  const [q, cuisine] = [one(asked.q), one(asked.cuisine)];
  const search = new URLSearchParams({ limit: "12", ...(q && { query: q }), ...(cuisine && { cuisine }) });
  const found = await getMine<SearchResult>(`restaurants?${search}`);
  if (!found) throw new Error("GET /api/restaurants answered 404");
  const { restaurants, total_matches: total } = found;
  return (
    <main className="wrap page">
      <PageHead
        art="street"
        title={`Explore ${found.city}`}
        intro="Restaurants that are open now, with dishes that fit your diet and allergies."
      />
      <Form action="/explore" role="search" className="flex items-end gap-2">
        <label className="grid min-w-0 grow gap-1">
          <span className="font-semibold">Find a dish or a restaurant</span>
          <input
            key={q}
            className="field"
            type="search"
            name="q"
            defaultValue={q}
            maxLength={100}
            placeholder="For example biryani"
          />
        </label>
        {cuisine && <input type="hidden" name="cuisine" value={cuisine} />}
        <button className="btn btn-main min-h-12">Search</button>
      </Form>
      <nav aria-label="Cuisines">
        <ul className="flex flex-wrap gap-2">
          {["", ...found.available_cuisines].map((name) => (
            <li key={name}>
              <Link
                className="btn btn-quiet pl-2.5 aria-[current]:border-leaf aria-[current]:bg-leaf-soft aria-[current]:text-leaf"
                aria-current={name === cuisine ? "true" : undefined}
                href={{
                  pathname: "/explore",
                  query: { ...(q && { q }), ...(name && { cuisine: name }) },
                }}
              >
                {name ? <DishArt dish="" cuisine={name} className="-my-1 w-9" /> : null}
                {name || "Every cuisine"}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <Notices list={found.warnings} />
      {restaurants.length ? (
        <>
          <p role="status" className="text-soft">
            {total > restaurants.length
              ? `The first ${restaurants.length} of ${total} restaurants. Search to see others.`
              : `${total} ${total === 1 ? "restaurant" : "restaurants"}.`}
          </p>
          <ul className="grid grid-cols-[minmax(0,1fr)] gap-10">
            {restaurants.map((r) => (
              <li
                key={r.id}
                className="reveal grid grid-cols-[minmax(0,1fr)] gap-x-8 gap-y-3 lg:grid-cols-[15rem_minmax(0,1fr)]"
              >
                <div>
                  <h2 className="heading wrap-anywhere">{r.name}</h2>
                  <p className="text-soft">
                    {r.cuisine}, rated {r.rating}, from {r.eta_minutes} min
                  </p>
                </div>
                <DishCards
                  heading="h3"
                  found={{ avoid: [], dishes: r.dishes.map((dish) => foundDish(r, dish)) }}
                />
              </li>
            ))}
          </ul>
        </>
      ) : (
        <EmptyState art="plate" title="Nothing found">
          <p className="max-w-prose text-soft" role="status">
            {found.message}
          </p>
          <Link className="btn btn-main" href="/explore">
            See every restaurant
          </Link>
        </EmptyState>
      )}
    </main>
  );
}

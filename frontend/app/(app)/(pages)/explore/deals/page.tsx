import type { Metadata } from "next";
import Link from "next/link";
import { Notices } from "@/components/bits";
import { DishGrid } from "@/components/dish-grid";
import { ExploreSwitch } from "@/components/loot";
import { EmptyState, PageHead } from "@/components/page";
import { Section } from "@/components/section";
import { StickyCart } from "@/components/sticky-cart";
import { below, rupees } from "@/lib/format";
import { getMine, requireReady } from "@/lib/server";
import type { DealDish, Deals } from "@/lib/types";

export const metadata: Metadata = { title: "Loot deals" };

const BUDGETS = [100, 150, 200, 300, 500];

/** The menus have no discounts, so none are claimed: these are differences between real prices. */
export default async function DealsPage({ searchParams }: PageProps<"/explore/deals">) {
  await requireReady();
  const asked = Number((await searchParams).budget);
  const chosen = BUDGETS.includes(asked) ? asked : null;
  const found = await getMine<Deals>(chosen ? `deals?budget=${chosen}` : "deals");
  if (!found) throw new Error("GET /api/deals answered 404");
  const { city, budget } = found;
  const sections: [id: string, title: string, intro: string | null, dishes: DealDish[]][] = [
    ["savings", "Below the usual price", null, found.deals],
    ["top", "Top rated under ₹200", "The best rated dishes that cost up to ₹200.", found.top_rated],
    [
      "fast",
      "Arrives in 30 minutes",
      "Cooking and the way to you together, best rated first.",
      found.fast,
    ],
  ];
  const grid = (dishes: DealDish[]) => (
    <DishGrid
      dishes={dishes}
      notes={Object.fromEntries(
        dishes.flatMap((d) => {
          const text = below(d.saving, city);
          return text ? [[d.id, text]] : [];
        }),
      )}
      heading="h3"
    />
  );
  const none = !sections.some(([, , , dishes]) => dishes.length) && !found.best_value.length;
  return (
    <main className="wrap page gap-10!">
      <ExploreSwitch deals />
      <PageHead
        art="ticket"
        title={`Loot deals in ${city}`}
        intro="Real menu prices, compared between restaurants. Only dishes that fit your diet and allergies, from places that are open."
      >
        <details className="max-w-prose">
          <summary className="flex min-h-11 items-center font-semibold text-leaf underline underline-offset-4">
            How is this worked out?
          </summary>
          <p>{found.how}</p>
        </details>
      </PageHead>
      <Notices list={found.warnings} />
      {none && (
        <EmptyState art="plate" title="No deals for you right now">
          <p className="text-soft">Nothing that is open and safe for you costs less than usual.</p>
          <Link className="btn btn-main" href="/explore">
            Explore
          </Link>
        </EmptyState>
      )}
      {sections.map(
        ([id, title, intro, dishes]) =>
          dishes.length > 0 && (
            <Section key={id} id={id} title={title} intro={intro}>
              {grid(dishes)}
            </Section>
          ),
      )}
      {!none && (
        <Section
          id="value"
          title="Best value for your budget"
          intro={`Up to ${rupees(budget)}, rated 4 or higher, and furthest below the usual price.`}
        >
          <nav aria-label="Budget">
            <ul className="flex flex-wrap gap-2">
              {BUDGETS.map((amount) => (
                <li key={amount}>
                  <Link
                    className="btn btn-quiet aria-[current]:border-leaf aria-[current]:bg-leaf-soft aria-[current]:text-leaf"
                    aria-current={amount === budget ? "true" : undefined}
                    href={`/explore/deals?budget=${amount}`}
                    scroll={false}
                  >
                    {rupees(amount)}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
          {found.best_value.length ? (
            grid(found.best_value)
          ) : (
            <p role="status">Nothing up to {rupees(budget)} is clearly below its usual price.</p>
          )}
        </Section>
      )}
      <StickyCart />
    </main>
  );
}

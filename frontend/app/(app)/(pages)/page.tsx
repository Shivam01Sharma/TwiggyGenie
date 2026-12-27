import Link from "next/link";
import { Suspense } from "react";
import { Art } from "@/components/art/art";
import { Notices } from "@/components/bits";
import { DishGrid } from "@/components/dish-grid";
import { AgainCard, AskGenie, UnderWay } from "@/components/home";
import { Lamp } from "@/components/lamp";
import { Landing } from "@/components/landing";
import { CardSkeletons } from "@/components/page";
import { RestaurantCard } from "@/components/restaurant-card";
import { Section } from "@/components/section";
import { StickyCart } from "@/components/sticky-cart";
import { WeatherCredit } from "@/components/suggestions";
import { TasteStory } from "@/components/taste";
import { below, firstName } from "@/lib/format";
import { MEALS, WEATHER } from "@/lib/moment";
import { getMe, getMine, requireReady } from "@/lib/server";
import type { DealDish, HomeData, OrderAgain, Taste } from "@/lib/types";

const PLACES = [
  ["/explore", "street", "Explore", "Every restaurant and dish in your city"],
  ["/explore?feast=1", "biryani", "Feast", "Feed a table inside one budget"],
  ["/explore/deals", "ticket", "Loot deals", "Dishes below their usual price"],
  ["/group", "tickets", "Together", "One order with your friends"],
];
const CARDS =
  "grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4";

/** By the clock in India, wherever this server or the visitor is. */
function greeting(name: string | null) {
  const hour = Number(
    new Intl.DateTimeFormat("en-GB", {
      hour: "2-digit",
      hourCycle: "h23",
      timeZone: "Asia/Kolkata",
    }).format(new Date()),
  );
  const words =
    hour < 5 ? "Up late" : hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  return `${words}${name ? `, ${name}` : ""}${hour < 5 ? "?" : ""}`;
}

export default async function Home() {
  if (!(await getMe())) return <Landing />;
  const { profile, email } = await requireReady();
  return (
    <main className="wrap page gap-10!">
      <AskGenie
        greeting={greeting(firstName(profile.name))}
        askName={email !== null && !profile.name}
      />
      <UnderWay />
      <Lamp usualBudget={profile.default_budget} />
      <Suspense fallback={<CardSkeletons label="Looking for ideas…" />}>
        <Feed />
      </Suspense>
      <Suspense>
        <Story />
      </Suspense>
      <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {PLACES.map(([href, art, title, text]) => (
          <li key={href} className="reveal">
            <Link href={href} className="card dish flex h-full items-center gap-4 hover:border-leaf">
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
      <StickyCart />
    </main>
  );
}

async function Story() {
  const story = await getMine<Taste>("taste").catch(() => null);
  return story && <TasteStory story={story} />;
}

/** Fetched here and not in the browser, so that Back finds the page as tall as it was. */
async function Feed() {
  // Without an answer the rest of the page still works.
  const home = await getMine<HomeData>("home").catch(() => null);
  if (!home) return <p role="status">Your ideas could not be loaded. Reload to try again.</p>;
  const { city, weather } = home;
  const savings = (dishes: DealDish[]) =>
    dishes.flatMap((d) => {
      const text = below(d.saving, city);
      return text ? [[d.id, text]] : [];
    });
  const reasons = home.picks.flatMap(({ dish, because }) =>
    because === "weather" && weather
      ? [[dish.id, `Good ${WEATHER[weather.kind][1]}`]]
      : [],
  );
  const picks = home.picks.map(({ dish }) => dish);
  return (
    <>
      <Notices list={home.warnings} />
      <Again id="usual" title="Your usual" orders={home.usual} />
      <Again id="again" title="Order again" orders={home.again} more />
      {picks.length > 0 && (
        <Section
          id="picks"
          title={`${MEALS[home.meal]} in ${city}`}
          intro={
            <>
              {weather &&
                `${`It is ${weather.temperature}°C ${WEATHER[weather.kind][0]}`.trimEnd()}. `}
              On sale now, and checked against your diet and allergies.
            </>
          }
        >
          <DishGrid
            dishes={picks}
            notes={Object.fromEntries([...savings(picks), ...reasons])}
            heading="h3"
          />
          {weather && <WeatherCredit />}
        </Section>
      )}
      {home.deals.length > 0 && (
        <Section
          id="deals"
          title="Best deals"
          intro="Menu prices that are below what others ask for the same dish."
          more={["/explore/deals", "All deals"]}
        >
          <DishGrid
            dishes={home.deals}
            notes={Object.fromEntries(savings(home.deals))}
            heading="h3"
          />
        </Section>
      )}
      {home.favourite_dishes.length + home.favourite_restaurants.length > 0 && (
        <Section id="favourites" title="Your favourites" more={["/favourites", "All favourites"]}>
          {home.favourite_dishes.length > 0 && (
            <DishGrid dishes={home.favourite_dishes} heading="h3" />
          )}
          {home.favourite_restaurants.length > 0 && (
            <ul className={CARDS}>
              {home.favourite_restaurants.map((r) => (
                <li key={r.id}>
                  <RestaurantCard restaurant={r} heading="h3" />
                </li>
              ))}
            </ul>
          )}
        </Section>
      )}
      {home.restaurants.length > 0 && (
        <Section
          id="kitchens"
          title="Best rated and open now"
          more={["/explore", "All restaurants"]}
        >
          <ul className={CARDS}>
            {home.restaurants.map((r) => (
              <li key={r.id} className="reveal">
                <RestaurantCard restaurant={r} heading="h3" />
              </li>
            ))}
          </ul>
        </Section>
      )}
    </>
  );
}

function Again({
  id,
  title,
  orders,
  more = false,
}: {
  id: string;
  title: string;
  orders: OrderAgain[];
  more?: boolean;
}) {
  if (!orders.length) return null;
  return (
    <Section id={id} title={title} more={more ? ["/orders", "All orders"] : undefined}>
      <ul className="grid grid-cols-[minmax(0,1fr)] gap-4 md:grid-cols-3">
        {orders.map((order) => (
          <li key={order.order_id}>
            <AgainCard order={order} />
          </li>
        ))}
      </ul>
    </Section>
  );
}

import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { cache } from "react";
import { DishArt } from "@/components/art/art";
import { AskAbout } from "@/components/ask-about";
import { Notices, Rating } from "@/components/bits";
import { Heart } from "@/components/heart";
import { Icon } from "@/components/icons";
import { PriceBand } from "@/components/restaurant-card";
import { RestaurantMenu } from "@/components/restaurant-menu";
import { StickyCart } from "@/components/sticky-cart";
import { dishArt } from "@/lib/art";
import { getMine, requireReady } from "@/lib/server";
import type { Menu } from "@/lib/types";

const getMenu = cache((id: string) => getMine<Menu>(`restaurants/${encodeURIComponent(id)}/menu`));

export async function generateMetadata({
  params,
}: PageProps<"/restaurant/[id]">): Promise<Metadata> {
  await requireReady();
  const menu = await getMenu((await params).id);
  return { title: menu?.restaurant.name ?? "Restaurant" };
}

export default async function RestaurantPage({ params }: PageProps<"/restaurant/[id]">) {
  await requireReady();
  const menu = await getMenu((await params).id);
  if (!menu) notFound();
  const { restaurant: r, dishes, warnings } = menu;
  const away = warnings.some((w) => w.code === "OUT_OF_AREA");
  const shut = !r.is_open ? "Closed now" : away ? "Too far away" : null;
  const times = dishes.flatMap((d) => d.eta_minutes ?? []);
  return (
    <main>
      {/* The colours of the cuisine stay the same in the dark, so the text on them does too. */}
      <header
        className="text-[#1e2a22]"
        style={{ background: dishArt("", r.cuisine).background }}
      >
        <div className="wrap grid items-center gap-x-10 gap-y-2 pt-4 pb-7 sm:grid-cols-[minmax(0,1fr)_auto] sm:pb-9">
          <div className="grid justify-items-start gap-3">
            <Link
              href="/explore"
              className="inline-flex min-h-11 items-center font-semibold underline underline-offset-4"
            >
              All restaurants
            </Link>
            <div className="flex w-full items-center justify-between gap-3">
              <div className="grid min-w-0 gap-3">
                <h1 className="title wrap-anywhere">{r.name}</h1>
                <p className="text-lg">
                  {r.cuisine} in {r.city} · <PriceBand band={r.price_band} />
                </p>
              </div>
              <DishArt dish="" cuisine={r.cuisine} className="w-26 shrink-0 sm:hidden" />
            </div>
            <ul className="flex flex-wrap gap-2 [&>li]:flex [&>li]:min-h-10 [&>li]:items-center [&>li]:gap-1.5 [&>li]:rounded-xl [&>li]:bg-[#fffdf8] [&>li]:px-3">
              <li>
                <Rating value={r.rating} />
              </li>
              <li className="font-semibold">
                <span
                  aria-hidden="true"
                  className={`size-2.5 rounded-full ${r.is_open ? "bg-[#1b8a3a]" : "bg-[#a5371b]"}`}
                />
                {r.is_open ? "Open now" : "Closed now"}
              </li>
              <li>
                <Icon name="clock" className="size-5" />
                <span className="sr-only">Hours: </span>
                {r.open_hours.replace("-", " to ")}
              </li>
              {times.length > 0 && (
                <li>
                  <Icon name="orders" className="size-5" />
                  Delivery from {Math.min(...times)} min
                </li>
              )}
            </ul>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <AskAbout name={r.name} />
              <Heart kind="restaurants" id={r.id} name={r.name} className="static! text-ink" />
            </div>
          </div>
          <DishArt dish="" cuisine={r.cuisine} className="hidden w-64 sm:block lg:w-80" />
        </div>
      </header>
      <div className="wrap page">
        <Notices list={warnings} />
        <RestaurantMenu menu={menu} shut={shut} />
        <StickyCart />
      </div>
    </main>
  );
}

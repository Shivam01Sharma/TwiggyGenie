"use client";

import Link from "next/link";
import { useRef } from "react";
import { dishArt } from "@/lib/art";
import { allergenName, inWords, rupees } from "@/lib/format";
import { foundDish } from "@/lib/found";
import type { ExploreDish } from "@/lib/types";
import { DishArt } from "./art/art";
import { Rating, Spice, VegMark } from "./bits";
import { useGenie } from "./genie-provider";
import { Heart } from "./heart";
import { Icon } from "./icons";
import { PassportButton } from "./passport";
import { AddOrStep } from "./stepper";
import type { useAdd } from "./use-add";

/**
 * One dish to order by hand. A dish that breaks a rule of the user is locked and says which one.
 * The lock is only the picture of it: the server refuses the dish in any case.
 */
export function DishCard({
  dish,
  adder,
  shut,
  kitchen = false,
  note,
  heading: Heading = "h2",
}: {
  dish: ExploreDish;
  adder: ReturnType<typeof useAdd>;
  /** Why nothing can be ordered from this restaurant now, for example "Closed now". */
  shut: string | null;
  /** Name the restaurant, in a list with several. */
  kitchen?: boolean;
  /** Why it is in this list, for example a real saving. */
  note?: string;
  heading?: "h2" | "h3";
}) {
  const { cart, cartBusy, streaming, setQuantity } = useGenie();
  const picture = useRef<HTMLDivElement>(null);
  const quantity = cart?.items.find((i) => i.dish_id === dish.id)?.quantity ?? 0;
  const found = foundDish(dish.restaurant, dish);
  const locked = !dish.safe_for_you;
  const set = (next: number) =>
    quantity
      ? void setQuantity(dish.id, next)
      : adder.add(found, picture.current?.querySelector("svg") ?? null);
  return (
    <article
      className={`dish flex h-full overflow-hidden rounded-[18px] border sm:flex-col ${locked ? "border-dashed border-field bg-well" : `lift bg-card ${quantity ? "border-leaf" : "border-line"}`}`}
    >
      <div
        ref={picture}
        className={`dish-pic relative grid w-26 shrink-0 place-items-center overflow-hidden sm:h-32 sm:w-full ${locked || shut ? "shut-pic" : ""}`}
        style={{ background: dishArt(dish.name, dish.restaurant.cuisine).background }}
      >
        <DishArt dish={dish.name} cuisine={dish.restaurant.cuisine} className="w-24 sm:w-34" />
        {locked && (
          <span className="absolute inset-0 m-auto grid size-12 place-items-center rounded-full bg-[#26332b] text-white">
            <Icon name="lock" />
          </span>
        )}
        <Heart
          kind="dishes"
          id={dish.id}
          name={`${dish.name} from ${dish.restaurant.name}`}
          className="top-1 left-1 sm:right-1.5 sm:left-auto"
        />
      </div>
      <div className="flex min-w-0 grow flex-col gap-1 px-3.5 pt-3 pb-3.5">
        <div className="flex items-start justify-between gap-2">
          <Heading className="text-lg leading-tight wrap-anywhere">
            <span className="mr-1.5 inline-block align-[-2px]">
              <VegMark type={dish.veg_type} />
            </span>
            {dish.name}
          </Heading>
          <Rating value={dish.rating} className="shrink-0 text-base leading-6" />
        </div>
        <p className="text-base leading-snug text-soft">
          {kitchen && (
            <>
              <Link
                href={`/restaurant/${dish.restaurant.id}`}
                className="touch underline decoration-line underline-offset-4 hover:text-ink hover:decoration-current"
              >
                {dish.restaurant.name}
              </Link>
              {dish.eta_minutes != null && ", "}
            </>
          )}
          {dish.eta_minutes != null && `${dish.eta_minutes}\u00a0min`}
        </p>
        <Spice level={dish.spice_level} />
        <p className="text-base leading-snug text-soft">
          {dish.allergens.length
            ? `Contains ${dish.allergens.map((a) => allergenName(a).toLowerCase()).join(", ")}`
            : "No listed allergens"}
        </p>
        {note && <p className="text-base leading-snug font-semibold text-leaf">{note}</p>}
        <div className="mt-auto grid">
          <PassportButton id={dish.id} name={dish.name} safe={!locked} />
        </div>
        <div className="flex min-h-13 flex-wrap items-end justify-between gap-x-2 gap-y-1 pt-1.5">
          <span className="font-display text-[1.4rem] leading-11 font-semibold tabular-nums">
            {rupees(dish.price)}
          </span>
          {quantity || (!locked && !shut) ? (
            <AddOrStep
              name={kitchen ? `${dish.name} from ${dish.restaurant.name}` : dish.name}
              quantity={quantity}
              busy={cartBusy || streaming || !cart}
              shut={locked || Boolean(shut)}
              onSet={set}
            />
          ) : (
            !locked && <span className="leading-11 font-semibold text-soft">{shut}</span>
          )}
        </div>
        {locked && (
          <ul className="grid gap-1 border-t border-field pt-2 text-base leading-snug">
            {dish.blocked_reasons.map((reason) => (
              <li key={reason.message}>{inWords(reason.message)}</li>
            ))}
          </ul>
        )}
      </div>
    </article>
  );
}

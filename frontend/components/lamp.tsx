"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { call, errorOf, pageError } from "@/lib/api";
import { dishArt } from "@/lib/art";
import { allergenName, rupees, withCommas } from "@/lib/format";
import { foundDish } from "@/lib/found";
import { calm, flyToGenie, hopGenie, skipMotion } from "@/lib/motion";
import type { ApiError, Wish } from "@/lib/types";
import { Art, DishArt } from "./art/art";
import { useAskGenie } from "./ask-about";
import { Problem, Spice, VegMark } from "./bits";
import { useGenie } from "./genie-provider";
import { Icon } from "./icons";
import { PassportButton } from "./passport";
import { RangeField } from "./range-field";
import { AddOrStep } from "./stepper";
import { useAdd } from "./use-add";

const RUB_PX = 240; // this much rubbing wakes the genie
const MOST = 1000;
const LEAST = 100;
// Out of the spout: where each puff drifts to, its size, and when it leaves.
const PUFFS = [
  [-4, 9, 0], [10, 12, 70], [-12, 13, 140], [16, 15, 210], [2, 17, 280], [24, 14, 350],
] as const;

/** Rub or press the lamp for one safe dish. The server chooses it; nothing is ordered. */
export function Lamp({ usualBudget }: { usualBudget: number | null }) {
  const [budget, setBudget] = useState(Math.max(usualBudget ?? 300, LEAST));
  const [wish, setWish] = useState<Wish | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [smoke, setSmoke] = useState(0); // counts up, so that every wish has fresh smoke
  const seen = useRef<string[]>([]);
  const granted = useRef<HTMLDivElement>(null);
  const rub = useRef({ way: 0, x: 0, y: 0, done: false });

  // On a phone the dish appears below the lamp, so it is brought into view.
  useEffect(() => {
    if (!smoke) return;
    const still = calm();
    const timer = setTimeout(
      () => {
        granted.current?.scrollIntoView({ block: "nearest", behavior: still ? "instant" : "smooth" });
        hopGenie();
      },
      still ? 0 : 700, // the smoke first
    );
    return () => clearTimeout(timer);
  }, [smoke]);

  async function ask() {
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const query = new URLSearchParams({ budget: String(budget) });
      for (const id of seen.current) query.append("seen", id);
      const found = await call<Wish>(`wish?${query}`);
      if (found.started_over) seen.current = [];
      if (found.dish) seen.current = [...seen.current, found.dish.id].slice(-60);
      setWish(found);
      if (found.dish) setSmoke((n) => n + 1);
    } catch (caught) {
      setError(pageError(errorOf(caught)));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      id="lamp"
      aria-labelledby="lamp-title"
      className="card grid grid-cols-[minmax(0,1fr)] items-center gap-6 md:grid-cols-[17rem_minmax(0,1fr)] lg:grid-cols-[24rem_minmax(0,1fr)] lg:gap-10"
      onPointerDown={(e) => skipMotion(e.currentTarget)}
      onKeyDown={(e) => {
        if (e.key === "Escape") skipMotion(e.currentTarget);
      }}
    >
      <div className="grid gap-3">
        <h2 id="lamp-title" className="heading">
          Rub the lamp
        </h2>
        <button
          type="button"
          aria-label="Rub the lamp for a dish"
          aria-busy={busy}
          className="relative grid touch-pan-y place-items-center rounded-2xl bg-well pt-16 pb-3 select-none"
          onPointerDown={(e) => {
            rub.current = { way: 0, x: e.clientX, y: e.clientY, done: false };
          }}
          onPointerMove={(e) => {
            const now = rub.current;
            if (!e.buttons || now.done) return;
            now.way += Math.hypot(e.clientX - now.x, e.clientY - now.y);
            now.x = e.clientX;
            now.y = e.clientY;
            if (now.way < RUB_PX) return;
            now.done = true;
            void ask();
          }}
          onClick={() => {
            // The click that ends a rub is not a second wish.
            if (!rub.current.done) void ask();
            rub.current.done = false;
          }}
        >
          <Art name="lamp" className={`w-44 ${busy ? "lamp-busy" : ""}`} />
          {smoke > 0 && <Smoke key={smoke} />}
        </button>
        <RangeField
          label="Budget"
          text={rupees(budget)}
          value={budget}
          min={LEAST}
          max={Math.max(MOST, usualBudget ?? 0)}
          step={10}
          onChange={setBudget}
        />
      </div>
      <div ref={granted} className="grid scroll-mb-40 grid-cols-[minmax(0,1fr)] gap-3">
        <div role="status" className="grid grid-cols-[minmax(0,1fr)] gap-3">
          {wish?.dish ? (
            <Granted key={wish.dish.id} wish={wish} dish={wish.dish} />
          ) : wish ? (
            <NothingFits wish={wish} />
          ) : (
            <>
              <p className="font-display text-2xl font-semibold">One dish, chosen for you</p>
              <p className="max-w-prose text-lg text-soft">
                Rub the lamp or press it. The dish fits your diet, your allergies and your budget,
                and its kitchen is open now.
              </p>
            </>
          )}
        </div>
        {!wish && (
          <button
            type="button"
            className="btn btn-main justify-self-start"
            aria-disabled={busy}
            onClick={() => void ask()}
          >
            {busy ? "Rubbing the lamp…" : "Make a wish"}
          </button>
        )}
        {wish?.dish && <GrantedButtons dish={wish.dish} busy={busy} onAnother={() => void ask()} />}
        <Problem error={error} />
      </div>
    </section>
  );
}

function Smoke() {
  return (
    <svg
      viewBox="-64 -60 128 120"
      className="pointer-events-none absolute bottom-3 w-44 overflow-visible"
      aria-hidden="true"
    >
      {PUFFS.map(([drift, size, wait]) => (
        <circle
          key={wait}
          className="lamp-puff"
          cx="-62"
          cy="-22"
          r={size}
          style={{ "--drift": `${drift + 40}px`, animationDelay: `${wait}ms` } as React.CSSProperties}
        />
      ))}
    </svg>
  );
}

function NothingFits({ wish }: { wish: Wish }) {
  return (
    <p className="max-w-prose text-lg">
      {wish.cheapest
        ? `Nothing that is safe for you costs ${rupees(wish.budget)} or less now. The lowest price is ${rupees(wish.cheapest)}.`
        : "No open kitchen in your city has a dish that is safe for you right now."}
    </p>
  );
}

function Granted({ wish, dish }: { wish: Wish; dish: NonNullable<Wish["dish"]> }) {
  const { restaurant } = dish;
  return (
    <div className="wish-in flex flex-col gap-4 sm:flex-row sm:items-start">
      <div
        data-wish-picture
        className="dish-pic grid h-32 shrink-0 place-items-center overflow-hidden rounded-2xl sm:size-40"
        style={{ background: dishArt(dish.name, restaurant.cuisine).background }}
      >
        <DishArt dish={dish.name} cuisine={restaurant.cuisine} className="w-34" />
      </div>
      <div className="grid min-w-0 grow gap-1">
        <h3 className="text-2xl wrap-anywhere">
          <span className="mr-2 inline-block align-[-1px]">
            <VegMark type={dish.veg_type} />
          </span>
          {dish.name}
        </h3>
        <p className="text-soft">
          <Link
            href={`/restaurant/${restaurant.id}`}
            className="touch underline decoration-line underline-offset-4 hover:text-ink hover:decoration-current"
          >
            {restaurant.name}
          </Link>
          {dish.eta_minutes != null && `, ${dish.eta_minutes}\u00a0min`}
        </p>
        <Spice level={dish.spice_level} />
        <p className="text-soft">
          {dish.allergens.length
            ? `Contains ${dish.allergens.map((a) => allergenName(a).toLowerCase()).join(", ")}`
            : "No listed allergens"}
        </p>
        <p className="mt-1 font-semibold">Why this one</p>
        <ul className="flex flex-wrap gap-1.5">
          {wish.because.map((reason) => (
            <li key={reason} className="rounded-lg bg-leaf-soft px-2.5 py-1 text-base text-leaf">
              {withCommas(reason)}
            </li>
          ))}
        </ul>
        {wish.started_over && (
          <p className="text-soft">You have seen every dish in this budget, so it starts again.</p>
        )}
      </div>
    </div>
  );
}

/** Outside the status text, so that a screen reader does not read the buttons as news. */
function GrantedButtons({
  dish,
  busy,
  onAnother,
}: {
  dish: NonNullable<Wish["dish"]>;
  busy: boolean;
  onAnother: () => void;
}) {
  const { cart, cartBusy, streaming, setQuantity } = useGenie();
  const adder = useAdd();
  const router = useRouter();
  const askGenie = useAskGenie();
  const [leaving, setLeaving] = useState(false);
  const quantity = cart?.items.find((i) => i.dish_id === dish.id)?.quantity ?? 0;
  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className="btn btn-saffron lively max-sm:w-full"
          disabled={leaving}
          onClick={async () => {
            setLeaving(true);
            // Genie starts at once: the flight is not a wait.
            askGenie(`Order one ${dish.name} from ${dish.restaurant.name}`);
            await flyToGenie(document.querySelector<SVGElement>("[data-wish-picture] svg"));
            router.push("/genie");
          }}
        >
          <Icon name="genie" />
          Order with Genie
        </button>
        <AddOrStep
          key={dish.id}
          name={`${dish.name} from ${dish.restaurant.name}`}
          quantity={quantity}
          busy={cartBusy || streaming || !cart}
          onSet={(next) =>
            quantity
              ? void setQuantity(dish.id, next)
              : adder.add(
                  foundDish(dish.restaurant, dish),
                  document.querySelector<SVGElement>("[data-wish-picture] svg"),
                )
          }
        />
        <button type="button" className="btn btn-quiet" aria-disabled={busy} onClick={onAnother}>
          Another wish
        </button>
        <PassportButton id={dish.id} name={dish.name} />
      </div>
      <Problem error={adder.error} />
      {adder.dialog}
    </>
  );
}

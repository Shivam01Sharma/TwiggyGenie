"use client";

import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import { call, errorOf, pageError } from "@/lib/api";
import { ALLERGENS, allergenName, count, itemCount, rupees } from "@/lib/format";
import { skipMotion } from "@/lib/motion";
import type { ApiError, Feast, FeastPlan, Table } from "@/lib/types";
import { Art } from "./art/art";
import { Notices, Problem, Rating, VegMark } from "./bits";
import { Toggle } from "./filters";
import { useGenie } from "./genie-provider";
import { RangeField } from "./range-field";

const BUDGET_STEP = 100;
const MOST_BUDGET = 10_000;
const MOST_PEOPLE = 20;
const TAGS: Record<FeastPlan["tags"][number], string> = {
  best_rated: "Best rated dishes",
  lowest_total: "Lowest total",
  fastest: "Fastest",
};
const DIETS: Record<string, string> = {
  veg: "vegetarian",
  eggetarian: "eggetarian",
  jain: "Jain",
};

const allergyWords = (table: Table) =>
  table.allergens.map((a) => allergenName(a).toLowerCase()).join(" and ");
const inShort = (table: Table) =>
  [
    `${table.people} people`,
    rupees(table.budget),
    table.vegetarian > 0 && `${table.vegetarian} vegetarian`,
    table.allergic > 0 && `${table.allergic} with ${allergyWords(table)} allergy`,
  ]
    .filter(Boolean)
    .join(", ");

/** Baskets for a table of people. The server builds them from real menus; this only asks. */
export function FeastPlanner({ opened }: { opened: boolean }) {
  const [open, setOpen] = useState(opened);
  const [table, setTable] = useState<Table>({
    people: 6,
    budget: 1500,
    vegetarian: 2,
    allergens: [],
    allergic: 0,
  });
  const [planned, setPlanned] = useState<{ table: Table; feast: Feast } | null>(null);
  const [plans, setPlans] = useState(0); // counts up, so that every new answer is dealt again
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const change = (next: Partial<Table>) => {
    const { people, vegetarian, allergens, allergic } = { ...table, ...next };
    setTable({
      ...table,
      ...next,
      vegetarian: Math.min(vegetarian, people),
      allergic: allergens.length ? Math.min(Math.max(allergic, 1), people) : 0,
    });
  };
  async function plan(asked: Table) {
    if (busy) return;
    setTable(asked);
    setBusy(true);
    setError(null);
    try {
      setPlanned({ table: asked, feast: await call<Feast>("feasts", "POST", asked) });
      setPlans((n) => n + 1);
    } catch (caught) {
      setPlanned(null);
      setError(pageError(errorOf(caught)));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      id="feast"
      aria-labelledby="feast-title"
      className="card grid grid-cols-[minmax(0,1fr)] gap-5"
      onPointerDown={(e) => skipMotion(e.currentTarget)}
      onKeyDown={(e) => {
        if (e.key === "Escape") skipMotion(e.currentTarget);
      }}
    >
      <div className="flex items-center gap-x-5 gap-y-3 sm:flex-wrap">
        <Art name="biryani" className="-my-2 w-20 shrink-0 max-sm:hidden" />
        <div className="min-w-0 grow sm:basis-56">
          <h2 id="feast-title" className="heading">
            Feast planner
          </h2>
          <p className="text-soft max-sm:hidden">One basket for the whole table, inside one budget.</p>
        </div>
        <button
          type="button"
          className={`btn shrink-0 ${open ? "btn-quiet" : "btn-main"}`}
          aria-expanded={open}
          aria-controls="feast-form"
          onClick={() => setOpen(!open)}
        >
          {open ? "Close" : "Plan a feast"}
        </button>
      </div>
      <div id="feast-form" hidden={!open} className="feast-form grid grid-cols-[minmax(0,1fr)] gap-6">
        <form
          className="grid grid-cols-[minmax(0,1fr)] items-end gap-x-10 gap-y-4 md:grid-cols-3"
          onSubmit={(e) => {
            e.preventDefault();
            void plan(table);
          }}
        >
          <RangeField
            label="People, with you"
            text={String(table.people)}
            value={table.people}
            min={2}
            max={MOST_PEOPLE}
            onChange={(people) => change({ people })}
          />
          <RangeField
            label="Budget for everybody"
            text={rupees(table.budget)}
            value={table.budget}
            min={300}
            max={MOST_BUDGET}
            step={BUDGET_STEP}
            onChange={(budget) => change({ budget })}
          />
          <RangeField
            label="Vegetarians"
            text={String(table.vegetarian)}
            value={table.vegetarian}
            min={0}
            max={table.people}
            onChange={(vegetarian) => change({ vegetarian })}
          />
          <fieldset className="md:col-span-3">
            <legend className="mb-1.5 font-semibold">Allergies at the table</legend>
            <div className="flex flex-wrap gap-2">
              {Object.entries(ALLERGENS).map(([id, name]) => (
                <Toggle
                  key={id}
                  on={table.allergens.includes(id)}
                  onChange={(on) =>
                    change({
                      allergens: on
                        ? [...table.allergens, id]
                        : table.allergens.filter((a) => a !== id),
                    })
                  }
                >
                  {name}
                </Toggle>
              ))}
            </div>
          </fieldset>
          {table.allergens.length > 0 && (
            <RangeField
              label="People with these allergies"
              text={String(table.allergic)}
              value={table.allergic}
              min={1}
              max={table.people}
              onChange={(allergic) => change({ allergic })}
            />
          )}
          <button
            className="btn btn-main min-h-12 justify-self-start md:col-start-1"
            aria-disabled={busy}
          >
            {busy ? "Reading the menus…" : `Feed ${table.people} people`}
          </button>
        </form>
        <Problem error={error} />
        <div role="status" className="grid grid-cols-[minmax(0,1fr)] gap-2 empty:hidden">
          {planned && <Outcome {...planned} />}
        </div>
        {planned && planned.feast.plans.length > 0 && (
          <Plans key={plans} {...planned} />
        )}
        {planned?.feast.lowest_total != null && (
          <Raise
            lowest={planned.feast.lowest_total}
            onRaise={(budget) => void plan({ ...planned.table, budget })}
          />
        )}
      </div>
    </section>
  );
}

function Outcome({ table, feast }: { table: Table; feast: Feast }) {
  const { plans, lowest_total: lowest, your_diet, your_allergens } = feast;
  const own = [
    your_diet && DIETS[your_diet],
    your_allergens.length > 0 &&
      `no ${your_allergens.map((a) => allergenName(a).toLowerCase()).join(", no ")}`,
  ].filter(Boolean);
  return (
    <>
      <p className="font-display text-2xl font-semibold">
        {plans.length ? count(plans.length, "basket") : "Nothing fits"} for {inShort(table)}
      </p>
      {!plans.length && (
        <p className="max-w-prose">
          {lowest != null
            ? `No open kitchen in ${feast.city} can give everybody a dish that suits them for ${rupees(table.budget)}. The lowest real total is ${rupees(lowest)}.`
            : `No open kitchen in ${feast.city} has something for everybody at this table now, at any price.`}
        </p>
      )}
      {own.length > 0 && (
        <p className="max-w-prose text-soft">
          It is your cart, so your own rules hold for every dish: {own.join(", ")}.
        </p>
      )}
      {plans.length > 0 && (
        <p className="max-w-prose text-soft">
          One dish for each person. Menus do not say how big a portion is.
          {table.allergic > 0 &&
            table.vegetarian > 0 &&
            " Dishes for an allergy are vegetarian too, in case it is the same person."}
          {table.allergic > 0 &&
            " Allergens come from the restaurants' labels, so ask the kitchen if an allergy is serious."}
        </p>
      )}
      <Notices list={feast.warnings} />
    </>
  );
}

function Raise({ lowest, onRaise }: { lowest: number; onRaise: (budget: number) => void }) {
  const budget = Math.ceil(lowest / BUDGET_STEP) * BUDGET_STEP;
  if (budget > MOST_BUDGET) return null;
  return (
    <button
      type="button"
      className="btn btn-saffron justify-self-start"
      onClick={() => onRaise(budget)}
    >
      Try with {rupees(budget)}
    </button>
  );
}

function Plans({ table, feast }: { table: Table; feast: Feast }) {
  const { addFeast, cartBusy, streaming } = useGenie();
  const [added, setAdded] = useState<FeastPlan | null>(null);
  const [asking, setAsking] = useState<FeastPlan | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  async function add(plan: FeastPlan, replace: boolean) {
    setError(null);
    setAdded(null);
    try {
      await addFeast(table, plan, replace);
      setAdded(plan);
    } catch (caught) {
      const problem = errorOf(caught);
      if (problem.code === "CART_NOT_EMPTY") setAsking(plan);
      else setError(pageError(problem));
    }
  }
  return (
    <>
      <ul className="grid grid-cols-[minmax(0,1fr)] gap-4 lg:grid-cols-3">
        {feast.plans.map((plan, i) => (
          <li
            key={plan.restaurant.id}
            className="deal"
            style={{ animationDelay: `${i * 130}ms` }}
          >
            <Basket
              plan={plan}
              table={table}
              busy={cartBusy || streaming}
              onAdd={() => void add(plan, false)}
            />
          </li>
        ))}
      </ul>
      <Problem error={error} />
      <div role="status" className="empty:hidden">
        {added && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl bg-leaf-soft p-3">
            <p className="grow">
              The basket from {added.restaurant.name} is in your cart. Nothing is ordered yet.
            </p>
            <Link className="btn btn-main" href="/checkout">
              See the bill
            </Link>
          </div>
        )}
      </div>
      <ReplaceDialog
        plan={asking}
        onClose={() => setAsking(null)}
        onReplace={(plan) => void add(plan, true)}
      />
    </>
  );
}

function Basket({
  plan,
  table,
  busy,
  onAdd,
}: {
  plan: FeastPlan;
  table: Table;
  busy: boolean;
  onAdd: () => void;
}) {
  // Not everything here suits the allergy, so what does must not be eaten by the others.
  const scarce = plan.lines.some((line) => !line.allergy_ok);
  return (
    <article className="panel flex h-full flex-col gap-3 bg-page p-4">
      <div className="flex items-start justify-between gap-3">
        <h3 className="text-xl leading-tight wrap-anywhere">
          <Link
            href={`/restaurant/${plan.restaurant.id}`}
            className="underline decoration-line underline-offset-4 hover:decoration-current"
          >
            {plan.restaurant.name}
          </Link>
        </h3>
        <Rating value={plan.rating} className="shrink-0" />
      </div>
      {plan.tags.length > 0 && (
        <ul className="flex flex-wrap gap-1.5">
          {plan.tags.map((tag) => (
            <li key={tag} className="rounded-lg bg-saffron-soft px-2.5 py-0.5 text-base">
              {TAGS[tag]}
            </li>
          ))}
        </ul>
      )}
      <ul className="grid gap-3">
        {plan.lines.map((line, i) => (
          <li
            key={line.dish.id}
            style={{ animationDelay: `${300 + i * 70}ms` }}
            className="served grid grid-cols-[auto_minmax(0,1fr)_auto] gap-x-2">
            <span className="mt-1">
              <VegMark type={line.dish.veg_type} />
            </span>
            <span className="wrap-anywhere">
              <span className="font-semibold">
                {line.quantity} × {line.dish.name}
              </span>
              <span className="block text-base leading-snug text-soft">{suits(line, table)}</span>
              {scarce && line.for_allergic > 0 && (
                <span className="block text-base leading-snug font-semibold text-leaf">
                  Keep {line.for_allergic} for the {allergyWords(table)} allergy
                </span>
              )}
            </span>
            <span className="tabular-nums">{rupees(line.dish.price * line.quantity)}</span>
          </li>
        ))}
      </ul>
      <div className="mt-auto flex flex-wrap items-end justify-between gap-3 border-t border-line pt-3">
        <div>
          <p className="font-display text-2xl font-semibold tabular-nums">{rupees(plan.total)}</p>
          <p className="text-base text-soft">
            {plan.per_person * table.people === plan.total ? "" : "about "}
            {rupees(plan.per_person)} each, {plan.eta_minutes} min
          </p>
        </div>
        <button
          type="button"
          className="btn btn-main"
          aria-label={`Add basket from ${plan.restaurant.name}`}
          disabled={busy}
          onClick={onAdd}
        >
          Add basket
        </button>
      </div>
    </article>
  );
}

/** Who at the table can eat it, from the server's own checks. */
function suits(line: FeastPlan["lines"][number], table: Table): string {
  const vegetarians = table.vegetarian === 0 || line.vegetarian_ok;
  const allergies = table.allergic === 0 || line.allergy_ok;
  if (vegetarians && allergies) return "Everybody can eat this";
  const not = [
    !vegetarians && "vegetarians",
    !allergies && `anybody with ${allergyWords(table)} allergy`,
  ].filter(Boolean);
  return `Not for ${not.join(" or ")}`;
}

function ReplaceDialog({
  plan,
  onClose,
  onReplace,
}: {
  plan: FeastPlan | null;
  onClose: () => void;
  onReplace: (plan: FeastPlan) => void;
}) {
  const { cart } = useGenie();
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();
  useEffect(() => {
    if (plan) dialog.current?.showModal();
  }, [plan]);
  return (
    <dialog
      ref={dialog}
      aria-labelledby={title}
      className="ask m-auto w-[min(26rem,calc(100%-2rem))] rounded-3xl bg-card p-6 text-ink"
      onClose={onClose}
    >
      {plan && (
        <div className="grid gap-4">
          <h2 id={title} className="text-2xl">
            Empty your cart first?
          </h2>
          <p>
            Your cart has{" "}
            {cart?.items.length
              ? `${count(itemCount(cart.items), "item")} from ${cart.restaurant?.name}`
              : "dishes in it"}
            . The basket from {plan.restaurant.name} would take their place.
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              className="btn btn-quiet grow"
              autoFocus
              onClick={() => dialog.current?.close()}
            >
              Keep my cart
            </button>
            <button
              className="btn btn-saffron grow"
              onClick={() => {
                onReplace(plan);
                dialog.current?.close();
              }}
            >
              Replace it
            </button>
          </div>
        </div>
      )}
    </dialog>
  );
}

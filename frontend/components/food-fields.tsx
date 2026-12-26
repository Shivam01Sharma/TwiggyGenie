"use client";

import { useState } from "react";
import { ALLERGENS } from "@/lib/format";
import type { VegType } from "@/lib/types";
import { Art } from "./art/art";
import { VegMark } from "./bits";

const DIETS: { id: string; name: string; hint: string; marks: VegType[] }[] = [
  { id: "nonveg", name: "Everything", hint: "Veg, egg and meat", marks: ["veg", "egg", "nonveg"] },
  { id: "eggetarian", name: "Eggetarian", hint: "Veg and egg", marks: ["veg", "egg"] },
  { id: "veg", name: "Vegetarian", hint: "No egg, no meat", marks: ["veg"] },
  { id: "jain", name: "Jain", hint: "Jain-friendly veg only", marks: ["veg"] },
];

/** `compact` is for a visitor in a hurry: no drawing, and two choices in a row on a phone too. */
export function DietField({
  initial,
  compact = false,
}: {
  initial?: string | null;
  compact?: boolean;
}) {
  return (
    <fieldset className="card grid gap-3">
      <legend className="sr-only">What do you eat?</legend>
      {!compact && <Art name="healthy" className="-mb-1 w-24" />}
      <p aria-hidden="true" className="font-display text-2xl font-semibold">
        What do you eat?
      </p>
      <div
        className={`grid gap-2 ${compact ? "grid-cols-2" : "grid-cols-[repeat(auto-fit,minmax(min(100%,16rem),1fr))]"}`}
      >
        {DIETS.map((diet) => (
          <label
            key={diet.id}
            className="flex items-center gap-3 rounded-xl border border-line bg-card p-3 has-checked:border-leaf has-checked:bg-leaf-soft"
          >
            <input
              type="radio"
              name="diet"
              value={diet.id}
              required
              defaultChecked={initial === diet.id}
              className="size-5 accent-leaf"
            />
            <span className="grow">
              <span className="block font-semibold">{diet.name}</span>
              <span className="block text-base text-soft">{diet.hint}</span>
            </span>
            <span className={`flex gap-1 ${compact ? "hidden" : ""}`} aria-hidden="true">
              {diet.marks.map((mark) => (
                <VegMark key={mark} type={mark} />
              ))}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** Ticked and typed allergies. `all` also has what was typed but not yet added: never drop one. */
export function useAllergens(initial: string[] = []) {
  const [chosen, setChosen] = useState(initial);
  const [other, setOther] = useState("");
  const all = [...new Set([...chosen, ...other.split(",").map((a) => a.trim())])].filter(Boolean);
  function reset(list: string[]) {
    setChosen(list);
    setOther("");
  }
  return { chosen, setChosen, other, setOther, all, reset };
}

export function AllergyField({
  value: { chosen, setChosen, other, setOther, all, reset },
  compact = false,
  children,
}: {
  value: ReturnType<typeof useAllergens>;
  compact?: boolean;
  children?: React.ReactNode;
}) {
  const custom = chosen.filter((a) => !(a in ALLERGENS));
  const addOther = () => reset(all);
  return (
    <fieldset className="card grid gap-3">
      <legend className="sr-only">Any allergies?</legend>
      {!compact && <Art name="craving" className="-mb-1 w-24" />}
      <p aria-hidden="true" className="font-display text-2xl font-semibold">
        Any allergies?
      </p>
      <p className="text-soft">Dishes that contain these are blocked from every order.</p>
      <div className="flex flex-wrap gap-2">
        {[...Object.keys(ALLERGENS), ...custom].map((id) => (
          <label
            key={id}
            className="flex min-h-11 items-center gap-2 rounded-full border border-line bg-card px-4 has-checked:border-leaf has-checked:bg-leaf-soft"
          >
            <input
              type="checkbox"
              className="size-4 accent-leaf"
              checked={chosen.includes(id)}
              onChange={(e) =>
                setChosen(e.target.checked ? [...chosen, id] : chosen.filter((a) => a !== id))
              }
            />
            {ALLERGENS[id] ?? id}
          </label>
        ))}
      </div>
      <div className="flex items-end gap-2">
        <label className="grid grow gap-1">
          <span className="font-semibold">Something else</span>
          <input
            className="field"
            value={other}
            maxLength={100}
            placeholder="For example mustard"
            onChange={(e) => setOther(e.target.value)}
            onKeyDown={(e) => {
              if (e.key !== "Enter") return;
              e.preventDefault();
              addOther();
            }}
          />
        </label>
        <button
          type="button"
          className="btn btn-quiet min-h-12"
          onClick={addOther}
          disabled={!other.trim()}
        >
          Add
        </button>
      </div>
      {children}
    </fieldset>
  );
}

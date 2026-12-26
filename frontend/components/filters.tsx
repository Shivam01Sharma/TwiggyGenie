"use client";

import { useState } from "react";
import { type ChoiceKey, choiceText, CHOICES, type FilterKey } from "@/lib/explore";
import { count } from "@/lib/format";
import { Icon } from "./icons";

const ON = "border-leaf! bg-leaf-soft! text-leaf!";
const ANY: Record<ChoiceKey, [name: string, none: string]> = {
  price: ["Price", "Any price"],
  rating: ["Rating", "Any rating"],
  time: ["Delivery time", "Any time"],
  spice: ["Spice", "Any spice"],
  sort: ["Sort", "Best rated first"],
};

export function Choice({
  of,
  value,
  onChange,
}: {
  of: ChoiceKey;
  value: string;
  onChange: (value: string) => void;
}) {
  const [name, none] = ANY[of];
  return (
    <select
      aria-label={name}
      className={`btn btn-quiet field-sizing-content w-full min-w-0 px-3 sm:w-auto ${value ? ON : ""}`}
      value={value}
      onChange={(e) => onChange(e.target.value)}
    >
      <option value="">{none}</option>
      {CHOICES[of].map((option) => (
        <option key={option} value={option}>
          {choiceText(of, option)}
        </option>
      ))}
    </select>
  );
}

export function Toggle({
  on,
  onChange,
  children,
}: {
  on: boolean;
  onChange: (on: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      className={`btn btn-quiet px-3 ${on ? ON : ""}`}
      aria-pressed={on}
      onClick={() => onChange(!on)}
    >
      {children}
    </button>
  );
}

/** On a phone the filters fold away behind one button, so that the food comes first. */
export function FilterBox({ active, children }: { active: number; children: React.ReactNode }) {
  const [shown, setShown] = useState(false);
  return (
    <>
      <button
        type="button"
        className={`btn btn-quiet justify-self-start sm:hidden ${active ? ON : ""}`}
        aria-expanded={shown}
        aria-controls="filters"
        onClick={() => setShown(!shown)}
      >
        <Icon name="filters" className="size-5" />
        {active ? `Filters (${active})` : "Filters"}
      </button>
      <div
        id="filters"
        role="group"
        aria-label="Filters"
        className={`grid-cols-2 gap-2 sm:flex sm:flex-wrap ${shown ? "grid" : "max-sm:hidden"}`}
      >
        {children}
      </div>
    </>
  );
}

/** Every filter that is on, each with its own way out, and one button for all. */
export function ActiveFilters({
  list,
  onRemove,
  onClear,
}: {
  list: { key: FilterKey; text: string }[];
  onRemove: (key: FilterKey) => void;
  onClear: () => void;
}) {
  if (!list.length) return null;
  return (
    <div
      role="group"
      aria-label={count(list.length, "active filter")}
      className="flex flex-wrap items-center gap-2"
    >
      {list.map(({ key, text }) => (
        <button
          key={key}
          type="button"
          className="btn max-w-full rounded-full bg-leaf-soft px-3.5 text-leaf hover:opacity-85"
          aria-label={`Remove filter ${text}`}
          onClick={() => onRemove(key)}
        >
          <span className="truncate">{text}</span>
          <Icon name="close" className="size-4" />
        </button>
      ))}
      <button
        type="button"
        className="min-h-11 px-2 font-semibold underline underline-offset-4"
        onClick={onClear}
      >
        Clear all
      </button>
    </div>
  );
}

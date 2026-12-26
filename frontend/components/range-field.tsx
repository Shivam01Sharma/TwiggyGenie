"use client";

import { useId } from "react";

/** A slider with its value in words, which screen readers hear as well. */
export function RangeField({
  label,
  text,
  ...input
}: {
  label: string;
  /** The value as it is said, for example "₹1,500". */
  text: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (value: number) => void;
}) {
  const id = useId();
  return (
    <div className="grid gap-0.5">
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="font-semibold">
          {label}
        </label>
        <output htmlFor={id} className="font-display text-xl font-semibold tabular-nums">
          {text}
        </output>
      </div>
      <input
        {...input}
        id={id}
        type="range"
        aria-valuetext={text}
        className="h-11 w-full cursor-pointer accent-leaf"
        onChange={(e) => input.onChange(Number(e.target.value))}
      />
    </div>
  );
}

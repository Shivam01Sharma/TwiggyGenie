"use client";

import { useEffect, useRef } from "react";
import { CITIES, OTHER_CITIES } from "@/lib/cities";

export const servesCity = (city: string) => CITIES.includes(city);

/**
 * Every city of India. Only six have kitchens, so any other choice says so at once and offers
 * those six. The form cannot be sent with it, because the server knows no kitchen there.
 */
export function CityField({
  value,
  onChange,
  hint,
}: {
  value: string;
  onChange: (city: string) => void;
  hint?: string;
}) {
  const select = useRef<HTMLSelectElement>(null);
  const away = value !== "" && !servesCity(value);
  const name = value.split(",")[0]; // "Udaipur, Tripura": two states have one
  useEffect(() => {
    select.current?.setCustomValidity(
      away ? `There are no kitchens in ${name} yet. Choose one of the six cities below.` : "",
    );
  }, [away, name]);
  return (
    <div className="grid gap-2">
      <label className="grid gap-1">
        <span className="font-semibold">City</span>
        <select
          ref={select}
          className="field"
          required
          value={value}
          aria-describedby="city-note"
          onChange={(e) => onChange(e.target.value)}
        >
          <option value="" disabled>
            Choose a city
          </option>
          <optgroup label="Delivering now">
            {CITIES.map((city) => (
              <option key={city}>{city}</option>
            ))}
          </optgroup>
          {Object.entries(OTHER_CITIES).map(([state, cities]) => (
            <optgroup key={state} label={state}>
              {cities.map((city) => (
                <option key={city} value={`${city}, ${state}`}>
                  {city}
                </option>
              ))}
            </optgroup>
          ))}
        </select>
      </label>
      <div id="city-note" role="status" className="empty:hidden">
        {away ? (
          <p className="rounded-lg border-l-4 border-saffron bg-saffron-soft px-3 py-2">
            No kitchens in {name} yet. Pick a city that delivers now to look around:
          </p>
        ) : (
          hint && <p className="text-base text-soft">{hint}</p>
        )}
      </div>
      {away && (
        <div role="group" aria-label="Cities that deliver now" className="flex flex-wrap gap-2">
          {CITIES.map((city) => (
            <button
              key={city}
              type="button"
              className="btn btn-quiet px-3"
              onClick={() => {
                onChange(city);
                select.current?.focus();
              }}
            >
              {city}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

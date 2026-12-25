"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { call, errorOf } from "@/lib/api";
import { ALLERGENS } from "@/lib/format";
import type { ApiError, Me, VegType } from "@/lib/types";
import { Art } from "./art/art";
import { Problem, VegMark } from "./bits";

// The backend's six cities (docs/SPEC.md section 1).
const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];
const DIETS: { id: string; name: string; hint: string; marks: VegType[] }[] = [
  { id: "nonveg", name: "Everything", hint: "Veg, egg and meat", marks: ["veg", "egg", "nonveg"] },
  { id: "eggetarian", name: "Eggetarian", hint: "Veg and egg", marks: ["veg", "egg"] },
  { id: "veg", name: "Vegetarian", hint: "No egg, no meat", marks: ["veg"] },
  { id: "jain", name: "Jain", hint: "Jain-friendly veg only", marks: ["veg"] },
];

type Spot = {
  state: "none" | "finding" | "found" | "denied" | "failed";
  lat?: number;
  lng?: number;
};
const SPOT_TEXT: Record<Spot["state"], string> = {
  none: "Optional. It makes delivery times more accurate.",
  finding: "Finding you…",
  found: "Location found. It is saved together with this form.",
  denied:
    "Your browser blocked the location. That is fine: delivery times are then estimated from the city centre. To share it, allow location for this site in the browser settings.",
  failed:
    "Your location could not be found. Delivery times are then estimated from the city centre.",
};

export function ProfileForm({
  me,
  firstTime = false,
  onSaved,
}: {
  me: Me;
  firstTime?: boolean;
  onSaved?: () => void;
}) {
  const router = useRouter();
  const { profile } = me;
  const [city, setCity] = useState(profile.city ?? "");
  const [address, setAddress] = useState(profile.address_text ?? "");
  const [allergens, setAllergens] = useState(profile.allergens);
  const [unverified, setUnverified] = useState(me.unverified_allergens);
  const [other, setOther] = useState("");
  const [spot, setSpot] = useState<Spot>({ state: "none" });
  const [status, setStatus] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<ApiError | null>(null);
  const custom = allergens.filter((a) => !(a in ALLERGENS));

  function findMe() {
    if (!navigator.geolocation) return setSpot({ state: "failed" });
    setSpot({ state: "finding" });
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => setSpot({ state: "found", lat: coords.latitude, lng: coords.longitude }),
      (problem) =>
        setSpot({ state: problem.code === problem.PERMISSION_DENIED ? "denied" : "failed" }),
      { timeout: 15_000, maximumAge: 60_000 },
    );
  }

  const withOther = () =>
    [...new Set([...allergens, ...other.split(",").map((a) => a.trim())])].filter(Boolean);

  function addOther() {
    setAllergens(withOther());
    setOther("");
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setStatus("saving");
    setError(null);
    try {
      const saved = await call<Me>("profile", "PUT", {
        name: String(data.get("name")).trim() || null,
        city,
        address_text: address,
        diet: data.get("diet"),
        allergens: withOther(), // also what was typed but not yet added: never drop an allergy
        default_budget: Number(data.get("budget")) || null,
        ...(spot.state === "found" && { lat: spot.lat, lng: spot.lng }),
      });
      if (firstTime) return router.push("/");
      setAllergens(saved.profile.allergens);
      setUnverified(saved.unverified_allergens);
      setOther("");
      setSpot({ state: "none" });
      setStatus("saved");
      onSaved?.();
      router.refresh();
    } catch (caught) {
      setError(errorOf(caught));
      setStatus("idle");
    }
  }

  return (
    <form onSubmit={submit} onChange={() => setStatus("idle")} className="grid gap-8">
      <section className="panel grid gap-4 p-4 sm:p-6">
        <Art name="house" className="-mb-2 w-24" />
        <h2 className="text-2xl">Where should food come?</h2>
        <label className="grid gap-1">
          <span className="font-semibold">City</span>
          <select
            className="field"
            required
            value={city}
            onChange={(e) => {
              setCity(e.target.value);
              // The old street belongs to the old city; the backend drops it for the same reason.
              if (city) setAddress("");
              setSpot({ state: "none" });
            }}
          >
            <option value="" disabled>
              Choose a city
            </option>
            {CITIES.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label className="grid gap-1">
          <span className="font-semibold">Delivery address</span>
          <textarea
            className="field"
            rows={2}
            required
            maxLength={300}
            autoComplete="street-address"
            placeholder="Flat, building, street, area"
            value={address}
            onChange={(e) => setAddress(e.target.value.replace(/\n/g, " "))}
          />
        </label>
        <div className="grid justify-items-start gap-2">
          <button
            type="button"
            className="btn btn-quiet"
            onClick={findMe}
            disabled={spot.state === "finding"}
          >
            Use my current location
          </button>
          <p role="status" className="text-base text-soft">
            {SPOT_TEXT[spot.state]}
          </p>
        </div>
      </section>

      <fieldset className="panel grid gap-3 p-4 sm:p-6">
        <legend className="sr-only">What do you eat?</legend>
        <Art name="healthy" className="-mb-1 w-24" />
        <p aria-hidden="true" className="font-display text-2xl font-semibold">
          What do you eat?
        </p>
        <div className="grid gap-2 sm:grid-cols-2">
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
                defaultChecked={profile.diet === diet.id}
                className="size-5 accent-leaf"
              />
              <span className="grow">
                <span className="block font-semibold">{diet.name}</span>
                <span className="block text-base text-soft">{diet.hint}</span>
              </span>
              <span className="flex gap-1" aria-hidden="true">
                {diet.marks.map((mark) => (
                  <VegMark key={mark} type={mark} />
                ))}
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset className="panel grid gap-3 p-4 sm:p-6">
        <legend className="sr-only">Any allergies?</legend>
        <Art name="craving" className="-mb-1 w-24" />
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
                checked={allergens.includes(id)}
                onChange={(e) =>
                  setAllergens(
                    e.target.checked ? [...allergens, id] : allergens.filter((a) => a !== id),
                  )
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
            className="btn btn-quiet"
            onClick={addOther}
            disabled={!other.trim()}
          >
            Add
          </button>
        </div>
        {unverified.length > 0 && (
          <p className="rounded-lg border-l-4 border-saffron bg-saffron-soft px-3 py-2">
            The menus do not list {unverified.join(", ")}. Genie can only check dish names for it,
            so ask the restaurant too.
          </p>
        )}
      </fieldset>

      <section className="panel grid gap-4 p-4 sm:grid-cols-2 sm:p-6">
        <label className="grid content-start gap-1">
          <span className="font-semibold">
            Usual budget per order <span className="font-normal text-soft">(optional)</span>
          </span>
          <span className="flex items-center gap-2">
            <span aria-hidden="true">₹</span>
            <input
              className="field"
              name="budget"
              type="number"
              inputMode="numeric"
              min={1}
              max={1_000_000}
              step={1}
              defaultValue={profile.default_budget ?? ""}
              aria-describedby="budget-hint"
            />
          </span>
          <span id="budget-hint" className="text-base text-soft">
            Genie warns you above this amount.
          </span>
        </label>
        <label className="grid content-start gap-1">
          <span className="font-semibold">
            Name <span className="font-normal text-soft">(optional)</span>
          </span>
          <input
            className="field"
            name="name"
            autoComplete="name"
            maxLength={100}
            defaultValue={profile.name ?? ""}
          />
        </label>
      </section>

      <Problem error={error} />
      <div className="flex items-center gap-4">
        <button className="btn btn-main" disabled={status === "saving"}>
          {status === "saving" ? "Saving…" : firstTime ? "Start ordering" : "Save changes"}
        </button>
        <span role="status" className="text-leaf">
          {status === "saved" && "Saved"}
        </span>
      </div>
    </form>
  );
}

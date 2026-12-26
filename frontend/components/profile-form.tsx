"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { call, errorOf, restartAt } from "@/lib/api";
import type { nextPage } from "@/lib/app-request";
import type { ApiError, Me } from "@/lib/types";
import { Art } from "./art/art";
import { Problem } from "./bits";
import { AllergyField, CITIES, DietField, useAllergens } from "./food-fields";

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
  next = "/",
  onSaved,
}: {
  me: Me;
  firstTime?: boolean;
  /** Where to go after the first time. */
  next?: ReturnType<typeof nextPage>;
  onSaved?: () => void;
}) {
  const router = useRouter();
  const { profile } = me;
  const [city, setCity] = useState(profile.city ?? "");
  const [address, setAddress] = useState(profile.address_text ?? "");
  const allergens = useAllergens(profile.allergens);
  const [unverified, setUnverified] = useState(me.unverified_allergens);
  const [spot, setSpot] = useState<Spot>({ state: "none" });
  const [status, setStatus] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<ApiError | null>(null);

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
        allergens: allergens.all,
        default_budget: Number(data.get("budget")) || null,
        ...(spot.state === "found" && { lat: spot.lat, lng: spot.lng }),
      });
      if (firstTime) return restartAt(next);
      allergens.reset(saved.profile.allergens);
      setUnverified(saved.unverified_allergens);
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
      <section className="card grid gap-4">
        <Art name="house" className="-mb-2 w-24" />
        <h2 className="text-2xl">Where should the food go?</h2>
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

      <DietField initial={profile.diet} />

      <AllergyField value={allergens}>
        {unverified.length > 0 && (
          <p className="rounded-lg border-l-4 border-saffron bg-saffron-soft px-3 py-2">
            The menus do not list {unverified.join(", ")}. Genie can only check dish names for it,
            so ask the restaurant too.
          </p>
        )}
      </AllergyField>

      <section className="card grid gap-4 sm:grid-cols-2">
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
            Above this amount Genie asks you twice before it orders.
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
          {status === "saving" ? "Saving…" : firstTime ? (next === "/" ? "Start ordering" : "Save and continue") : "Save changes"}
        </button>
        <span role="status" className="text-leaf">
          {status === "saved" && "Saved"}
        </span>
      </div>
    </form>
  );
}

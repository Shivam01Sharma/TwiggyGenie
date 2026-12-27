"use client";

import Link from "next/link";
import { useState } from "react";
import { errorOf, request, restartAt } from "@/lib/api";
import { useHydrated } from "@/lib/hydrated";
import { useSlow } from "@/lib/motion";
import type { ApiError } from "@/lib/types";
import { Bowl, Problem } from "./bits";
import { CityField } from "./city-field";
import { AllergyField, DietField, useAllergens } from "./food-fields";

export function GuestForm() {
  const allergens = useAllergens();
  const [city, setCity] = useState("");
  const [busy, setBusy] = useState(false);
  const ready = useHydrated();
  const [error, setError] = useState<ApiError | null>(null);
  const slow = useSlow(busy, 4000);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await request("/api/session/guest", {
        method: "POST",
        json: { city, diet: data.get("diet"), allergens: allergens.all },
      });
      restartAt("/");
    } catch (caught) {
      setError(errorOf(caught));
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-5">
      <div className="grid gap-2">
        <h1 className="text-3xl">Try without an account</h1>
        <p className="text-soft">
          No email needed to look around, ask Genie and fill a cart. You log in when you order, and
          your cart comes with you.
        </p>
      </div>
      <CityField
        value={city}
        onChange={setCity}
        hint="Orders go to the city centre until you add an address in your profile."
      />
      <DietField compact />
      <AllergyField value={allergens} compact />
      <Problem error={error} />
      <button className="btn btn-main" disabled={busy || !ready}>
        {busy ? "Starting…" : "Start as a guest"}
      </button>
      <div role="status">
        {slow && (
          <p className="flex items-center gap-3 rounded-2xl bg-saffron-soft p-3">
            <Bowl busy className="w-10 shrink-0" />
            The server is waking up. This can take about a minute.
          </p>
        )}
      </div>
      <p className="text-soft">
        Ready to order?{" "}
        <Link className="inline-block py-2.5 font-semibold text-leaf underline underline-offset-4" href="/signup">
          Create an account
        </Link>
      </p>
    </form>
  );
}

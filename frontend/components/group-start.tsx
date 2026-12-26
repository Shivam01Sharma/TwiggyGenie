"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { call, errorOf } from "@/lib/api";
import { useHydrated } from "@/lib/hydrated";
import type { ApiError, Group, GroupSummary, Restaurant } from "@/lib/types";
import { DishArt } from "./art/art";
import { Bowl, Problem } from "./bits";
import { keepLink, LinkMinutes } from "./group-link";

type Found = { restaurants: Restaurant[]; message: string };

/** The host chooses one restaurant for everybody. */
export function GroupStart({ name }: { name: string | null }) {
  const router = useRouter();
  const [asked, setAsked] = useState("");
  const [found, setFound] = useState<Found | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ready = useHydrated();
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    let gone = false;
    const query = asked ? `&query=${encodeURIComponent(asked)}` : "";
    call<Found>(`restaurants?limit=9${query}`).then(
      (value) => {
        if (gone) return;
        setFound(value);
        setChosen(null);
        setError(null);
      },
      (caught) => !gone && setError(errorOf(caught)),
    );
    return () => {
      gone = true;
    };
  }, [asked]);

  async function start(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const { group, link_token } = await call<{ group: Group; link_token: string }>(
        "groups",
        "POST",
        {
          restaurant_id: chosen,
          name: data.get("name"),
          expires_in_minutes: Number(data.get("minutes")),
        },
      );
      keepLink(group.id, link_token);
      router.push(`/group/${group.id}`);
    } catch (caught) {
      setError(errorOf(caught));
      setBusy(false);
    }
  }

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-5">
      <form
        role="search"
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setAsked(String(new FormData(e.currentTarget).get("query")).trim());
        }}
      >
        <label className="grid min-w-0 grow gap-1">
          <span className="font-semibold">Find a restaurant or a dish</span>
          <input className="field" name="query" maxLength={100} placeholder="For example biryani" />
        </label>
        <button className="btn btn-quiet min-h-12">Search</button>
      </form>
      <form onSubmit={start} className="grid grid-cols-[minmax(0,1fr)] gap-5">
        <fieldset className="grid grid-cols-[minmax(0,1fr)] gap-3">
          <legend className="mb-3 text-2xl font-semibold [font-family:var(--font-display)]">
            Open now in your city
          </legend>
          {!found && !error && (
            <p className="flex items-center gap-3 text-soft">
              <Bowl busy className="w-11" /> Looking around…
            </p>
          )}
          {found && !found.restaurants.length && <p role="status">{found.message}</p>}
          <div className="grid grid-cols-[minmax(0,1fr)] gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {found?.restaurants.map((r) => (
              <label
                key={r.id}
                className="flex items-center gap-3 rounded-[18px] border border-line bg-card py-2 pr-4 pl-3 has-checked:border-leaf has-checked:bg-leaf-soft"
              >
                <input
                  type="radio"
                  name="restaurant"
                  className="size-5 shrink-0 accent-leaf"
                  required
                  checked={chosen === r.id}
                  onChange={() => setChosen(r.id)}
                />
                <DishArt dish="" cuisine={r.cuisine} className="w-14 shrink-0" />
                <span className="min-w-0">
                  <span className="block leading-tight font-semibold">{r.name}</span>
                  <span className="block text-base text-soft">
                    {r.cuisine}, rated {r.rating}
                  </span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="grid gap-1">
            <span className="font-semibold">Your name, as friends will see it</span>
            <input
              className="field"
              name="name"
              required
              maxLength={40}
              autoComplete="given-name"
              defaultValue={name?.slice(0, 40) ?? ""}
            />
          </label>
          <LinkMinutes />
        </div>
        <Problem error={error} />
        <button className="btn btn-main justify-self-start" disabled={busy || !ready}>
          {busy ? "Starting…" : "Start and get the link"}
        </button>
      </form>
    </div>
  );
}

/** Group orders from before. */
export function PastGroups({ groups }: { groups: GroupSummary[] }) {
  if (!groups.length) return null;
  return (
    <section className="grid gap-3" aria-labelledby="past-groups">
      <h2 id="past-groups" className="text-2xl">
        Earlier group orders
      </h2>
      <ul className="grid gap-2">
        {groups.map((g) => (
          <li key={g.id}>
            <a
              className="btn btn-quiet h-full w-full justify-between text-left"
              href={`/group/${g.id}`}
            >
              {g.restaurant_name}
              <span className="font-normal text-soft">
                {g.status === "ordered" ? "Ordered" : "Closed"}
              </span>
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}

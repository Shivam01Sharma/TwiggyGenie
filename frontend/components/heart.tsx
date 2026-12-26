"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { call, errorOf } from "@/lib/api";
import { useHydrated } from "@/lib/hydrated";
import { say } from "@/lib/toast";
import type { FavouriteIds } from "@/lib/types";
import { Icon } from "./icons";

type Kind = "dishes" | "restaurants";
type Hearts = {
  ids: Record<Kind, string[]> | null;
  toggle: (kind: Kind, id: string, on: boolean) => Promise<void>;
};
const Context = createContext<Hearts | null>(null);

const byKind = ({ dish_ids, restaurant_ids }: FavouriteIds) => ({
  dishes: dish_ids,
  restaurants: restaurant_ids,
});

/** Which dishes and restaurants are favourites, once for all the hearts of the app. */
export function HeartsProvider({ children }: { children: React.ReactNode }) {
  const [ids, setIds] = useState<Hearts["ids"]>(null);
  const load = useCallback(
    () => call<FavouriteIds>("favourites/ids").then((found) => setIds(byKind(found))),
    [],
  );
  useEffect(() => void load().catch(() => {}), [load]);

  const toggle = useCallback(
    async (kind: Kind, id: string, on: boolean) => {
      // At once, and corrected if the server does not agree.
      setIds((old) => {
        if (!old) return old;
        const others = old[kind].filter((one) => one !== id);
        return { ...old, [kind]: on ? [id, ...others] : others };
      });
      try {
        await call(`favourites/${kind}/${id}`, on ? "PUT" : "DELETE");
      } catch (error) {
        say({ title: "Favourite not saved", text: errorOf(error).message });
        await load().catch(() => {});
      }
    },
    [load],
  );
  const value = useMemo(() => ({ ids, toggle }), [ids, toggle]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

/** Over a picture, unless `className` puts it elsewhere. */
export function Heart({
  kind,
  id,
  name,
  className = "",
}: {
  kind: Kind;
  id: string;
  name: string;
  className?: string;
}) {
  const hearts = useContext(Context);
  const ids = useHydrated() ? hearts?.ids : null;
  if (!hearts) return null;
  const on = ids?.[kind].includes(id) ?? false;
  return (
    <button
      type="button"
      className={`heart absolute z-1 grid size-11 place-items-center ${className}`}
      aria-label={`${name}, favourite`}
      aria-pressed={on}
      disabled={!ids}
      onClick={() => void hearts.toggle(kind, id, !on)}
    >
      <span className="grid size-9 place-items-center rounded-full bg-card">
        <Icon name="heart" className="size-5.5" />
      </span>
    </button>
  );
}

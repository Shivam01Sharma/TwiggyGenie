"use client";

import { useCallback, useRef, useState } from "react";
import { errorOf, pageError, request } from "@/lib/api";
import { useHydrated } from "@/lib/hydrated";
import { allergenName, rupees, STATUS, time, inWords } from "@/lib/format";
import type { ApiError, Group, GroupLink, Menu } from "@/lib/types";
import { myself, people, useGroup } from "@/lib/use-group";
import { Art, DishArt } from "./art/art";
import { Notices, Problem } from "./bits";
import { AllergyField, DietField, useAllergens } from "./food-fields";
import { GroupBoard } from "./group-board";
import { GroupMenu } from "./group-menu";
import { CountingTotal } from "./motion";

const DIETS: Record<string, string> = {
  nonveg: "Everything",
  eggetarian: "Eggetarian",
  veg: "Vegetarian",
  jain: "Jain",
};

/** A friend's whole visit: join, choose, and see the order through. */
export function FriendVisit({
  link,
  about,
  joined,
}: {
  link: string;
  /** Null once the link is off for newcomers, while somebody who joined may still look. */
  about: GroupLink | null;
  joined: Group | null;
}) {
  const [group, setGroup] = useState(joined);
  const [note, setNote] = useState<ApiError | null>(null);
  const base = `/api/g/${encodeURIComponent(link)}`;
  if (group) {
    return (
      <Room
        base={base}
        first={group}
        onOut={(why) => {
          setNote(why);
          setGroup(null);
        }}
      />
    );
  }
  // Removed by the host, or the cookie is gone: the link still works for a new start.
  if (about && (!note || note.code === "UNAUTHORIZED")) {
    return <JoinForm base={base} about={about} note={note} onJoined={setGroup} />;
  }
  return <Over error={note} />;
}

export function Over({ error }: { error: ApiError | null }) {
  return (
    <main className="mx-auto grid max-w-md justify-items-start gap-4 px-4 py-12">
      <Art name="shut" className="w-40" />
      <h1 className="text-4xl">{error?.message ?? "This group order is over."}</h1>
      {error?.suggestion && <p className="text-soft">{error.suggestion}</p>}
      <button className="btn btn-quiet" onClick={() => window.location.reload()}>
        Try again
      </button>
    </main>
  );
}

function JoinForm({
  base,
  about,
  note,
  onJoined,
}: {
  base: string;
  about: GroupLink;
  note: ApiError | null;
  onJoined: (group: Group) => void;
}) {
  const allergens = useAllergens();
  const [busy, setBusy] = useState(false);
  const ready = useHydrated();
  const [error, setError] = useState<ApiError | null>(null);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const response = await request(`${base}/join`, {
        method: "POST",
        json: { name: data.get("name"), diet: data.get("diet"), allergens: allergens.all },
      });
      onJoined(await response.json());
      window.scrollTo(0, 0);
    } catch (caught) {
      setError(pageError(errorOf(caught)));
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-xl px-4 py-6 sm:py-10">
      <form onSubmit={submit} className="grid grid-cols-[minmax(0,1fr)] gap-5">
        <header className="flex items-center gap-4">
          <div className="min-w-0 grow">
            <h1 className="text-3xl wrap-anywhere sm:text-4xl">
              {about.host_name} is ordering from {about.restaurant.name}
            </h1>
            <p className="mt-1 text-soft">
              Add your own dishes until {time(about.expires_at).replace(/\s/, "\u00a0")}. No account
              needed.
            </p>
          </div>
          <DishArt dish="" cuisine={about.restaurant.cuisine} className="w-24 shrink-0" />
        </header>
        {note && (
          <Notices
            list={[
              { code: note.code, message: "You are not in this group now. You can join again." },
            ]}
          />
        )}
        <label className="grid gap-1">
          <span className="font-semibold">Your name</span>
          <input
            className="field"
            name="name"
            required
            maxLength={40}
            autoComplete="given-name"
            enterKeyHint="next"
            aria-describedby="name-hint"
          />
          <span id="name-hint" className="text-base text-soft">
            Everybody in the group sees it next to your dishes.
          </span>
        </label>
        <DietField />
        <AllergyField value={allergens}>
          <p className="text-base text-soft">
            {about.host_name} sees when one of your dishes does not fit your diet or allergies.
            Other friends do not see why.
          </p>
        </AllergyField>
        <Problem error={error} />
        <button className="btn btn-main min-h-12" disabled={busy || !ready}>
          {busy ? "Joining…" : "Join and choose dishes"}
        </button>
      </form>
    </main>
  );
}

function Room({
  base,
  first,
  onOut,
}: {
  base: string;
  first: Group;
  onOut: (why: ApiError) => void;
}) {
  const { group, show, live, ended, news } = useGroup(base, first);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const sheet = useRef<HTMLDialogElement>(null);
  const rulesDialog = useRef<HTMLDialogElement>(null);
  const load = useCallback(
    () => request(`${base}/menu`).then((r) => r.json() as Promise<Menu>),
    [base],
  );
  const me = myself(group);
  const host = group.members[0];
  const open = group.status === "open";
  const rules = group.your_rules!;

  async function run(path: string, method: string, json?: unknown): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      show(await (await request(`${base}/${path}`, { method, json })).json());
      return true;
    } catch (caught) {
      const why = pageError(errorOf(caught));
      if (OUT.includes(why.code)) onOut(why);
      else setError(why);
      return false;
    } finally {
      setBusy(false);
    }
  }
  if (ended && open) {
    return ended.code === "UNAUTHORIZED" ? (
      <Leave why={ended} onOut={onOut} />
    ) : (
      <Over error={ended} />
    );
  }

  const board = <GroupBoard group={group} busy={busy} />;
  const mine = me.items.reduce((sum, item) => sum + item.quantity, 0);
  const mustGo = me.items.filter((item) => item.blocked);
  return (
    <>
      <p className="sr-only" aria-live="polite">
        {news}
      </p>
      <main className="wrap grid grid-cols-[minmax(0,1fr)] items-start gap-6 pt-6 pb-10 lg:grid-cols-[minmax(0,1fr)_23rem]">
        <div className="grid grid-cols-[minmax(0,1fr)] gap-5">
          <header className="grid gap-1">
            <h1 className="text-3xl wrap-anywhere sm:text-4xl">
              {open ? group.restaurant.name : `${host.name} has ordered`}
            </h1>
            <p className="text-soft">
              {open
                ? `${host.name} orders for everybody. Choose until ${time(group.link_expires_at).replace(/\s/, "\u00a0")}.`
                : `From ${group.restaurant.name}.`}
              {open && !live && " Connecting…"}
            </p>
          </header>
          {open ? (
            <>
              <div className="flex flex-wrap items-center gap-x-3 rounded-2xl bg-leaf-soft py-1 pr-1 pl-4">
                <p className="min-w-0 grow basis-48 py-1.5 wrap-anywhere">
                  <span className="font-semibold">{DIETS[rules.diet]}</span>
                  {rules.allergens.length > 0 &&
                    `, no ${rules.allergens.map((a) => allergenName(a).toLowerCase()).join(", ")}`}
                </p>
                <button className="btn text-leaf" onClick={() => rulesDialog.current?.showModal()}>
                  Change
                </button>
              </div>
              <Notices list={group.warnings} />
              {mustGo.map((item) => (
                <div
                  key={item.dish_id}
                  role="alert"
                  className="grid gap-2 rounded-lg border-l-4 border-alert bg-alert-soft px-3 py-2"
                >
                  {item.blocked_reasons.map((reason) => (
                    <p key={reason.message}>{inWords(reason.message)}</p>
                  ))}
                  <button
                    className="btn btn-quiet justify-self-start"
                    disabled={busy}
                    onClick={() => run(`items/${item.dish_id}`, "DELETE")}
                  >
                    Take back {item.name}
                  </button>
                </div>
              ))}
              <Problem error={error} />
              <h2 className="sr-only">Menu</h2>
              <GroupMenu
                load={load}
                rules={JSON.stringify([rules, group.restaurant.is_open])}
                me={me}
                busy={busy}
                shut={!group.restaurant.is_open}
                onSet={(dish, quantity) =>
                  run("items", "POST", { dish_id: dish.id, quantity, mode: "set" })
                }
              />
            </>
          ) : (
            <Ordered group={group} share={me.share} />
          )}
        </div>
        <aside
          aria-label="Who has what"
          className={`${open ? "hidden lg:block" : ""} lg:sticky lg:top-20`}
        >
          <div className="card">
            <h2 className="mb-3 text-2xl">Who has what</h2>
            {board}
          </div>
        </aside>
      </main>

      {open && (
        <div className="sticky bottom-0 z-20 border-t border-line bg-page px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] lg:hidden">
          <button
            data-cart
            className="flex min-h-14 w-full items-center gap-3 rounded-2xl bg-leaf px-4 py-2 text-left text-on-leaf"
            onClick={() => sheet.current?.showModal()}
          >
            <span className="min-w-0 grow leading-tight">
              <span className="block text-base">
                {mine ? `Your ${mine === 1 ? "dish" : `${mine} dishes`}` : "Nothing chosen yet"}
              </span>
              <span className="font-display text-2xl font-semibold">
                <CountingTotal value={me.share} />
              </span>
            </span>
            <span className="text-right leading-tight">
              <span className="block text-base">{people(group)}</span>
              <span className="font-semibold underline underline-offset-4">See everyone</span>
            </span>
          </button>
        </div>
      )}
      <dialog
        ref={sheet}
        aria-label="Who has what"
        className="sheet overflow-y-auto rounded-t-3xl bg-card p-5 text-ink lg:hidden"
        onClick={(e) => e.target === e.currentTarget && e.currentTarget.close()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-2xl">Who has what</h2>
          <button className="btn btn-quiet" onClick={() => sheet.current?.close()}>
            Close
          </button>
        </div>
        {board}
        <p className="mt-4 text-soft">
          Nothing more to do. {host.name} checks the bill and orders for everybody.
        </p>
      </dialog>
      <dialog
        ref={rulesDialog}
        aria-label="Your diet and allergies"
        className="ask m-auto max-h-[90dvh] w-[min(36rem,calc(100%-1.5rem))] overflow-y-auto rounded-3xl bg-page p-4 text-ink sm:p-6"
      >
        <RulesForm
          key={JSON.stringify(rules)}
          rules={rules}
          busy={busy}
          error={error}
          onCancel={() => rulesDialog.current?.close()}
          onSave={async (next) => {
            if (await run("me", "PUT", next)) rulesDialog.current?.close();
          }}
        />
      </dialog>
    </>
  );
}

/** What ends the visit, as opposed to a dish that was refused. */
const OUT = ["UNAUTHORIZED", "LINK_EXPIRED", "LINK_REVOKED"];

function Leave({ why, onOut }: { why: ApiError; onOut: (why: ApiError) => void }) {
  return (
    <main className="mx-auto grid max-w-md justify-items-start gap-4 px-4 py-12">
      <Art name="shut" className="w-40" />
      <h1 className="text-4xl">The host took you out of this group.</h1>
      <p className="text-soft">Your dishes went with you. If that was a mistake, join again.</p>
      <button className="btn btn-main" onClick={() => onOut(why)}>
        Join again
      </button>
    </main>
  );
}

function RulesForm({
  rules,
  busy,
  error,
  onSave,
  onCancel,
}: {
  rules: { diet: string; allergens: string[] };
  busy: boolean;
  error: ApiError | null;
  onSave: (rules: { diet: string; allergens: string[] }) => void;
  onCancel: () => void;
}) {
  const allergens = useAllergens(rules.allergens);
  return (
    <form
      className="grid grid-cols-[minmax(0,1fr)] gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        const diet = String(new FormData(event.currentTarget).get("diet"));
        onSave({ diet, allergens: allergens.all });
      }}
    >
      <DietField initial={rules.diet} />
      <AllergyField value={allergens} />
      <Problem error={error} />
      <div className="flex flex-wrap gap-2">
        <button className="btn btn-main grow" disabled={busy}>
          {busy ? "Saving…" : "Save"}
        </button>
        <button type="button" className="btn btn-quiet grow" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

/** After the host has ordered. Friends never see the address or the arrival time. */
function Ordered({ group, share }: { group: Group; share: number }) {
  const status = group.order_status ?? "PLACED";
  return (
    <section className="panel grid justify-items-start gap-2 p-5" aria-label="The order">
      <Art name={status === "CANCELLED" ? "shut" : "scooter"} className="w-36" />
      <div role="status">
        <h2 key={status} className="step-in text-3xl">
          {status === "CANCELLED" ? "Order cancelled" : STATUS[status]}
        </h2>
      </div>
      <p>
        Your share is <strong className="tabular-nums">{rupees(share)}</strong> of{" "}
        {rupees(group.total)}.
      </p>
      <p className="text-soft">This page follows the order by itself.</p>
    </section>
  );
}

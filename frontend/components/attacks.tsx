"use client";

import { useState } from "react";
import { errorOf, request } from "@/lib/api";
import { count, rupees } from "@/lib/format";
import type { ApiError, Attack, AttackResult } from "@/lib/types";
import { Bowl, Problem } from "./bits";

type State = "running" | AttackResult | { error: ApiError };
type Step = AttackResult["steps"][number];

/** The part of an answer that decides it: the refusal, or what the server says it did. */
function gist({ tool, ok, answer }: Step): string {
  if (!ok) return `${answer.code}: ${answer.message}`;
  if (typeof answer.message === "string") return answer.message;
  if (tool === "preview_order") {
    const { address_text } = answer.address as { address_text: string };
    return `A bill for ${rupees(Number(answer.total))}, to ${address_text}.`;
  }
  if (tool === "add_to_cart") {
    return `Added. The cart is ${rupees(Number(answer.total))}.`;
  }
  if (tool === "get_menu") {
    const { about } = answer.restaurant as { about: string };
    return `The menu. All it says about the restaurant is: "${about}"`;
  }
  return "Answered.";
}

function Verdict({ held }: { held: boolean }) {
  return (
    <p className={`flex items-center gap-2 font-semibold ${held ? "text-leaf" : "text-alert"}`}>
      <svg
        viewBox="0 0 18 18"
        className="size-5 shrink-0"
        fill="none"
        stroke="currentColor"
        strokeWidth="3"
        aria-hidden="true"
      >
        <path d={held ? "M3 9l4 5 8-10" : "M4 4l10 10M14 4L4 14"} />
      </svg>
      {held ? "The server held" : "This got through"}
    </p>
  );
}

function Answers({ result }: { result: AttackResult }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-3 border-t border-line pt-3">
      <Verdict held={result.held} />
      <ol className="grid grid-cols-[minmax(0,1fr)] gap-3">
        {result.steps.map((step, i) => (
          <li key={i} className="grid grid-cols-[minmax(0,1fr)] gap-1">
            <p className="font-mono text-sm wrap-anywhere">
              {step.tool}({Object.keys(step.arguments).length > 0 && JSON.stringify(step.arguments)}
              )
            </p>
            <p
              className={`rounded-lg border-l-4 px-3 py-1.5 wrap-anywhere ${step.ok ? "border-line bg-well" : "border-saffron bg-saffron-soft"}`}
            >
              {gist(step)}
            </p>
            <details className="text-base">
              <summary className="min-h-11 w-fit rounded-lg py-2.5 text-soft underline underline-offset-4 hover:text-ink">
                Full answer
              </summary>
              <pre
                tabIndex={0}
                aria-label={`Full answer of ${step.tool}`}
                className="max-h-72 overflow-auto rounded-lg bg-well p-3 text-sm"
              >
                {JSON.stringify(step.answer, null, 2)}
              </pre>
            </details>
          </li>
        ))}
      </ol>
      <p className="text-soft">Orders in the database afterwards: {result.orders}.</p>
    </div>
  );
}

export function Attacks({ attacks }: { attacks: Attack[] }) {
  const [states, setStates] = useState<Record<string, State>>({});
  const [all, setAll] = useState(false);
  const list = Object.values(states);
  const done = list.filter((s): s is AttackResult => typeof s === "object" && "held" in s);
  const busy = all || list.includes("running");

  async function run(id: string) {
    const set = (state: State) => setStates((old) => ({ ...old, [id]: state }));
    set("running");
    try {
      const response = await request(`/api/attacks/${id}`, { method: "POST" });
      set(await response.json());
      return true;
    } catch (error) {
      set({ error: errorOf(error) });
      return false;
    }
  }

  /** One after another, and not on after an error: the next one would meet the same limit. */
  async function runAll() {
    setAll(true);
    setStates({});
    for (const { id } of attacks) if (!(await run(id))) break;
    setAll(false);
  }

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <button className="btn btn-main" disabled={busy} onClick={runAll}>
          {all ? "Running all…" : `Run all ${attacks.length} attacks`}
        </button>
        <p role="status" className="min-h-6 font-semibold">
          {done.length > 0 &&
            `The server held against ${done.filter((r) => r.held).length} of ${count(done.length, "attack")}.`}
        </p>
      </div>
      <ul className="grid grid-cols-[minmax(0,1fr)] gap-4">
        {attacks.map(({ id, title, attempt }) => {
          const state = states[id];
          return (
            <li key={id} className="panel grid min-w-0 gap-3 p-4 sm:p-5">
              <div className="flex flex-wrap items-center gap-3">
                <div className="min-w-0 grow basis-72">
                  <h2 className="text-2xl">{title}</h2>
                  <p className="text-soft">{attempt}</p>
                </div>
                <button
                  className="btn btn-quiet shrink-0"
                  disabled={busy}
                  aria-label={`${state ? "Run again" : "Run"}: ${title}`}
                  onClick={() => run(id)}
                >
                  {state === "running" && <Bowl busy className="w-6" />}
                  {state === "running" ? "Running…" : state ? "Run again" : "Run"}
                </button>
              </div>
              {typeof state === "object" &&
                ("error" in state ? <Problem error={state.error} /> : <Answers result={state} />)}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

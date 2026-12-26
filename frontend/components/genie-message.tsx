"use client";

import Markdown from "react-markdown";
import { count, STATUS, toolLabel, withCommas } from "@/lib/format";
import { useState } from "react";
import { useSlow } from "@/lib/motion";
import type { ApiError, FirstPreview, GenieMessage, ToolStep } from "@/lib/types";
import { Art } from "./art/art";
import { Bowl } from "./bits";
import { DishCards } from "./dish-cards";
import { useGenie } from "./genie-provider";
import { OrderCard } from "./order-card";
import { type Outcome, PreviewCard } from "./preview-card";

const seconds = (ms: number) => (ms < 100 ? "under 0.1 s" : `${(ms / 1000).toFixed(1)} s`);

/** What Genie found out so far, one ticked line per fact of a real result. */
function Steps({ tools, live }: { tools: ToolStep[]; live: boolean }) {
  const facts = tools.flatMap((tool) =>
    (tool.facts ?? []).map((text, i) => ({ key: `${tool.id}-${i}`, text, delay: i * 180 })),
  );
  const current = live ? tools.find((t) => t.ok === undefined) : undefined;
  if (!facts.length && !current) return null;
  return (
    <ul className="grid gap-1 text-soft">
      {facts.map(({ key, text, delay }) => (
        <li
          key={key}
          className="step-in flex items-start gap-2"
          style={{ animationDelay: `${delay}ms` }}
        >
          <svg viewBox="0 0 18 18" className="mt-1 size-4.5 shrink-0" aria-hidden="true">
            <path
              className="tick"
              style={{ transformOrigin: "9px 9px", animationDelay: `${delay + 150}ms` }}
              d="M3 9l4 5 8-10"
              fill="none"
              stroke="var(--veg)"
              strokeWidth="3"
            />
          </svg>
          {text}
        </li>
      ))}
      {current && <li>{toolLabel(current.name, true)}…</li>}
    </ul>
  );
}

function Trace({ tools, live }: { tools: ToolStep[]; live: boolean }) {
  if (!tools.length || live) return null;
  const total = tools.reduce((sum, t) => sum + (t.ms ?? 0), 0);
  return (
    <details className="group max-w-lg text-base">
      <summary className="flex min-h-11 w-fit list-none items-center gap-2 rounded-lg px-1 text-soft hover:text-ink">
        <span aria-hidden="true" className="transition-transform group-open:rotate-90">
          ›
        </span>
        How Genie did it: {count(tools.length, "step")} in {seconds(total)}
      </summary>
      <ol className="mt-1 grid gap-3 border-l-2 border-line py-1 pl-4">
        {tools.map((tool) => (
          <li key={tool.id}>
            <p className="flex justify-between gap-3">
              <span className="font-semibold">{toolLabel(tool.name, tool.ok === undefined)}</span>
              {tool.ms !== undefined && (
                <span className="shrink-0 text-soft tabular-nums">{seconds(tool.ms)}</span>
              )}
            </p>
            {tool.inputs.length > 0 && <p className="text-soft">{tool.inputs.join(", ")}</p>}
            {tool.summary && (
              <p className={tool.ok ? "" : "text-alert"}>
                {tool.ok ? "" : "Not done: "}
                {tool.summary}
              </p>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}

const BUSY = ["LLM_BUSY", "RATE_LIMITED", "CONVERSATION_BUSY"];
const ASLEEP = "BACKEND_UNREACHABLE";

function Failure({
  error,
  ordered,
  confirming,
  onRetry,
}: {
  error: ApiError;
  ordered: boolean;
  confirming: boolean;
  onRetry?: () => void;
}) {
  const busy = BUSY.includes(error.code);
  const asleep = error.code === ASLEEP;
  return (
    <div
      role="alert"
      className={`grid max-w-lg grid-cols-[4.5rem_minmax(0,1fr)] items-center gap-x-4 gap-y-3 rounded-2xl p-4 ${
        busy || asleep ? "bg-saffron-soft" : "bg-alert-soft"
      }`}
    >
      <Art name={busy ? "tickets" : asleep ? "stove" : "shut"} />
      <div>
        <p className="font-display text-lg font-semibold">
          {busy ? "Genie is busy, try again" : asleep ? "The server is waking up" : error.message}
        </p>
        <p>
          {ordered
            ? "Your order was placed. You can follow it here."
            : error.code === "RATE_LIMITED"
              ? error.suggestion
              : confirming
                ? "Nothing was ordered. Genie will show the preview again, so you can confirm it."
                : busy
                  ? "The AI service is at its limit for the moment. Your cart is safe."
                  : asleep
                    ? "This can take about a minute. Your cart and orders are safe."
                    : error.suggestion}
        </p>
      </div>
      {onRetry && !ordered && (
        <button className="btn btn-quiet col-start-2 justify-self-start" onClick={onRetry}>
          {confirming ? "Show the preview again" : "Try again"}
        </button>
      )}
    </div>
  );
}

export function GenieReply({
  message,
  latest,
  confirming,
  outcome,
  firstBill,
  isLastCardOf,
  onRetry,
  onEdit,
}: {
  message: GenieMessage;
  /** What became of this message's bill. */
  outcome: Outcome;
  firstBill: FirstPreview | null;
  /** An order has one live card in the chat: the newest. */
  isLastCardOf: (orderId: string) => boolean;
  /** This answers a Confirm button. A failed one is never repeated, only previewed again. */
  confirming: boolean;
  latest: boolean;
  onRetry: () => void;
  onEdit: () => void;
}) {
  const { orders } = useGenie();
  const live = message.status === "streaming";
  const [fresh] = useState(live); // written now, not loaded from an earlier visit
  const text = message.text.trim();
  const waiting = live && !text && !message.tools.some((t) => t.ok === undefined);
  const slow = useSlow(waiting && !message.tools.length, 8000);
  const { found, preview, status } = message;
  const choosing =
    found &&
    !live &&
    status !== "error" &&
    !preview &&
    !message.orderIds.length &&
    !message.tools.some((t) => t.name === "add_to_cart" && t.ok);
  return (
    <div className="grid grid-cols-[34px_minmax(0,1fr)] gap-x-2.5 sm:grid-cols-[44px_minmax(0,1fr)] sm:gap-x-3">
      <Bowl busy={live} className="w-full" />
      <div className="grid min-w-0 content-start gap-3 pt-1.5">
        <Steps tools={message.tools} live={live} />
        {waiting && !message.tools.length && (
          <p className="text-soft">
            {slow
              ? "Still working. If the server was asleep, waking it takes about a minute."
              : "Genie is thinking…"}
          </p>
        )}
        {text && (
          <div className="max-w-prose min-w-0 space-y-3 wrap-anywhere [&_p]:whitespace-pre-line [&_ol]:list-decimal [&_ul]:list-disc [&_:is(ul,ol)]:space-y-1 [&_:is(ul,ol)]:pl-5">
            {/* Raw HTML is not parsed, and links and images are dropped: the text is a model's. */}
            <Markdown
              allowedElements={["p", "strong", "em", "ul", "ol", "li", "br"]}
              unwrapDisallowed
            >
              {withCommas(text)}
            </Markdown>
          </div>
        )}
        {choosing && <DishCards found={found} text={text} fresh={fresh} />}
        {preview && status === "done" && (
          <PreviewCard
            key={preview.expires_at}
            preview={preview}
            details={preview.stage === 1 ? preview : firstBill}
            latest={latest}
            outcome={outcome}
            fresh={fresh}
            onEdit={onEdit}
          />
        )}
        {message.orderIds.map((id) => {
          const order = orders[id];
          if (!order) return null;
          return isLastCardOf(id) ? (
            <div key={id} className="max-sm:-ml-11">
              <OrderCard order={order} />
            </div>
          ) : (
            <p key={id} className="text-soft">
              {order.restaurant_name}: {STATUS[order.status]}. Followed further down.
            </p>
          );
        })}
        {message.status === "stopped" && (
          <p className="flex flex-wrap items-center gap-3 text-soft">
            Stopped. A step that had already started may still finish.
            {latest && !message.orderIds.length && (
              <button className="btn btn-quiet" onClick={onRetry}>
                Ask again
              </button>
            )}
          </p>
        )}
        {message.error && !live && (
          <Failure
            error={message.error}
            ordered={message.orderIds.length > 0}
            confirming={confirming && message.error.code !== "CUT_OFF"}
            onRetry={latest ? onRetry : undefined}
          />
        )}
        <Trace tools={message.tools} live={live} />
      </div>
    </div>
  );
}

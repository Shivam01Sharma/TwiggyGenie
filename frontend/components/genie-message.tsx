"use client";

import Markdown from "react-markdown";
import { count, toolLabel } from "@/lib/format";
import type { ApiError, GenieMessage, ToolStep } from "@/lib/types";
import { useGenie } from "./genie-provider";
import { OrderCard } from "./order-card";
import { PreviewCard } from "./preview-card";

const seconds = (ms: number) => `${(ms / 1000).toFixed(1)} s`;

function Trace({ tools, live }: { tools: ToolStep[]; live: boolean }) {
  if (!tools.length) return null;
  const current = live ? tools.find((t) => t.ok === undefined) : undefined;
  const total = tools.reduce((sum, t) => sum + (t.ms ?? 0), 0);
  return (
    <details className="group max-w-lg text-base">
      <summary className="flex min-h-9 w-fit list-none items-center gap-2 rounded-lg px-1 text-soft hover:text-ink">
        <span aria-hidden="true" className="transition-transform group-open:rotate-90">
          ›
        </span>
        {current
          ? `${toolLabel(current.name, true)}…`
          : `${count(tools.length, "step")} in ${seconds(total)}`}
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
  return (
    <div
      role="alert"
      className={`grid max-w-lg gap-3 rounded-2xl border-l-4 p-4 ${
        busy ? "border-saffron bg-saffron-soft" : "border-alert bg-alert-soft"
      }`}
    >
      <div>
        <p className="font-display text-lg font-semibold">
          {busy ? "Genie is busy, try again" : error.message}
        </p>
        <p>
          {ordered
            ? "Your order was placed. You can follow it here."
            : error.code === "RATE_LIMITED"
              ? error.suggestion
              : confirming
                ? "Nothing was ordered. Genie will show the preview again, so you can confirm it."
                : busy
                  ? "Lots of people are asking right now. Your cart is safe."
                  : error.suggestion}
        </p>
      </div>
      {onRetry && !ordered && (
        <button className="btn btn-quiet justify-self-start" onClick={onRetry}>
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
  onRetry,
  onEdit,
}: {
  message: GenieMessage;
  /** This answers a Confirm button. A failed one is never repeated, only previewed again. */
  confirming: boolean;
  latest: boolean;
  onRetry: () => void;
  onEdit: () => void;
}) {
  const { orders } = useGenie();
  const live = message.status === "streaming";
  const text = message.text.trim();
  const waiting = live && !text && !message.tools.some((t) => t.ok === undefined);
  return (
    <div className="grid gap-3">
      <Trace tools={message.tools} live={live} />
      {waiting && <p className="working text-soft">Genie is thinking…</p>}
      {text && (
        <div className="max-w-prose space-y-3 break-words [&_p]:whitespace-pre-line [&_ol]:list-decimal [&_ul]:list-disc [&_:is(ul,ol)]:space-y-1 [&_:is(ul,ol)]:pl-5">
          {/* Raw HTML is not parsed, and links and images are dropped: the text is a model's. */}
          <Markdown
            allowedElements={["p", "strong", "em", "ul", "ol", "li", "br"]}
            unwrapDisallowed
          >
            {text}
          </Markdown>
        </div>
      )}
      {message.preview && !live && message.status === "done" && (
        <PreviewCard
          key={message.preview.expires_at}
          preview={message.preview}
          latest={latest}
          onEdit={onEdit}
        />
      )}
      {message.orderIds.map((id) => orders[id] && <OrderCard key={id} order={orders[id]} />)}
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
    </div>
  );
}

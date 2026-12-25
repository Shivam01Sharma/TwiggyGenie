"use client";

import { useEffect, useRef, useState } from "react";
import { count, isFinal, itemCount, rupees } from "@/lib/format";
import type { ChatMessage } from "@/lib/types";
import { CartPanel } from "./cart-panel";
import { GenieReply } from "./genie-message";
import { useGenie } from "./genie-provider";
import { OrderCard } from "./order-card";
import { CONFIRM, PREVIEW } from "./preview-card";

const STARTERS = [
  "Something spicy under ₹300",
  "Dinner that arrives within 35 minutes",
  "Kuch halka veg khana dikhao",
  "Where is my latest order?",
];

const isConfirm = (m?: ChatMessage) => m?.role === "user" && m.text === CONFIRM;

export function Chat({ name }: { name: string | null }) {
  const { chat, streaming, cart, orders, send, stop, newChat } = useGenie();
  const { messages } = chat;
  const [draft, setDraft] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  const atEnd = useRef(true);
  const input = useRef<HTMLTextAreaElement>(null);
  const aside = useRef<HTMLElement>(null);
  const sheet = useRef<HTMLDialogElement>(null);

  // Follow the answer, unless the reader has scrolled up.
  useEffect(() => {
    const box = scroller.current;
    if (box && atEnd.current) box.scrollTop = box.scrollHeight;
  }, [messages, orders]);

  // Pressing Confirm or a starter removes that button. Keep keyboard users in the conversation.
  useEffect(() => {
    if (streaming && document.activeElement === document.body) {
      scroller.current?.focus({ preventScroll: true });
    }
  }, [streaming]);

  function submit() {
    if (!draft.trim() || streaming) return;
    atEnd.current = true;
    send(draft);
    setDraft("");
  }
  function editCart() {
    if (window.matchMedia("(min-width: 64rem)").matches) {
      const first = aside.current?.querySelector<HTMLElement>("button:not(:disabled)");
      // The ring is wanted after a mouse click too: it shows where to edit.
      (first ?? aside.current)?.focus({ focusVisible: true } as FocusOptions);
    } else sheet.current?.showModal();
  }

  const last = messages.at(-1);
  const spoken =
    last?.role === "genie" ? (last.status === "streaming" ? "Genie is answering" : last.text) : "";
  const active = Object.values(orders).filter((order) => !isFinal(order));

  return (
    <div className="grid min-h-0 w-full grow lg:grid-cols-[1fr_24rem]">
      <main className="flex min-h-0 flex-col">
        <h1 className="sr-only">Chat with Genie</h1>
        <p className="sr-only" aria-live="polite">
          {spoken}
        </p>
        <div
          ref={scroller}
          role="region"
          aria-label="Conversation"
          tabIndex={0}
          onScroll={(e) => {
            const box = e.currentTarget;
            atEnd.current = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
          }}
          className="min-h-0 grow overflow-y-auto px-4 py-6 sm:px-8"
        >
          {messages.length === 0 ? (
            <div className="mx-auto grid max-w-2xl gap-6 pt-[4vh]">
              <div className="grid gap-2">
                <h2 className="text-4xl sm:text-5xl">
                  {name ? `${name}, what are you hungry for?` : "What are you hungry for?"}
                </h2>
                <p className="text-soft">
                  Name a dish, a mood, a budget or a time. English and Hinglish both work.
                </p>
              </div>
              {active.map((order) => (
                <OrderCard key={order.id} order={order} />
              ))}
              <ul className="grid gap-2 sm:grid-cols-2">
                {STARTERS.map((text) => (
                  <li key={text}>
                    <button
                      className="btn btn-quiet h-full w-full justify-start px-4 py-3 text-left font-normal"
                      onClick={() => send(text)}
                    >
                      {text}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <ol className="mx-auto grid max-w-2xl gap-6">
              {messages.map((message, i) => (
                <li key={message.id} className={message.role === "user" ? "justify-self-end" : ""}>
                  {message.role === "user" ? (
                    <p className="max-w-[85vw] rounded-2xl rounded-br-sm bg-leaf px-4 py-2 break-words whitespace-pre-wrap text-on-leaf sm:max-w-md">
                      <span className="sr-only">You: </span>
                      {message.text}
                    </p>
                  ) : (
                    <GenieReply
                      message={message}
                      latest={i === messages.length - 1}
                      confirming={isConfirm(messages[i - 1])}
                      onEdit={editCart}
                      onRetry={() => {
                        const question = messages[i - 1];
                        if (isConfirm(question)) send(PREVIEW);
                        else if (question?.role === "user") send(question.text, true);
                      }}
                    />
                  )}
                </li>
              ))}
            </ol>
          )}
        </div>

        <div className="border-t border-line bg-page px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-8">
          <div className="mx-auto grid max-w-2xl gap-2">
            <button
              className="btn btn-quiet justify-between lg:hidden"
              onClick={() => sheet.current?.showModal()}
            >
              <span>Cart</span>
              <span className="font-normal">
                {cart?.items.length
                  ? `${count(itemCount(cart.items), "item")}, ${rupees(cart.total)}`
                  : "empty"}
              </span>
            </button>
            <form
              className="flex items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                submit();
              }}
            >
              <textarea
                ref={input}
                className="field field-sizing-content max-h-40 min-h-12 resize-none"
                aria-label="Message to Genie"
                placeholder="Tell Genie what you want"
                rows={1}
                maxLength={2000}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
                  e.preventDefault();
                  submit();
                }}
              />
              {streaming ? (
                <button type="button" className="btn btn-quiet min-h-12" onClick={stop}>
                  Stop
                </button>
              ) : (
                <button className="btn btn-main min-h-12" disabled={!draft.trim()}>
                  Send
                </button>
              )}
            </form>
            {messages.length > 0 && (
              <button
                className="min-h-8 justify-self-start text-base text-soft underline underline-offset-4"
                onClick={() => {
                  newChat();
                  input.current?.focus();
                }}
              >
                Start a new chat
              </button>
            )}
          </div>
        </div>
      </main>

      <aside
        ref={aside}
        tabIndex={-1}
        aria-label="Cart"
        className="hidden min-h-0 overflow-y-auto border-l border-line bg-card p-6 lg:block"
      >
        <h2 className="mb-4 text-2xl">Your cart</h2>
        <CartPanel />
      </aside>

      <dialog
        ref={sheet}
        aria-label="Cart"
        className="sheet overflow-y-auto rounded-t-3xl bg-card p-5 text-ink lg:hidden"
        onClick={(e) => e.target === e.currentTarget && e.currentTarget.close()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-2xl">Your cart</h2>
          <button className="btn btn-quiet" onClick={() => sheet.current?.close()}>
            Close
          </button>
        </div>
        <CartPanel onReview={() => sheet.current?.close()} />
      </dialog>
    </div>
  );
}

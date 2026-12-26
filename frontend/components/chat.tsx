"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { isFinal } from "@/lib/format";
import { calm } from "@/lib/motion";
import { useCanListen, useCanSpeak, useDictation, useSpeaker } from "@/lib/speech";
import type { ChatMessage, FirstPreview } from "@/lib/types";
import { Art } from "./art/art";
import { CartBar, CartPanel } from "./cart-panel";
import { GenieReply } from "./genie-message";
import { useGenie } from "./genie-provider";
import { OrderCard } from "./order-card";
import { CONFIRM, type Outcome, PREVIEW } from "./preview-card";
import { Suggestions } from "./suggestions";
import {
  LanguageChoice,
  MicButton,
  MuteButton,
  useReadAloud,
  useVoiceLanguage,
  VoiceNote,
  VoiceStatus,
} from "./voice";

const STARTERS = [
  "Something spicy under ₹300",
  "Dinner that arrives within 35 minutes",
  "Kuch halka veg khana dikhao",
  "Where is my latest order?",
];

const STAMP_MS = 1500;
const MAX_LENGTH = 2000;

const isConfirm = (m?: ChatMessage) => m?.role === "user" && m.text === CONFIRM;

/** What followed the bill in message `i`. "placed" needs the backend's word, see chat-state. */
function outcomeOf(messages: ChatMessage[], i: number): Outcome {
  const reply = messages[i + 2];
  if (reply?.role !== "genie") return null;
  if (reply.placedId) return "placed";
  if (reply.preview?.stage === 2) return "asked-again";
  return reply.status === "streaming" && isConfirm(messages[i + 1]) ? "waiting" : null;
}

/** The first bill that a second one belongs to: the one just before it, for the same total. */
function firstBillOf(messages: ChatMessage[], i: number): FirstPreview | null {
  const second = messages[i];
  const earlier = messages[i - 2];
  if (second?.role !== "genie" || earlier?.role !== "genie") return null;
  const bill = earlier.preview;
  return bill?.stage === 1 && bill.total === second.preview?.total ? bill : null;
}

export function Chat({ name }: { name: string | null }) {
  const { chat, streaming, orders, send, stop, newChat } = useGenie();
  const { messages } = chat;
  const [draft, setDraft] = useState("");
  const typed = useRef(""); // what was in the box before the microphone was pressed
  const onHeard = useCallback(
    (heard: string) =>
      setDraft([typed.current.trim(), heard].filter(Boolean).join(" ").slice(0, MAX_LENGTH)),
    [],
  );
  // The words are only a draft: the reader corrects them here and sends them with Enter or Send.
  const onHeardAll = useCallback(() => {
    // Not on a phone, where it would open the keyboard over the conversation.
    if (window.matchMedia("(pointer: fine)").matches) input.current?.focus();
  }, []);
  const dictation = useDictation(onHeard, onHeardAll);
  const { listening, start: listen, stop: stopListening } = dictation;
  const { speaking, speak, hush } = useSpeaker();
  const canSpeak = useCanSpeak();
  const { aloud, neverSet, set: setAloud } = useReadAloud();
  const { language, setLanguage } = useVoiceLanguage();
  const canListen = useCanListen();
  const scroller = useRef<HTMLDivElement>(null);
  const atEnd = useRef(true);
  const goal = useRef(0); // where following the answer has last put the view
  const seen = useRef({ count: 0, placed: "", holdUntil: 0 });
  const input = useRef<HTMLTextAreaElement>(null);
  const aside = useRef<HTMLElement>(null);
  const sheet = useRef<HTMLDialogElement>(null);

  // Follow the answer, unless the reader has scrolled up. A new message always counts as new.
  useEffect(() => {
    const box = scroller.current!;
    const last = messages.at(-1);
    const placed = (last?.role === "genie" && last.placedId) || "";
    const now = seen.current;
    if (messages.length !== now.count) atEnd.current = true;
    const live = now.count === messages.length;
    if (placed && placed !== now.placed && live) now.holdUntil = Date.now() + STAMP_MS;
    now.count = messages.length;
    now.placed = placed;

    const follow = (behavior: ScrollBehavior) => {
      if (!atEnd.current) return;
      const end = box.scrollHeight - box.clientHeight;
      // A tall order card is shown from its top, where the scene is, and a second bill from its
      // reason. Dishes keep the reply above them.
      const card = box.querySelector(
        "ol > li:last-child :is(article, [data-options], [data-second])",
      );
      const room = card?.matches("[data-options]") ? 90 : 12;
      const top = card
        ? card.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop - room
        : end;
      goal.current = Math.max(0, Math.min(end, top));
      box.scrollTo({ top: goal.current, behavior });
    };
    const hold = now.holdUntil - Date.now();
    if (hold <= 0) return follow("instant");
    // Let the stamp land on the bill before the view moves on to the scene.
    const timer = setTimeout(() => follow(calm() ? "instant" : "smooth"), hold);
    return () => clearTimeout(timer);
  }, [messages, orders]);

  // Pressing Confirm or a starter removes that button. Keep keyboard users in the conversation.
  useEffect(() => {
    if (streaming && document.activeElement === document.body) {
      scroller.current?.focus({ preventScroll: true });
    }
  }, [streaming]);

  // Read an answer aloud when it is complete. One that was loaded or stopped stays silent.
  const wasStreaming = useRef(false);
  useEffect(() => {
    const ended = wasStreaming.current && !streaming;
    wasStreaming.current = streaming;
    if (streaming) hush();
    const reply = messages.at(-1);
    if (!ended || !aloud || reply?.role !== "genie") return;
    if (reply.status === "done") speak(reply.text);
    if (reply.error) speak(`${reply.error.message} ${reply.error.suggestion ?? ""}`);
  }, [streaming, messages, aloud, speak, hush]);

  function submit() {
    if (!draft.trim() || streaming) return;
    stopListening();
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

  const thinking = aloud && streaming;
  const voice = listening ? "listening" : thinking ? "thinking" : speaking ? "speaking" : null;
  const last = messages.at(-1);
  const spoken =
    last?.role === "genie" ? (last.status === "streaming" ? "Genie is answering" : last.text) : "";
  const lastCard = new Map(
    messages.flatMap((m, i) => (m.role === "genie" ? m.orderIds.map((id) => [id, i]) : [])),
  );
  const active = Object.values(orders).filter((order) => !isFinal(order));

  return (
    <div data-fill className="grid min-h-0 w-full grow lg:grid-cols-[minmax(0,1fr)_23.5rem]">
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
          onWheel={(e) => {
            if (e.deltaY < 0) atEnd.current = false;
          }}
          onScroll={(e) => {
            const box = e.currentTarget;
            // While the view glides to the goal by itself, it is still behind it.
            if (Date.now() < seen.current.holdUntil + 800) return;
            const end = box.scrollHeight - box.clientHeight;
            atEnd.current = box.scrollTop > Math.min(goal.current, end) - 80;
          }}
          className="min-h-0 grow overflow-y-auto px-4 py-6 sm:px-8"
        >
          {messages.length === 0 ? (
            <div className="mx-auto grid max-w-3xl gap-6 pt-[4vh]">
              <div className="grid gap-2">
                <Art name="stove" className="w-32" />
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
                      className="btn btn-quiet h-full w-full justify-start rounded-[18px] rounded-bl-[4px] px-4 py-3 text-left"
                      onClick={() => send(text)}
                    >
                      {text}
                    </button>
                  </li>
                ))}
              </ul>
              <Suggestions onPick={send} />
              <Link className="btn btn-quiet justify-self-start md:hidden" href="/group">
                Order together with friends
              </Link>
            </div>
          ) : (
            <ol className="mx-auto grid max-w-3xl grid-cols-[minmax(0,1fr)] gap-6">
              {messages.map((message, i) => (
                <li key={message.id} className={message.role === "user" ? "justify-self-end" : ""}>
                  {message.role === "user" ? (
                    <p className="max-w-[85vw] rounded-[18px] rounded-br-[4px] bg-leaf px-4 py-2 break-words whitespace-pre-wrap text-on-leaf sm:max-w-md">
                      <span className="sr-only">You: </span>
                      {message.text}
                    </p>
                  ) : (
                    <GenieReply
                      message={message}
                      latest={i === messages.length - 1}
                      outcome={outcomeOf(messages, i)}
                      firstBill={firstBillOf(messages, i)}
                      isLastCardOf={(id) => lastCard.get(id) === i}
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
          <div className="mx-auto grid max-w-3xl grid-cols-[minmax(0,1fr)] gap-2">
            <CartBar onOpen={() => sheet.current?.showModal()} />
            {voice && <VoiceStatus state={voice} onStop={listening ? stopListening : hush} />}
            <VoiceNote text={dictation.problem} />
            <form
              className="flex items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                submit();
              }}
            >
              <MicButton
                listening={listening}
                onClick={() => {
                  if (listening) return stopListening();
                  hush(); // or the microphone would hear Genie
                  if (neverSet) setAloud(true);
                  typed.current = draft;
                  listen(language);
                }}
              />
              <textarea
                ref={input}
                className="field field-sizing-content max-h-40 min-h-12 resize-none"
                aria-label="Message to Genie"
                placeholder="Tell Genie what you want"
                rows={1}
                maxLength={MAX_LENGTH}
                value={draft}
                onChange={(e) => {
                  stopListening(); // the correction wins over words that are still being heard
                  setDraft(e.target.value);
                }}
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
            <div className="-mb-1 flex flex-wrap items-center gap-x-4">
              {canListen && (
                <LanguageChoice
                  value={language}
                  onChange={(next) => {
                    stopListening();
                    setLanguage(next);
                  }}
                />
              )}
              {canSpeak && (
                <MuteButton
                  aloud={aloud}
                  onClick={() => {
                    hush();
                    setAloud(!aloud);
                  }}
                />
              )}
              {messages.length > 0 && (
                <button
                  className="ml-auto min-h-11 text-base text-soft underline underline-offset-4"
                  onClick={() => {
                    hush();
                    newChat();
                    input.current?.focus();
                  }}
                >
                  New chat
                </button>
              )}
            </div>
          </div>
        </div>
      </main>

      <aside
        ref={aside}
        tabIndex={-1}
        aria-label="Cart"
        className="hidden min-h-0 overflow-y-auto py-6 pr-6 pl-1 lg:block"
      >
        <div data-cart className="rounded-[20px] border border-line bg-card p-5">
          <h2 className="mb-3 text-2xl">Your cart</h2>
          <CartPanel />
        </div>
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

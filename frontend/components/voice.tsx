"use client";

import { useCallback } from "react";
import { useCanListen } from "@/lib/speech";
import { useStored } from "@/lib/stored";
import { Bowl } from "./bits";

/** Starts and stops listening. What was heard goes into the message box, never straight to Genie. */
export function MicButton({ listening, onClick }: { listening: boolean; onClick: () => void }) {
  const supported = useCanListen();
  const title = listening ? "Stop listening" : "Speak your message";
  return (
    <button
      type="button"
      className={`btn min-h-12 px-3 ${listening ? "btn-saffron" : "btn-quiet"} ${supported ? "" : "text-soft"}`}
      aria-label={supported ? "Speak your message" : "Speech input is not supported here. Why?"}
      aria-pressed={supported ? listening : undefined}
      title={supported ? title : "Not supported in this browser"}
      onClick={onClick}
    >
      <svg
        viewBox="0 0 24 24"
        className="size-6"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        aria-hidden="true"
      >
        <rect x="9" y="3" width="6" height="11" rx="3" fill={listening ? "currentColor" : "none"} />
        <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
        {!supported && <path d="M4 4l16 16" />}
      </svg>
    </button>
  );
}

const LANGUAGES = [
  ["en-IN", "English"],
  ["hi-IN", "हिन्दी"],
];

export function useVoiceLanguage() {
  const [saved, setLanguage] = useStored("genie-voice-language");
  const language = LANGUAGES.some(([code]) => code === saved) ? saved! : LANGUAGES[0][0];
  return { language, setLanguage };
}

export function LanguageChoice({
  value,
  onChange,
}: {
  value: string;
  onChange: (language: string) => void;
}) {
  return (
    <label className="flex items-center gap-1.5 text-base text-soft">
      <span className="max-sm:sr-only">I speak</span>
      <select
        className="min-h-11 rounded-lg border border-field bg-card px-2 text-ink"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {LANGUAGES.map(([code, name]) => (
          <option key={code} value={code} lang={code}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Why the voice did not work, next to the message box, which always does. */
export function VoiceNote({ text }: { text: string | null }) {
  return (
    <div role="alert" className="empty:hidden">
      {text && (
        <p className="rounded-lg border-l-4 border-saffron bg-saffron-soft px-3 py-1.5 text-base">
          {text}
        </p>
      )}
    </div>
  );
}

/** Answers are read aloud from the first use of the microphone, unless the user has muted them. */
export function useReadAloud() {
  const [saved, save] = useStored("genie-read-aloud");
  const set = useCallback((on: boolean) => save(on ? "on" : "off"), [save]);
  return { aloud: saved === "on", neverSet: saved === null, set };
}

export function MuteButton({ aloud, onClick }: { aloud: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      className="inline-flex min-h-11 items-center gap-1.5 rounded-lg px-1 text-base text-soft hover:text-ink"
      onClick={onClick}
    >
      <svg
        viewBox="0 0 24 24"
        className="size-5"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M4 9.500h3.500L12 5.500v13l-4.500-4H4Z" fill="currentColor" />
        <path
          d={aloud ? "M15.500 9a4 4 0 0 1 0 6M18 6.500a8 8 0 0 1 0 11" : "M16 9.500l5 5m0-5l-5 5"}
        />
      </svg>
      {aloud ? "Mute" : "Read aloud"}
      <span className="sr-only"> replies</span>
    </button>
  );
}

export type VoiceState = "listening" | "thinking" | "speaking";
const STATES: Record<VoiceState, string> = {
  listening: "Listening. Speak now",
  thinking: "Thinking. The answer will be spoken",
  speaking: "Genie is speaking",
};

/** What the voice is doing now. */
export function VoiceStatus({ state, onStop }: { state: VoiceState; onStop: () => void }) {
  const talking = state !== "thinking";
  return (
    <div className="flex min-h-11 items-center gap-3 rounded-xl bg-leaf-soft py-1 pr-1.5 pl-3">
      {talking ? (
        <svg viewBox="0 0 24 24" className="size-6 shrink-0 text-leaf" aria-hidden="true">
          {[3, 8, 13, 18].map((x, i) => (
            <rect
              key={x}
              className="voice-bar"
              style={{ animationDelay: `${i * -170}ms` }}
              x={x}
              y={i % 3 ? 4 : 7}
              width="3"
              height={i % 3 ? 16 : 10}
              rx="1.500"
              fill="currentColor"
            />
          ))}
        </svg>
      ) : (
        <Bowl busy className="w-6 shrink-0" />
      )}
      <div className="mr-auto min-w-0 leading-tight">
        <p className="font-semibold">{STATES[state]}</p>
        {state === "listening" && (
          <p className="text-sm text-soft">
            Your browser may send the sound to its own speech service.
          </p>
        )}
      </div>
      {talking && (
        <button type="button" className="btn btn-quiet shrink-0" onClick={onStop}>
          {state === "listening" ? "Stop" : "Stop speaking"}
        </button>
      )}
    </div>
  );
}

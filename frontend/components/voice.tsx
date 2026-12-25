"use client";

import { useCanListen } from "@/lib/speech";
import { useStored } from "@/lib/stored";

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
      I speak
      <select
        className="min-h-9 rounded-lg border border-field bg-card px-2 text-ink"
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

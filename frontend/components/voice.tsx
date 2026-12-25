"use client";

/** Starts and stops listening. What was heard goes into the message box, never straight to Genie. */
export function MicButton({ listening, onClick }: { listening: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      className={`btn min-h-12 px-3 ${listening ? "btn-saffron" : "btn-quiet"}`}
      aria-label="Speak your message"
      aria-pressed={listening}
      title={listening ? "Stop listening" : "Speak your message"}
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
      </svg>
    </button>
  );
}

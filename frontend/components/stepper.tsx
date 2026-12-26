"use client";

import { useEffect, useRef } from "react";

const MAX_QUANTITY = 50; // the API's own range; it checks again

/** − 1 + for one dish. `shut` still allows taking away. */
export function Stepper({
  name,
  quantity,
  busy,
  shut = false,
  onSet,
}: {
  name: string;
  quantity: number;
  busy: boolean;
  shut?: boolean;
  onSet: (quantity: number) => void;
}) {
  return (
    <div className="flex items-center" role="group" aria-label={`Quantity of ${name}`}>
      <button
        className="btn btn-quiet w-11 px-0 text-xl"
        aria-label={quantity === 1 ? `Remove ${name}` : `One less ${name}`}
        disabled={busy}
        onClick={() => onSet(quantity - 1)}
      >
        −
      </button>
      <span className="w-8 text-center font-semibold tabular-nums" aria-live="polite">
        {quantity}
      </span>
      <button
        className="btn btn-quiet w-11 px-0 text-xl"
        aria-label={`One more ${name}`}
        disabled={busy || shut || quantity >= MAX_QUANTITY}
        onClick={() => onSet(quantity + 1)}
      >
        +
      </button>
    </div>
  );
}

/** Add, which turns into − 1 +. Keyboard users stay on the dish when the buttons change. */
export function AddOrStep({
  label = "Add",
  ...stepper
}: React.ComponentProps<typeof Stepper> & { label?: string }) {
  const { name, quantity, busy, shut, onSet } = stepper;
  const buttons = useRef<HTMLDivElement>(null);
  const pressed = useRef(false);
  useEffect(() => {
    if (!pressed.current || busy) return;
    pressed.current = false;
    if (document.activeElement === document.body) {
      buttons.current?.querySelector<HTMLElement>("button:last-child")?.focus();
    }
  }, [quantity, busy]);
  const set = (next: number) => {
    pressed.current = true;
    onSet(next);
  };
  return (
    <div ref={buttons}>
      {quantity ? (
        <Stepper {...stepper} onSet={set} />
      ) : (
        <button
          className="btn btn-main"
          aria-label={`${label} ${name}`}
          disabled={busy || shut}
          onClick={() => set(1)}
        >
          {label}
        </button>
      )}
    </div>
  );
}

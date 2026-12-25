"use client";

import { useEffect, useRef } from "react";
import { rupees } from "@/lib/format";
import { calm, useOnScreen } from "@/lib/motion";

/** Puts every CSS animation to sleep while the tab is hidden. */
export function Motion() {
  useEffect(() => {
    const sync = () => document.documentElement.toggleAttribute("data-asleep", document.hidden);
    sync();
    document.addEventListener("visibilitychange", sync);
    return () => document.removeEventListener("visibilitychange", sync);
  }, []);
  return null;
}

/** Animations inside stop while this is scrolled out of view. */
export function Stage({ className, children }: { className?: string; children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const seen = useOnScreen(box);
  return (
    <div ref={box} className={className} data-still={seen ? undefined : ""}>
      {children}
    </div>
  );
}

/** An amount that counts up or down to its new value. Screen readers get the value at once. */
export function CountingTotal({ value }: { value: number }) {
  const text = useRef<HTMLSpanElement>(null);
  const shown = useRef(0);
  useEffect(() => {
    const from = shown.current;
    const began = performance.now();
    const length = calm() ? 0 : 420;
    let frame = 0;
    const tick = (now: number) => {
      const part = length ? Math.min(1, Math.max(0, now - began) / length) : 1;
      shown.current = Math.round(from + (value - from) * (1 - (1 - part) ** 3));
      if (text.current) text.current.textContent = rupees(shown.current);
      if (part < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return (
    <span className="tabular-nums">
      <span className="sr-only">{rupees(value)}</span>
      {/* Constant for React; the effect writes the number. */}
      <span ref={text} aria-hidden="true">
        {rupees(0)}
      </span>
    </span>
  );
}

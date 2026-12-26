"use client";

import { type RefObject, useEffect, useRef, useState } from "react";

/** The visitor asked their system for less movement. */
export const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Jumps to the end of every short animation inside, for whoever does not want to wait. */
export function skipMotion(inside: Element): void {
  for (const animation of inside.getAnimations({ subtree: true })) {
    const { endTime } = animation.effect?.getComputedTiming() ?? {};
    // Endless ones have no end, and those tied to scrolling are not ours to finish.
    if (animation.timeline === document.timeline && Number.isFinite(Number(endTime))) {
      animation.finish();
    }
  }
}

export function useOnScreen(ref: RefObject<Element | null>): boolean {
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const watcher = new IntersectionObserver(([entry]) => setSeen(entry.isIntersecting));
    watcher.observe(ref.current!);
    return () => watcher.disconnect();
  }, [ref]);
  return seen;
}

/**
 * Holds the animations of a card back until it is really looked at, then plays them once.
 * The attribute is only set here, so without scripts or movement everything is simply visible.
 */
export function useFirstLook(ref: RefObject<HTMLElement | null>): void {
  useEffect(() => {
    const box = ref.current;
    if (!box || calm()) return;
    box.dataset.look = "waiting";
    const watcher = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        box.dataset.look = "first";
        watcher.disconnect();
      },
      { threshold: 0.3 },
    );
    watcher.observe(box);
    return () => {
      watcher.disconnect();
      delete box.dataset.look;
    };
  }, [ref]);
}

/** True once something has been going on for a while, to explain a long wait. */
export function useSlow(active: boolean, ms: number): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(() => setSlow(true), ms);
    return () => {
      clearTimeout(timer);
      setSlow(false);
    };
  }, [active, ms]);
  return slow;
}

/** A number bounces when it grows. The dish that made it grow takes this long to land. */
export function useBounce(ref: RefObject<HTMLElement | null>, value: number): void {
  const before = useRef(value);
  useEffect(() => {
    const grew = value > before.current;
    before.current = value;
    if (!grew || calm()) return;
    ref.current?.animate(
      [
        { transform: "none" },
        { transform: "translateY(-5px) scale(1.5)", offset: 0.35 },
        { transform: "translateY(1px) scale(0.9)", offset: 0.65 },
        { transform: "translateY(-1px) scale(1.08)", offset: 0.85 },
        { transform: "none" },
      ],
      { duration: 460, easing: "ease-out" },
    );
  }, [ref, value]);
}

const FLY_WIDTH = 110; // .fly in motion.css

/** Throws a copy of the dish picture into the cart, wherever the cart is visible now. */
export async function flyToCart(from: SVGElement, dishId: string): Promise<void> {
  if (calm()) return;
  // React has to draw the cart with the new dish first.
  await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
  const visible = (lands: string) =>
    [...document.querySelectorAll<HTMLElement>(`[data-lands="${lands}"]`)].filter(
      (el) => el.getBoundingClientRect().width > 0,
    );
  // The dish itself, or else the cart nearest to the reader: the bar of the chat, then the header.
  const target = visible(dishId)[0] ?? visible("any").at(-1);
  const start = from.getBoundingClientRect();
  if (!target || !start.width) return;
  const end = target.getBoundingClientRect();
  const height = (FLY_WIDTH * start.height) / start.width;
  const x = start.left + (start.width - FLY_WIDTH) / 2;
  const y = start.top + (start.height - height) / 2;
  const endX = end.left + (end.width - FLY_WIDTH) / 2;
  const endY = end.top + (end.height - height) / 2;

  const copy = from.cloneNode(true) as SVGElement;
  copy.setAttribute("class", "fly");
  document.body.append(copy);
  target.style.opacity = "0";
  try {
    await copy.animate(
      [
        { transform: `translate(${x}px,${y}px) scale(${start.width / FLY_WIDTH})` },
        {
          transform: `translate(${(x + endX) / 2}px,${Math.min(y, endY) - 130}px) scale(1.25) rotate(200deg)`,
          offset: 0.5,
          easing: "ease-in",
        },
        {
          transform: `translate(${endX}px,${endY}px) scale(${end.width / FLY_WIDTH}) rotate(360deg)`,
        },
      ],
      { duration: 720, easing: "ease-out" },
    ).finished;
  } finally {
    copy.remove();
    target.style.opacity = "";
  }
  target
    .closest("[data-cart]")
    ?.animate(
      [{ transform: "none" }, { transform: "scale(1.03) rotate(.8deg)" }, { transform: "none" }],
      { duration: 260 },
    );
}

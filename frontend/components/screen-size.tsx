"use client";

import { useEffect } from "react";

/**
 * Tells the CSS which part of the screen a phone keyboard leaves free. On an iPhone the keyboard
 * covers the page without making it smaller, so 100dvh alone would hide the message box.
 */
export function ScreenSize() {
  useEffect(() => {
    const view = window.visualViewport;
    if (!view) return;
    const root = document.documentElement;
    let width = 0;
    let tallest = 0;
    const measure = () => {
      if (view.scale > 1.01) return; // zoomed in by the reader: that is not a keyboard
      if (view.width !== width) [width, tallest] = [view.width, 0];
      tallest = Math.max(tallest, view.height);
      const typing = document.activeElement?.matches("input, textarea, select") ?? false;
      root.toggleAttribute("data-keyboard", typing && view.height < tallest * 0.8);
      root.style.setProperty("--screen-top", `${view.offsetTop}px`);
      root.style.setProperty("--screen-height", `${view.height}px`);
    };
    measure();
    view.addEventListener("resize", measure);
    view.addEventListener("scroll", measure);
    return () => {
      view.removeEventListener("resize", measure);
      view.removeEventListener("scroll", measure);
      root.removeAttribute("data-keyboard");
      root.style.removeProperty("--screen-top");
      root.style.removeProperty("--screen-height");
    };
  }, []);
  return null;
}

"use client";

import { useEffect, useRef, useState } from "react";
import { calm } from "@/lib/motion";
import type { Group } from "@/lib/menu";

const GLIDE_MS = 900; // while the page glides to a group, the ones it passes are not marked

/** The groups of the menu, stuck under the header. It marks the group that is being read. */
export function CategoryBar({ groups }: { groups: Group[] }) {
  const bar = useRef<HTMLDivElement>(null);
  const gliding = useRef<ReturnType<typeof setTimeout>>(undefined);
  const [at, setAt] = useState(groups[0]?.id ?? "");
  const ids = groups.map((g) => g.id).join(" ");

  useEffect(() => {
    let frame = 0;
    const look = () => {
      frame = 0;
      if (gliding.current || !bar.current) return;
      const line = bar.current.getBoundingClientRect().bottom + 48;
      const sections = ids.split(" ").map((id) => document.getElementById(id));
      const passed = sections.filter((s) => s && s.getBoundingClientRect().top <= line);
      // The last groups may be too short to ever reach the bar.
      const { scrollHeight, clientHeight, scrollTop } = document.documentElement;
      if (scrollHeight - clientHeight - scrollTop < 4) return setAt(sections.at(-1)?.id ?? "");
      setAt((passed.at(-1) ?? sections[0])?.id ?? "");
    };
    const onScroll = () => {
      frame ||= requestAnimationFrame(look);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame);
    };
  }, [ids]);

  // Keep the marked one in view. Only the bar itself scrolls, never the page.
  useEffect(() => {
    const box = bar.current;
    const link = box?.querySelector<HTMLElement>('[aria-current="true"]');
    if (!box || !link) return;
    const left = link.offsetLeft - (box.clientWidth - link.offsetWidth) / 2;
    box.scrollTo({ left, behavior: calm() ? "instant" : "smooth" });
  }, [at]);

  function open(id: string) {
    clearTimeout(gliding.current);
    gliding.current = setTimeout(() => (gliding.current = undefined), GLIDE_MS);
    setAt(id);
    const section = document.getElementById(id);
    section?.scrollIntoView({ behavior: calm() ? "instant" : "smooth" });
    section?.querySelector<HTMLElement>("h2")?.focus({ preventScroll: true });
  }
  return (
    <nav
      aria-label="Menu groups"
      className="sticky top-[calc(4rem+1px+env(safe-area-inset-top))] z-10 -mx-4 border-b border-line bg-page sm:-mx-8"
    >
      <div ref={bar} className="strip relative flex gap-1 overflow-x-auto px-4 py-2 sm:px-8">
        {groups.map(({ kind, id, dishes }) => (
          <a
            key={id}
            href={`#${id}`}
            aria-current={id === at ? "true" : undefined}
            className="flex min-h-11 shrink-0 items-center gap-1.5 rounded-xl px-3.5 font-semibold text-soft transition-colors hover:text-ink aria-[current]:bg-leaf aria-[current]:text-on-leaf"
            onClick={(e) => {
              e.preventDefault(); // or every group would be a step for Back
              open(id);
            }}
          >
            {kind}
            <span className="text-base font-normal tabular-nums">{dishes.length}</span>
          </a>
        ))}
      </div>
    </nav>
  );
}

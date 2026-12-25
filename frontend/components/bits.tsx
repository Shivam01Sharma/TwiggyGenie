import { allergenName } from "@/lib/format";
import type { ApiError, Notice, VegType } from "@/lib/types";

export function Logo() {
  return (
    <span className="inline-flex items-center gap-2 font-display text-xl font-bold text-leaf">
      <svg viewBox="0 0 32 32" className="size-8" aria-hidden="true">
        <path d="M4 17h24c0 6-5 9-12 9S4 23 4 17Z" fill="currentColor" />
        <path
          d="M16 14c-4-3 3-4 0-9"
          fill="none"
          stroke="var(--saffron)"
          strokeWidth="3"
          strokeLinecap="round"
        />
      </svg>
      Twiggy Genie
    </span>
  );
}

const VEG: Record<VegType, [label: string, colour: string]> = {
  veg: ["Veg", "var(--veg)"],
  egg: ["Contains egg", "var(--egg)"],
  nonveg: ["Non-veg", "var(--nonveg)"],
};
/** The marks printed on Indian food packs: a dot for veg and egg, a triangle for non-veg. */
export function VegMark({ type }: { type: VegType }) {
  const [label, colour] = VEG[type];
  return (
    <svg viewBox="0 0 16 16" className="size-4 shrink-0" role="img" aria-label={label}>
      <title>{label}</title>
      <rect
        x="1"
        y="1"
        width="14"
        height="14"
        rx="2"
        fill="none"
        stroke={colour}
        strokeWidth="1.6"
      />
      {type === "nonveg" ? (
        <path d="M8 4l4.300 7.500H3.700Z" fill={colour} />
      ) : (
        <circle cx="8" cy="8" r="3.600" fill={colour} />
      )}
    </svg>
  );
}

export function Spice({ level }: { level: number }) {
  return (
    <span className="inline-flex items-center gap-1" title={`Spice ${level} of 5`}>
      <span>Spice {level}/5</span>
      <span className="flex gap-0.5" aria-hidden="true">
        {[1, 2, 3, 4, 5].map((n) => (
          <span
            key={n}
            className={`h-3 w-1 rounded-full ${n <= level ? "bg-saffron" : "bg-line"}`}
          />
        ))}
      </span>
    </span>
  );
}

export function Allergens({ labels }: { labels: string[] }) {
  if (!labels.length) return null;
  return (
    <ul className="flex flex-wrap gap-1" aria-label="Allergens">
      {labels.map((label) => (
        <li key={label} className="rounded-md border border-line bg-well px-1.5 text-sm text-soft">
          {allergenName(label)}
        </li>
      ))}
    </ul>
  );
}

export function Notices({ list }: { list: Notice[] }) {
  if (!list.length) return null;
  return (
    <ul className="grid gap-1.5">
      {list.map((notice) => (
        <li
          key={notice.code + notice.message}
          className="rounded-lg border-l-4 border-saffron bg-saffron-soft px-3 py-1.5 text-base"
        >
          {notice.message}
        </li>
      ))}
    </ul>
  );
}

export function Problem({ error }: { error: ApiError | null }) {
  return (
    <div role="alert" className="empty:hidden">
      {error && (
        <p className="rounded-lg border-l-4 border-alert bg-alert-soft px-3 py-2">
          {error.message} {error.suggestion}
        </p>
      )}
    </div>
  );
}

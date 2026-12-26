import { allergenName, inWords, withCommas } from "@/lib/format";
import type { ApiError, Notice, VegType } from "@/lib/types";

/** `compact` hides the name where the menu needs the room. */
export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="flex min-h-11 min-w-11 items-center gap-2 font-display text-xl font-semibold text-leaf">
      <svg viewBox="0 0 32 32" className="size-9 shrink-0" aria-hidden="true">
        <rect width="32" height="32" rx="8" fill="#1b4d37" />
        <path d="M5 17h22c0 5-4.500 8-11 8S5 22 5 17Z" fill="#fffdf8" />
        <path
          d="M16 14c-4-3 3-4 0-8"
          fill="none"
          stroke="#f0a12b"
          strokeWidth="2.600"
          strokeLinecap="round"
        />
      </svg>
      <span className={`whitespace-nowrap ${compact ? "max-md:text-lg max-[23rem]:sr-only md:max-xl:sr-only" : ""}`}>Twiggy Genie</span>
    </span>
  );
}

/** Genie. It rocks and steams only while there is something to wait for. */
export function Bowl({ busy = false, className = "" }: { busy?: boolean; className?: string }) {
  return (
    <svg
      viewBox="0 0 32 34"
      className={`overflow-visible ${busy ? "bowl-busy" : ""} ${className}`}
      aria-hidden="true"
    >
      <g className="bowl-pot">
        <path d="M3 18h26c0 7-5 11-13 11S3 25 3 18Z" fill="var(--leaf)" />
      </g>
      <path className="bowl-steam" d="M10 15c-3-3 3-5 0-9" />
      <path className="bowl-steam" d="M16 14c-4-3 3-6 0-11" />
      <path className="bowl-steam" d="M22 15c-3-3 3-5 0-9" />
    </svg>
  );
}

/** A full page with one picture and one message: errors, a missing page, a slow start. */
export function StatusPage({
  art,
  title,
  className = "",
  children,
}: {
  art: React.ReactNode;
  title: string;
  className?: string;
  children?: React.ReactNode;
}) {
  return (
    <main
      className={`mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 p-6 ${className}`}
    >
      <Logo />
      <div className="my-2">{art}</div>
      <h1 className="text-4xl">{title}</h1>
      {children}
    </main>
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
    <span
      className="inline-flex gap-px"
      role="img"
      aria-label={`Spice ${level} of 5`}
      title={`Spice ${level} of 5`}
    >
      {[1, 2, 3, 4, 5].map((n) => (
        <svg
          key={n}
          viewBox="-32 -26 64 54"
          className={`w-4 ${n > level ? "opacity-25" : ""}`}
          aria-hidden="true"
        >
          <use href="#chilli" />
        </svg>
      ))}
    </span>
  );
}

/** The rating in the data. There are no review counts, so none are shown. */
export function Rating({ value, className = "" }: { value: number; className?: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1 font-semibold tabular-nums ${className}`}
      role="img"
      aria-label={`Rated ${value} of 5`}
    >
      <svg viewBox="0 0 20 20" className="size-4 shrink-0" aria-hidden="true">
        <path
          d="m10 1.800 2.500 5.300 5.800.7-4.300 4 1.200 5.700L10 14.600l-5.200 2.900L6 11.800l-4.300-4 5.800-.7Z"
          fill="var(--saffron)"
          stroke="#8a5a0a"
          strokeWidth="1"
          strokeLinejoin="round"
        />
      </svg>
      {value.toFixed(1)}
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
          {withCommas(inWords(notice.message))}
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
          {withCommas(`${error.message} ${error.suggestion ?? ""}`)}
        </p>
      )}
    </div>
  );
}

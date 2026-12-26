import { Art } from "./art/art";

/** The top of a page: one drawing, one title, one sentence, and sometimes one thing to do. */
export function PageHead({
  art,
  title,
  intro,
  children,
}: {
  art?: string;
  title: string;
  intro?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <header className="grid justify-items-start gap-2">
      {/* Some drawings are narrower than their box: line them up with the title. */}
      {art && (
        <Art
          name={art}
          className={`w-32 ${art === "ticket" ? "-ml-6" : art === "tickets" ? "" : "-ml-1.5"}`}
        />
      )}
      <h1 className="title wrap-anywhere">{title}</h1>
      {intro && <p className="max-w-prose text-soft">{intro}</p>}
      {children && <div className="mt-2">{children}</div>}
    </header>
  );
}

/** Nothing here yet: what the place is for, and the way on. */
export function EmptyState({
  art,
  title,
  children,
}: {
  art: string;
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="card grid justify-items-center gap-3 py-10 text-center sm:py-12">
      {/* The plate only fills the lower half of its box. */}
      <Art name={art} className={`w-32 ${art === "plate" ? "-mt-10" : ""}`} />
      <p className="heading">{title}</p>
      {children}
    </div>
  );
}

/** A quiet block in the place of something that is still loading. */
export function Skeleton({ className = "" }: { className?: string }) {
  return <span aria-hidden="true" className={`skeleton block rounded-2xl ${className}`} />;
}

export function CardSkeletons({ count = 3, label }: { count?: number; label: string }) {
  return (
    <div role="status" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <span className="sr-only">{label}</span>
      {Array.from({ length: count }, (_, i) => (
        <Skeleton key={i} className="h-40" />
      ))}
    </div>
  );
}

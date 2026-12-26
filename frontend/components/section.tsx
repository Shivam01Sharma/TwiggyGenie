import Link from "next/link";

/** A titled part of a page, with a way to see more of it. */
export function Section({
  id,
  title,
  intro,
  more,
  children,
}: {
  id: string;
  title: string;
  intro?: React.ReactNode;
  more?: [href: string, label: string];
  children: React.ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-1">
        <div>
          <h2 id={id} className="heading">
            {title}
          </h2>
          {intro && <p className="max-w-prose text-soft">{intro}</p>}
        </div>
        {more && (
          <Link
            className="inline-flex min-h-11 items-center font-semibold text-leaf underline underline-offset-4"
            href={more[0]}
          >
            {more[1]}
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}

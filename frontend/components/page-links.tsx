import Link from "next/link";

/** Links to the pages around the open one, and to the first and the last. */
export function PageLinks({
  page,
  pages,
  href,
}: {
  page: number;
  pages: number;
  href: (page: number) => string;
}) {
  if (pages < 2) return null;
  const near = [1, page - 1, page, page + 1, pages].filter((n) => n >= 1 && n <= pages);
  const shown = [...new Set(near)].sort((a, b) => a - b);
  return (
    <nav aria-label="Pages" className="flex flex-wrap items-center justify-center gap-2">
      {page > 1 && (
        <Link className="btn btn-quiet max-sm:hidden" href={href(page - 1)} rel="prev">
          Previous
        </Link>
      )}
      {shown.map((n, i) => (
        <span key={n} className="flex items-center gap-2">
          {i > 0 && n - shown[i - 1] > 1 && <span aria-hidden="true">…</span>}
          <Link
            className="btn btn-quiet min-w-11 px-2 tabular-nums aria-[current]:border-leaf aria-[current]:bg-leaf-soft aria-[current]:text-leaf"
            href={href(n)}
            aria-label={`Page ${n}`}
            aria-current={n === page ? "page" : undefined}
          >
            {n}
          </Link>
        </span>
      ))}
      {page < pages && (
        <Link className="btn btn-main max-sm:w-full" href={href(page + 1)} rel="next">
          Next page
        </Link>
      )}
    </nav>
  );
}

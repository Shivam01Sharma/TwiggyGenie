import Link from "next/link";
import { Logo } from "./bits";

const LINKS = [
  ["/explore", "Explore"],
  ["/genie", "Genie"],
  ["/group", "Order together"],
  ["/help", "Help"],
  ["/try-to-break-it", "Try to break it"],
  ["/evals", "Evals"],
];

/** The end of every page that scrolls. */
export function Footer() {
  return (
    <footer className="mt-auto shrink-0 border-t border-line bg-well">
      <div className="wrap flex flex-wrap items-center justify-between gap-x-8 gap-y-4 pt-8 pb-10">
        <div className="grid gap-1">
          <Logo />
          <p className="text-soft">Make a wish. Make it happen.</p>
        </div>
        <nav aria-label="Footer">
          <ul className="grid grid-cols-2 gap-x-10 sm:-mx-2.5 sm:flex sm:flex-wrap sm:gap-x-1">
            {LINKS.map(([href, label]) => (
              <li key={href}>
                <Link
                  className="inline-flex min-h-11 min-w-11 items-center sm:px-2.5 font-semibold underline-offset-4 hover:text-leaf hover:underline"
                  href={href}
                >
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </footer>
  );
}

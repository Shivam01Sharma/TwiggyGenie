import Link from "next/link";
import { Logo } from "./bits";
import { ThemeButton } from "./theme-button";

/** The header of the pages that need no login. */
export function PublicHeader({ link: [href, label] }: { link: [href: string, label: string] }) {
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-card pt-[env(safe-area-inset-top)]">
      <div className="wrap flex min-h-16 items-center gap-2">
      <Link href="/" className="mr-auto rounded-lg whitespace-nowrap">
        <Logo />
      </Link>
      <ThemeButton />
      <Link className="btn shrink-0 px-2 whitespace-nowrap text-leaf sm:px-4" href={href}>
        {label}
      </Link>
      </div>
    </header>
  );
}

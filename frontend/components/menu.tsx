"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon, type IconName } from "./icons";

type Item = { href: string; label: string; icon: IconName };

const HOME: Item = { href: "/", label: "Home", icon: "home" };
const EXPLORE: Item = { href: "/explore", label: "Explore", icon: "explore" };
const GENIE: Item = { href: "/genie", label: "Genie", icon: "genie" };
const DEALS: Item = { href: "/deals", label: "Deals", icon: "deals" };
const ORDERS: Item = { href: "/orders", label: "Orders", icon: "orders" };
const TOGETHER: Item = { href: "/group", label: "Together", icon: "together" };

const WIDE = [HOME, EXPLORE, GENIE, DEALS, ORDERS, TOGETHER];

/** The index of the page that is open, or -1. */
function useOpen(items: Item[]): number {
  const path = usePathname();
  return items.findIndex(({ href }) => path === href || path.startsWith(`${href}/`));
}

/** All columns are equally wide, so the marker slides with a transform alone. */
function Marker({ at }: { at: number }) {
  return (
    <span
      aria-hidden="true"
      className="menu-marker"
      data-off={at < 0 ? "" : undefined}
      style={{ transform: `translateX(${Math.max(at, 0) * 100}%)` }}
    >
      <span />
    </span>
  );
}

/** The menu in the header, from a tablet up. The icon stands above the word until there is room. */
export function TopMenu() {
  const open = useOpen(WIDE);
  return (
    <nav aria-label="Main" className="relative mx-auto hidden md:block">
      <Marker at={open} />
      <ul className="grid auto-cols-fr grid-flow-col">
        {WIDE.map(({ href, label, icon }, i) => (
          <li key={href}>
            <Link
              href={href}
              aria-current={i === open ? "page" : undefined}
              className="lively relative flex min-h-12 flex-col items-center justify-center rounded-xl px-2 text-base leading-tight font-semibold hover:text-leaf aria-[current]:text-leaf lg:flex-row lg:gap-2 lg:px-3"
            >
              <Icon name={icon} />
              {label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

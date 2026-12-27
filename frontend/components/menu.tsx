"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon, type IconName } from "./icons";

type Item = { href: string; label: string; icon: IconName; also?: string };

const HOME: Item = { href: "/", label: "Home", icon: "home" };
const EXPLORE: Item = { href: "/explore", label: "Explore", icon: "explore", also: "/restaurant/" };
const GENIE: Item = { href: "/genie", label: "Genie", icon: "genie" };
const DEALS: Item = { href: "/deals", label: "Deals", icon: "deals" };
const ORDERS: Item = { href: "/orders", label: "Orders", icon: "orders" };
const TOGETHER: Item = { href: "/group", label: "Together", icon: "together" };

/** The order on a phone: Genie in the middle, where a thumb finds it. */
const PHONE = [HOME, EXPLORE, GENIE, ORDERS, DEALS];
const WIDE = [HOME, EXPLORE, GENIE, DEALS, ORDERS, TOGETHER];

/** The index of the page that is open, or -1. */
function useOpen(items: Item[]): number {
  const path = usePathname();
  return items.findIndex(({ href, also }) => path === href || path.startsWith(also ?? `${href}/`));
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

/** Genie is what this app is about, so its tab is the one that shines. */
function GenieLight() {
  return (
    <span aria-hidden="true" className="genie-light">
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
          <li key={href} className={href === GENIE.href ? "relative p-0.5" : undefined}>
            <Link
              href={href}
              aria-current={i === open ? "page" : undefined}
              data-genie={href === GENIE.href ? "" : undefined}
              className={`lively relative flex flex-col items-center justify-center rounded-xl px-2 text-base leading-tight font-semibold lg:flex-row lg:gap-2 lg:px-3 ${
                href === GENIE.href
                  ? "genie-tab min-h-11 text-on-saffron"
                  : "min-h-12 hover:text-leaf aria-[current]:text-leaf"
              }`}
            >
              {href === GENIE.href && <GenieLight />}
              <Icon name={icon} />
              {label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

/**
 * The menu on a phone. It is the last thing in the page and sticks to the bottom of the screen, so
 * it keeps its own space and the end of a page is never under it.
 */
export function BottomMenu() {
  const open = useOpen(PHONE);
  return (
    <nav
      aria-label="Main"
      className="bottom-menu sticky bottom-0 z-20 shrink-0 border-t border-line bg-card px-[max(0.25rem,env(safe-area-inset-left))] pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      <div className="relative [--items:5]">
        <Marker at={open} />
        <ul className="grid grid-cols-5">
          {PHONE.map((item, i) => (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={i === open ? "page" : undefined}
                className="lively relative flex min-h-15 flex-col items-center justify-end gap-0.5 rounded-xl pb-1.5 text-sm leading-tight font-semibold aria-[current]:text-leaf"
              >
                {item === GENIE ? (
                  <span
                    data-genie
                    className="genie-tab absolute -top-7 grid size-14 place-items-center rounded-full text-on-saffron"
                  >
                    <GenieLight />
                    <Icon name={item.icon} className="size-8" />
                  </span>
                ) : (
                  <Icon name={item.icon} />
                )}
                {item.label}
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </nav>
  );
}

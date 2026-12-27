import { redirect } from "next/navigation";
import Link from "next/link";
import { Art } from "@/components/art/art";
import { Logo } from "@/components/bits";
import { getMe } from "@/lib/server";

const SAYINGS = [
  "Something spicy under ₹300",
  "Bhai, ek chicken biryani mangwa do",
  "Dinner in 30 minutes, no peanuts",
];

export default async function AuthLayout({ children }: { children: React.ReactNode }) {
  // A guest comes here to log in, because only an account can order.
  const me = await getMe();
  if (me && !me.is_guest) redirect("/");
  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <aside className="hidden bg-[#1b4d37] text-[#fffdf8] lg:block">
        <div className="sticky top-0 flex h-dvh flex-col justify-between gap-6 overflow-hidden p-12">
        <p className="font-display text-5xl leading-tight font-semibold">
          <span className="block">Make a wish.</span> Make it happen.
        </p>
        <Art name="stove" className="min-h-0 w-72 max-w-full shrink" />
        <ul className="grid gap-4">
          {SAYINGS.map((text, i) => (
            <li
              key={text}
              style={{ marginInlineStart: `${i * 3}rem` }}
              className="w-fit rounded-[18px] rounded-bl-[4px] bg-[#fffdf8] px-5 py-3 text-xl text-[#1e2a22]"
            >
              {text}
            </li>
          ))}
        </ul>
        <p className="max-w-md text-lg">
          Genie orders food for you. It finds a dish in your city, checks it against your diet and
          allergies, and orders only after you say yes.
        </p>
        </div>
      </aside>
      <main className="mx-auto flex w-full max-w-md flex-col justify-center gap-8 p-6">
        <Link href="/" className="w-fit rounded-lg">
          <Logo />
        </Link>
        <Art name="stove" className="-my-4 w-24 lg:hidden" />
        {children}
      </main>
    </div>
  );
}

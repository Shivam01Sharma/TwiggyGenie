import { redirect } from "next/navigation";
import { Logo } from "@/components/bits";
import { getMe } from "@/lib/server";

const SAYINGS = [
  "Something spicy under ₹300",
  "Bhai, ek chicken biryani mangwa do",
  "Dinner in 30 minutes, no peanuts",
];

export default async function AuthLayout({ children }: { children: React.ReactNode }) {
  if (await getMe()) redirect("/");
  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <aside className="hidden flex-col justify-between bg-[#1b4d37] p-12 text-[#fffdf8] lg:flex">
        <p className="max-w-md font-display text-5xl leading-tight font-semibold">
          Say what you feel like eating.
        </p>
        <ul className="grid gap-4">
          {SAYINGS.map((text, i) => (
            <li
              key={text}
              style={{ marginInlineStart: `${i * 3}rem` }}
              className="w-fit rounded-2xl rounded-bl-sm bg-[#fffdf8] px-5 py-3 text-xl text-[#1e2a22]"
            >
              {text}
            </li>
          ))}
        </ul>
        <p className="max-w-md text-lg">
          Genie finds it, checks it against your diet and allergies, and orders only after you say
          yes.
        </p>
      </aside>
      <main className="mx-auto flex w-full max-w-md flex-col justify-center gap-8 p-6">
        <Logo />
        {children}
      </main>
    </div>
  );
}

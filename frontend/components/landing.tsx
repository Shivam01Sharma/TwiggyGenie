import Link from "next/link";
import { Art } from "./art/art";
import { Logo } from "./bits";
import { PotHero } from "./pot";
import { ThemeButton } from "./theme-button";

const STEPS = [
  [
    "craving",
    "Tell Genie the craving",
    "Dish, price, time or mood, in English or Hinglish. If it isn't clear, Genie asks one question.",
  ],
  [
    "ticket",
    "Check the bill",
    "You see the dish, total, address and time first. Nothing is ordered until you say yes.",
  ],
  [
    "scooter",
    "Watch it arrive",
    "Follow your order from the kitchen to your door, right inside the chat.",
  ],
];

export function Landing() {
  return (
    <>
      <header className="sticky top-0 z-20 flex items-center gap-2 border-b border-line bg-card px-4 py-2 sm:px-8">
        <span className="mr-auto">
          <Logo />
        </span>
        <ThemeButton />
        <Link className="btn text-leaf" href="/login">
          Log in
        </Link>
      </header>
      <main>
        <PotHero>
          <div className="mt-7 flex flex-wrap gap-2.5">
            <Link className="btn bg-[#f0a12b] text-[#2a1b02] hover:opacity-90" href="/signup">
              Start ordering
            </Link>
            <Link className="btn border-[#8fb39d] hover:bg-[#245f45]" href="/guest">
              Try without an account
            </Link>
          </div>
        </PotHero>
        <section
          aria-label="How it works"
          className="mx-auto grid max-w-[1240px] gap-7 px-4 py-14 sm:px-10 md:grid-cols-3"
        >
          {STEPS.map(([art, title, text]) => (
            <div key={art}>
              <Art name={art} className="mb-2.5 w-36" />
              <h2 className="mb-1.5 text-2xl">{title}</h2>
              <p className="text-soft">{text}</p>
            </div>
          ))}
        </section>
        <section className="bg-[#f0a12b] text-[#2a1b02]">
          <div className="mx-auto grid max-w-[1240px] items-center gap-8 px-4 py-14 sm:px-10 md:grid-cols-[1fr_1.4fr]">
            <h2 className="text-[clamp(1.9rem,4vw,2.9rem)] leading-tight">
              Your allergies are checked three times.
            </h2>
            <ul className="grid gap-3.5 text-lg [&>li]:border-t-2 [&>li]:border-[#2a1b02] [&>li]:pt-3">
              <li>
                When a dish goes in the cart, when the bill is made, and again when the order is
                placed.
              </li>
              <li>
                A dish that breaks your diet or allergies can&apos;t be added, whatever anyone
                types.
              </li>
              <li>Above ₹2,000 or your usual budget, Genie asks you twice.</li>
            </ul>
          </div>
        </section>
        <section className="mx-auto max-w-[1240px] px-4 py-14 text-center">
          <h2 className="text-3xl">Use Genie from your own assistant</h2>
          <p className="mx-auto mt-2.5 mb-5 max-w-[36em] text-soft">
            Connect an MCP client with your personal token and get the same eight ordering tools,
            with the same safety checks.
          </p>
          <Link className="btn btn-main" href="/signup">
            Create an account
          </Link>
        </section>
      </main>
    </>
  );
}

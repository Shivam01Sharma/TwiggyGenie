import Link from "next/link";
import { Art } from "./art/art";
import { PotHero } from "./pot";
import { PublicHeader } from "./public-header";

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

const PROOF = [
  [
    "/try-to-break-it",
    "Try to break it",
    "Run seven attacks on our real server and read its answers: an allergen, a made-up confirmation, an order above the budget.",
    "Run the attacks",
  ],
  [
    "/evals",
    "See how Genie scores",
    "Every test request, passed or failed, with the answer times and the cost.",
    "Open the evals",
  ],
];

export function Landing() {
  return (
    <>
      <PublicHeader link={["/login", "Log in"]} />
      <main>
        <PotHero>
          <div className="flex flex-wrap gap-2.5">
            <Link className="btn bg-[#f0a12b] text-[#2a1b02] hover:opacity-90 max-sm:grow" href="/signup">
              Start ordering
            </Link>
            <Link className="btn border-[#8fb39d] hover:bg-[#245f45] max-sm:grow" href="/guest">
              Try without an account
            </Link>
          </div>
        </PotHero>
        <section
          aria-label="How it works"
          className="wrap grid gap-7 py-14 md:grid-cols-3"
        >
          {STEPS.map(([art, title, text]) => (
            <div key={art} className="reveal">
              {/* The ticket is narrower than the other drawings: line it up with the text. */}
              <Art name={art} className={`mb-2.5 w-36 ${art === "ticket" ? "-ml-7" : "-ml-2"}`} />
              <h2 className="heading mb-1.5">{title}</h2>
              <p className="text-soft">{text}</p>
            </div>
          ))}
        </section>
        <section className="bg-[#f0a12b] text-[#2a1b02]">
          <div className="reveal wrap grid items-center gap-8 py-14 md:grid-cols-[1fr_1.4fr]">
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
        <section
          aria-label="See for yourself"
          className="wrap grid gap-5 pt-14 md:grid-cols-2"
        >
          {PROOF.map(([href, title, text, action]) => (
            <div key={href} className="reveal card flex flex-col items-start gap-2">
              <h2 className="heading">{title}</h2>
              <p className="mb-3 text-soft">{text}</p>
              <Link className="btn btn-quiet mt-auto" href={href}>
                {action}
              </Link>
            </div>
          ))}
        </section>
        <section className="reveal wrap py-14 text-center">
          <h2 className="heading">Use Genie from your own assistant</h2>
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

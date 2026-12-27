"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { rupees } from "@/lib/format";
import { calm, useOnScreen } from "@/lib/motion";
import { Art } from "./art/art";
import { Icon } from "./icons";

/** Real rows of the menu data (Bengaluru), shown as examples: a visitor has no search results. */
const EXAMPLES = [
  ["dosa", "Mysore Masala Dosa", 272, "Sweet Corner 85", "Something spicy under ₹300"],
  ["chole", "Chole Bhature", 286, "Dosa Junction 97", "A big plate in 30 minutes"],
  ["kadai", "Kadai Paneer", 272, "Tadka Cafe 73", "Paneer, make it hot"],
  ["puri", "Pani Puri", 92, "Urban Junction 109", "Chaat under ₹100"],
] as const;
/** What Genie does with every wish. The seconds follow the cooking below: the dish rises at 1.5. */
const STEPS = [
  ["search", "Finds the dish", 1.5],
  ["shield", "Checks allergies", 2.1],
  ["lock", "Waits for your yes", 2.7],
] as const;
const INGREDIENTS = [
  ["chilli", 58, 300],
  ["tom", 540, 320],
  ["leafy", 84, 150],
  ["pan", 528, 176],
  ["lem", 150, 52],
  ["oni", 470, 62],
  ["chilli", 566, 440],
  ["leafy", 30, 428],
] as const;
const FLAMES = [
  [210, 0.8],
  [255, 1.1],
  [300, 1.35],
  [345, 1.1],
  [390, 0.8],
];

const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

/** The dish dives in, the ingredients follow, and the next dish rises on the steam. */
async function cook(root: SVGSVGElement, swap: () => void) {
  const all = (name: string) => [...root.querySelectorAll<SVGElement>(name)];
  const [dish] = all(".pot-dish");
  const [steam] = all(".djinn");
  const tossed = all(".toss");
  const down = dish.animate(
    [
      { transform: "none" },
      { transform: "translateY(-14px) scale(1.06)", offset: 0.3 },
      { transform: "translateY(148px) scale(.3) rotate(25deg)" },
    ],
    { duration: 520, easing: "ease-in", fill: "forwards" },
  );
  const sink = steam.animate([{ scale: "1 1" }, { scale: ".3 .02" }], {
    duration: 460,
    easing: "ease-in",
    fill: "forwards",
  });
  const tosses = tossed.map((item, n) => {
    const [, x, y] = INGREDIENTS[n];
    const dx = 300 - x + ((n % 3) - 1) * 46;
    const dy = 446 - y;
    const turn = n % 2 ? 1 : -1;
    return item.animate(
      [
        { transform: "none" },
        {
          transform: `translate(${dx * 0.55}px,${Math.min(dy * 0.2, -20) - 70}px) rotate(${turn * 200}deg)`,
          offset: 0.5,
          easing: "ease-in",
        },
        { transform: `translate(${dx}px,${dy + 70}px) rotate(${turn * 420}deg) scale(.7)` },
      ],
      { duration: 760, delay: 180 + n * 75, easing: "ease-out", fill: "forwards" },
    );
  });
  await wait(860);
  for (const part of all(".pot-body"))
    part.animate(
      [0, -4, 5, -5, 4, -3, 2, 0].map((r) => ({ transform: `rotate(${r}deg)` })),
      { duration: 760 },
    );
  all(".pot-drop").forEach((drop, n) => {
    const x = (n - 6.5) * 27;
    drop.animate(
      [
        { transform: "none", opacity: 1 },
        {
          transform: `translate(${x * 0.6}px,${-90 - (n % 5) * 24}px)`,
          opacity: 1,
          offset: 0.45,
          easing: "ease-in",
        },
        { transform: `translate(${x}px,40px)`, opacity: 0 },
      ],
      { duration: 800, delay: n * 30, easing: "ease-out" },
    );
  });
  await wait(620);
  swap();
  down.cancel();
  sink.cancel();
  steam.animate([{ scale: ".2 0" }, { scale: "1.14 1.1", offset: 0.65 }, { scale: "1 1" }], {
    duration: 720,
    easing: "ease-out",
  });
  dish.animate(
    [
      { transform: "translateY(148px) scale(.2) rotate(-200deg)" },
      { transform: "translateY(-22px) scale(1.14) rotate(9deg)", offset: 0.7 },
      { transform: "none" },
    ],
    { duration: 920, easing: "cubic-bezier(.2,.8,.3,1)" },
  );
  await wait(520);
  tosses.forEach((toss, n) => {
    toss.cancel();
    tossed[n].animate(
      [{ transform: "scale(0)" }, { transform: "scale(1.25)", offset: 0.7 }, { transform: "none" }],
      { duration: 380, delay: n * 35, fill: "backwards" },
    );
  });
  await wait(700);
}

export function PotHero({ children }: { children: React.ReactNode }) {
  const hero = useRef<HTMLElement>(null);
  const root = useRef<SVGSVGElement>(null);
  const busy = useRef(false);
  const wanted = useRef(0); // the newest choice, also one made while another dish is cooking
  const heroSeen = useOnScreen(hero);
  const potSeen = useOnScreen(root);
  const [picked, setPicked] = useState(0); // the wish
  const [served, setServed] = useState(0); // the dish on the steam and its label
  const [auto, setAuto] = useState(true);
  const [, name, price, place] = EXAMPLES[served];
  const wish = EXAMPLES[picked][4];

  const serve = useCallback(async (next: number) => {
    wanted.current = next;
    setPicked(next);
    if (busy.current) return;
    if (calm()) return setServed(next);
    busy.current = true;
    try {
      // Only the dish goes in and out: a choice made after it rose gets a turn of its own.
      for (let shown = -1; shown !== wanted.current; ) {
        await cook(root.current!, () => setServed((shown = wanted.current)));
      }
    } finally {
      busy.current = false;
    }
  }, []);

  useEffect(() => {
    if (!auto || !heroSeen || calm()) return;
    const timer = setInterval(() => {
      if (!document.hidden) void serve((served + 1) % EXAMPLES.length);
    }, 5200);
    return () => clearInterval(timer);
  }, [auto, heroSeen, served, serve]);

  return (
    <section ref={hero} className="overflow-clip bg-[#1b4d37] text-[#fffdf8]">
      <div className="wrap grid items-center gap-x-6 gap-y-7 py-8 lg:min-h-[min(780px,calc(100dvh-61px))] lg:grid-cols-[1fr_1.1fr] lg:py-6">
        <div className="lg:self-end">
          <h1 className="text-[clamp(2.6rem,5.8vw,4.6rem)] leading-[1.05]">
            <span className="step-in block">Make a wish.</span>
            <span className="step-in block text-[#fbd58e]" style={{ animationDelay: ".15s" }}>
              Make it happen.
            </span>
          </h1>
          <p className="mt-3 mb-6 max-w-[30em] text-xl text-[#d6e4d6]">
            <span className="sm:block">Hungry? Just say it.</span> Genie does the rest, and never
            orders without your yes.
          </p>
          {children}
        </div>
        <div className="relative lg:col-start-2 lg:row-span-2 lg:row-start-1">
          <svg
            ref={root}
            viewBox="0 0 600 690"
            aria-hidden="true"
            data-still={potSeen ? undefined : ""}
            className="max-h-[52dvh] w-full overflow-visible lg:max-h-[calc(100dvh-80px)]"
          >
            <circle cx="300" cy="270" r="262" fill="#245f45" />
            <circle cx="300" cy="250" r="196" fill="#2d7053" />
            <ellipse cx="300" cy="640" rx="230" ry="26" fill="#123726" />
            {FLAMES.map(([x, size], i) => (
              <g key={x} transform={`translate(${x} 646) scale(${size})`}>
                <g className="flame" style={{ animationDelay: `${-i * 0.13}s` }}>
                  <path d="M0 0C-30-8-22-38 0-66 20-38 30-8 0 0Z" fill="#f0a12b" />
                  <path d="M0 0C-15-5-11-22 0-36 11-22 15-5 0 0Z" fill="#fff0c2" />
                </g>
              </g>
            ))}
            <g className="pot-body" style={{ transformOrigin: "300px 612px" }}>
              <ellipse cx="300" cy="436" rx="196" ry="48" fill="#6b7a70" />
              <ellipse cx="300" cy="439" rx="180" ry="39" fill="#0f1612" />
              <ellipse cx="300" cy="451" rx="160" ry="27" fill="#d9531e" />
            </g>
            <g className="djinn">
              <path
                d="M300 450C236 404 380 384 318 344 276 316 184 318 168 268 162 232 200 212 228 226 240 192 298 180 326 206 352 180 410 192 416 230 454 226 462 282 416 298 376 312 372 334 358 358 340 392 344 412 300 450Z"
                fill="#fffdf8"
              />
              <path
                d="M300 450C344 412 340 392 358 358 372 334 376 312 416 298 454 284 454 240 428 230 436 270 380 284 350 298 326 312 350 340 336 368 326 396 318 420 300 450Z"
                fill="#cfe3d3"
              />
            </g>
            <g fill="none" stroke="#fffdf8" strokeWidth="7" strokeLinecap="round">
              <path className="wisp" d="M190 392q-16-18 0-38t0-34" />
              <path
                className="wisp"
                style={{ animationDelay: ".9s" }}
                d="M414 392q16-18 0-38t2-34"
              />
              <path
                className="wisp"
                style={{ animationDelay: "1.7s" }}
                d="M240 384q-12-15 0-32t0-28"
              />
            </g>
            <g transform="translate(300 146) scale(2.15)">
              <g className="pot-dish">
                <use href={`#${EXAMPLES[served][0]}`} />
              </g>
            </g>
            {INGREDIENTS.map(([art, x, y], i) => (
              <g key={i} transform={`translate(${x} ${y})`}>
                <g className="toss">
                  <g className="pot-bob" style={{ animationDelay: `${-i * 0.7}s` }}>
                    <use href={`#${art}`} transform="scale(1.35)" />
                  </g>
                </g>
              </g>
            ))}
            {Array.from({ length: 14 }, (_, i) => (
              <circle
                key={i}
                className="pot-drop"
                cx="300"
                cy="430"
                r={5 + (i % 4) * 2}
                fill={i % 3 ? "#f28a3c" : "#d9531e"}
                opacity="0"
              />
            ))}
            <g className="pot-body" style={{ transformOrigin: "300px 612px" }}>
              <path
                d="M104 440q-52-6-48 28t56 22M496 440q52-6 48 28t-56 22"
                stroke="#26332b"
                strokeWidth="18"
                fill="none"
              />
              <path
                d="M104 436A196 48 0 0 0 496 436Q492 612 300 612 108 612 104 436Z"
                fill="url(#iron)"
              />
              <path
                d="M104 436A196 48 0 0 0 496 436L494 450A194 50 0 0 1 106 450Z"
                fill="#84948a"
              />
              <path
                d="M136 500q12 60 66 84"
                stroke="#8c9c92"
                strokeWidth="10"
                fill="none"
                strokeLinecap="round"
                opacity=".6"
              />
            </g>
          </svg>
          <p
            key={name}
            className="step-in absolute bottom-[3%] left-1/2 w-max max-w-[94%] -translate-x-1/2 rounded-[14px] bg-[#fffdf8] px-4.5 py-2.5 text-center text-[#1e2a22] shadow-[0_6px_0_#123726]">
            <span className="block text-sm font-semibold text-[#7a4a00]">Example</span>
            <span className="block font-display text-xl leading-tight font-semibold">{name}</span>
            <span className="text-base text-[#59645b]">
              {rupees(price)} from {place}
            </span>
          </p>
        </div>
        <div
          role="group"
          aria-label="Example wishes"
          className="grid gap-4 rounded-2xl border border-[#2d7053] bg-[#173f2d] p-4 sm:p-5 lg:max-w-[33rem] lg:self-start"
        >
          <div>
            <p className="text-sm font-semibold text-[#d6e4d6]">You say</p>
            <p key={picked} className="font-display text-[1.35rem] leading-snug font-semibold sm:text-2xl">
              {wish.split(" ").map((word, i) => (
                <span key={i}>
                  <span className="step-in inline-block" style={{ animationDelay: `${i * 0.09}s` }}>
                    {word}
                  </span>{" "}
                </span>
              ))}
            </p>
          </div>
          <ol key={`steps-${picked}`} aria-label="Then Genie" className="grid grid-cols-3">
            {STEPS.map(([icon, text, at], i) => (
              <li key={icon} className="relative grid content-start justify-items-center gap-1.5">
                {i > 0 && (
                  <span
                    className="wish-line absolute top-[17px] right-[calc(50%+18px)] h-0.5 w-[calc(100%-36px)] bg-[#f0a12b]"
                    style={{ animationDelay: `${at - 0.4}s` }}
                  />
                )}
                <span className="relative grid size-9 place-items-center rounded-full border border-[#8fb39d]">
                  <span
                    className="tick absolute -inset-px grid place-items-center rounded-full bg-[#f0a12b] text-[#2a1b02]"
                    style={{ animationDelay: `${at}s` }}
                  >
                    <Icon name={icon} className="size-5" />
                  </span>
                </span>
                <span className="text-center text-sm leading-tight font-semibold text-balance">
                  {text}
                </span>
              </li>
            ))}
          </ol>
          <div className="flex items-center gap-2 border-t border-[#2d7053] pt-4">
            {EXAMPLES.map(([art, , , , ask], i) => (
              <button
                key={art}
                aria-label={ask}
                aria-pressed={i === picked}
                className="grid h-13 min-w-0 flex-1 place-items-center rounded-xl border-2 border-transparent bg-[#245f45] transition-transform hover:bg-[#2d7053] active:scale-95 aria-pressed:border-[#f0a12b] aria-pressed:bg-[#2d7053]"
                onClick={() => {
                  setAuto(false);
                  void serve(i);
                }}
              >
                <Art name={art} className="h-11 max-w-full" />
              </button>
            ))}
            <button
              className="grid size-11 shrink-0 place-items-center rounded-full border border-[#8fb39d] hover:bg-[#245f45] motion-reduce:hidden"
              aria-label={auto ? "Stop changing the dish" : "Keep changing the dish"}
              onClick={() => setAuto(!auto)}
            >
              <svg viewBox="0 0 24 24" className="size-5" fill="currentColor" aria-hidden="true">
                <path d={auto ? "M6 4h4v16H6zM14 4h4v16h-4z" : "M7 4l13 8-13 8Z"} />
              </svg>
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}

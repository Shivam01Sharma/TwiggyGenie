"use client";

import { useEffect, useRef } from "react";
import { STATUS, STEPS } from "@/lib/format";
import { calm, useOnScreen } from "@/lib/motion";
import type { Order } from "@/lib/types";
import {
  FAR,
  HOME,
  HOUSES,
  KITCHEN_WALLS,
  KITCHEN_WINDOW,
  LAMPS,
  RICKSHAW,
  ROAD,
  SKY,
} from "./art/scene-art";
import { SCOOTER } from "./art/sprite";

const STREET = 2290; // from the kitchen (0) to the door (1)
const NEAR_HOME = 0.93; // where the scooter waits until the backend says DELIVERED
const RIDE_MS = 20_000;

const Drawing = ({ markup, ...rest }: { markup: string } & React.SVGProps<SVGGElement>) => (
  <g {...rest} dangerouslySetInnerHTML={{ __html: markup }} />
);

/** Shows the real status and nothing else: no timer in here ever moves an order forward. */
export function TrackingScene({ order }: { order: Order }) {
  const { status } = order;
  const box = useRef<HTMLDivElement>(null);
  const seen = useOnScreen(box);
  const outAt = order.timeline.find((e) => e.status === "OUT_FOR_DELIVERY")?.at;
  const ride = useRef({ position: 0, began: 0, rickshaw: 1500, last: "" });

  // The ride. Everything that stays in place is CSS, chosen by data-stage.
  useEffect(() => {
    const root = box.current!;
    const now = ride.current;
    const arrivedLive = now.last === "OUT_FOR_DELIVERY" && status === "DELIVERED";
    if (now.last !== status) {
      if (status === "OUT_FOR_DELIVERY") {
        // Seen live: start now. Opened later: continue from the time it really left.
        const late = now.last || !outAt ? 0 : Math.max(0, Date.now() - Date.parse(outAt));
        now.began = performance.now() - late;
      }
      now.last = status;
    }
    const part = (name: string) => root.querySelector(name)!;
    const near = part(".s-near");
    const far = part(".s-far");
    const dash = part(".s-dash");
    const rickshaw = part(".s-rick");
    const wheels = root.querySelectorAll(".s-wheel");
    const paint = () => {
      const x = now.position * STREET;
      near.setAttribute("transform", `translate(${100 - x} 0)`);
      far.setAttribute("transform", `translate(${-x * 0.28} 0)`);
      dash.setAttribute("transform", `translate(${-(x % 100)} 0)`);
      rickshaw.setAttribute("transform", `translate(${now.rickshaw} 482) scale(-1.2 1.2)`);
      wheels.forEach((w) => w.setAttribute("transform", `rotate(${(x * 3.1) % 360})`));
    };

    const goal = status === "DELIVERED" ? 1 : status === "OUT_FOR_DELIVERY" ? NEAR_HOME : 0;
    const still = calm();
    if (goal === 0 || still || (goal === 1 && !arrivedLive && now.position < NEAR_HOME / 2)) {
      now.position = still && goal === NEAR_HOME ? 0.6 : goal;
      paint();
      return;
    }
    if (!seen) return;
    let frame = 0;
    let before = performance.now();
    const step = (time: number) => {
      const passed = Math.min(50, Math.max(0, time - before));
      before = time;
      if (goal === 1) {
        now.position = Math.min(
          1,
          now.position + passed * Math.max(0.00006, (1 - now.position) / 500),
        );
      } else {
        const t = Math.min(1, Math.max(0, time - now.began) / RIDE_MS);
        now.position = NEAR_HOME * (1 - (1 - t) ** 2);
      }
      now.rickshaw = now.rickshaw < -500 ? 1700 : now.rickshaw - passed * 0.42;
      paint();
      const riding = now.position < goal;
      root.toggleAttribute("data-riding", riding);
      if (riding) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(frame);
      root.removeAttribute("data-riding");
    };
  }, [status, outAt, seen]);

  // Petals, only when the delivery happens while the page is open.
  const before = useRef(status);
  useEffect(() => {
    const live = before.current !== status && status === "DELIVERED";
    before.current = status;
    if (live && !calm()) return petals(box.current!);
  }, [status]);

  const name = order.restaurant_name;
  return (
    <div
      ref={box}
      data-stage={status}
      data-still={seen ? undefined : ""}
      className="relative overflow-clip bg-[#f6b76a]"
    >
      <svg
        className="h-60 w-full max-w-none sm:h-80"
        viewBox="0 0 1200 560"
        preserveAspectRatio="xMidYMax slice"
        role="img"
        aria-label={`${name}: ${STATUS[status]}`}
      >
        <Drawing markup={SKY} />
        <Drawing markup={FAR} className="s-far" />
        <Drawing markup={ROAD} />
        <g className="s-near" transform="translate(100 0)">
          <Drawing markup={HOUSES} />
          <g transform="translate(300 450)">
            <Drawing markup={KITCHEN_WALLS} />
            <text
              x="-12"
              y="-204"
              fill="#fffdf8"
              textAnchor="middle"
              fontFamily="var(--font-display)"
              fontWeight="600"
              fontSize={Math.min(32, 480 / name.length)}
            >
              {name}
            </text>
            <Drawing markup={KITCHEN_WINDOW} />
          </g>
          <Drawing markup={HOME} transform="translate(2790 450)" />
          <Drawing markup={LAMPS} />
        </g>
        <path
          className="s-dash"
          d="M-200 512H1500"
          stroke="#fff6e0"
          strokeWidth="6"
          strokeDasharray="54 46"
        />
        <Drawing markup={RICKSHAW} className="s-rick" transform="translate(-600 482)" />
        <g transform="translate(600 516) scale(1.15)">
          <Drawing markup={SCOOTER} className="s-ride" />
        </g>
      </svg>
      {status === "CANCELLED" && (
        <p aria-hidden="true" className="stamp absolute top-6 right-5 sm:right-10">
          Cancelled
        </p>
      )}
    </div>
  );
}

function petals(box: HTMLElement): () => void {
  const { clientWidth: width, clientHeight: height } = box;
  const colours = ["#f0a12b", "#ffcf4d", "#e8642c"];
  const all = Array.from({ length: 50 }, (_, i) => {
    const petal = document.createElement("i");
    petal.className = "petal";
    petal.style.left = `${Math.random() * (width - 20)}px`;
    petal.style.background = colours[i % 3];
    box.append(petal);
    petal.animate(
      [
        { transform: "none", opacity: 1 },
        {
          transform: `translate(${Math.random() * 60 - 30}px,${height * 0.5}px) rotate(300deg)`,
          opacity: 1,
          offset: 0.5,
        },
        { transform: `translate(0,${height}px) rotate(700deg)`, opacity: 0 },
      ],
      {
        duration: 2200 + Math.random() * 1800,
        delay: 900 + Math.random() * 900,
        fill: "backwards",
      },
    ).onfinish = () => petal.remove();
    return petal;
  });
  return () => all.forEach((petal) => petal.remove());
}

/** The five real steps under the scene, with the time each one was reached. */
export function ProgressLine({ order, time }: { order: Order; time: (iso: string) => string }) {
  const reached = new Map(order.timeline.map((e) => [e.status, e.at]));
  return (
    <ol aria-label="Order progress" className="grid grid-cols-5">
      {STEPS.map((step) => {
        const at = reached.get(step);
        return (
          <li key={step} aria-current={step === order.status ? "step" : undefined}>
            <span aria-hidden="true" className="block h-1.5 overflow-hidden bg-line">
              <span
                className="progress-fill block h-full bg-saffron"
                data-on={at ? "" : undefined}
              />
            </span>
            <span
              className={`block pt-2 pr-1.5 text-[0.8125rem] leading-tight sm:text-base ${at ? "" : "text-soft"} ${step === order.status ? "font-semibold" : ""}`}
            >
              {STATUS[step]}
              {at && (
                <span className="hidden text-sm font-normal sm:block text-soft tabular-nums">
                  {time(at)}
                </span>
              )}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

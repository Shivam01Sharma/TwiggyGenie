"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { dishArt } from "@/lib/art";
import { count, rupees, spiceWord } from "@/lib/format";
import { skipMotion, useFirstLook } from "@/lib/motion";
import { tasteImage } from "@/lib/taste-image";
import type { Taste, Told } from "@/lib/types";
import { Art, DishArt } from "./art/art";
import { Spice } from "./bits";

const isTold = (story: Taste): story is Told => story.orders > 0;

/** What the user's own orders say about their taste, or where to begin. */
export function TasteStory({ story }: { story: Taste }) {
  return (
    <section aria-labelledby="taste-title" className="grid grid-cols-[minmax(0,1fr)] gap-4">
      <h2 id="taste-title" className="heading">
        Your taste story
      </h2>
      {isTold(story) ? <Story story={story} /> : <Beginning />}
    </section>
  );
}

function Beginning() {
  return (
    <div className="card flex flex-col items-start gap-5 sm:flex-row sm:items-center">
      <Art name="craving" className="-my-3 w-28 shrink-0" />
      <div className="grid justify-items-start gap-3">
        <p className="font-display text-2xl font-semibold">It starts with your first order</p>
        <p className="max-w-prose text-soft">
          Your favourite cuisine, how spicy you like it and the dish you keep coming back to will
          appear here, from your own orders only.
        </p>
        <Link className="btn btn-main" href="/explore?tab=dishes">
          Find a first dish
        </Link>
      </div>
    </div>
  );
}

function Story({ story }: { story: Told }) {
  const { dish, cuisine } = story;
  const card = useRef<HTMLDivElement>(null);
  useFirstLook(card);
  const facts: [label: string, value: React.ReactNode, more: React.ReactNode][] = [
    [
      "Favourite cuisine",
      cuisine.name,
      `${cuisine.orders} of ${count(story.orders, "order")}`,
    ],
    ["Spice level", spiceWord(story.spice), <Spice key="spice" level={Math.round(story.spice)} />],
    ["Total spent", rupees(story.total_spent), `in ${count(story.orders, "order")}`],
  ];
  return (
    <div
      ref={card}
      className="grid grid-cols-[minmax(0,1fr)] overflow-hidden rounded-2xl bg-[#1b4d37] text-[#fffdf8] md:grid-cols-[17rem_minmax(0,1fr)]"
      onPointerDown={(e) => skipMotion(e.currentTarget)}
    >
      <div
        className="grid place-items-center p-4"
        style={{ background: dishArt(dish.name, dish.cuisine).background }}
      >
        <DishArt dish={dish.name} cuisine={dish.cuisine} className="told-art w-44" />
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-5 p-5 sm:p-7">
        <div className="told">
          <p className="text-[#c9dccb]">Most ordered</p>
          <p className="font-display text-3xl leading-tight font-semibold wrap-anywhere">
            {dish.name}
          </p>
          <p className="text-[#c9dccb]">
            In {dish.orders} of {count(story.orders, "order")}
          </p>
        </div>
        <dl className="grid gap-4 sm:grid-cols-3">
          {facts.map(([label, value, more], i) => (
            <div
              key={label}
              className="told"
              style={{ animationDelay: `${250 + i * 150}ms` }}
            >
              <dt className="text-[#c9dccb]">{label}</dt>
              <dd className="font-display text-2xl leading-tight font-semibold">{value}</dd>
              <dd className="text-[#c9dccb]">{more}</dd>
            </div>
          ))}
        </dl>
        <SaveImage story={story} />
      </div>
    </div>
  );
}

function SaveImage({ story }: { story: Told }) {
  const [withTotal, setWithTotal] = useState(false);
  const [state, setState] = useState<"" | "busy" | "saved" | "failed">("");
  async function save() {
    if (state === "busy") return;
    setState("busy");
    try {
      const address = URL.createObjectURL(await tasteImage(story, withTotal));
      const link = document.createElement("a");
      link.href = address;
      link.download = "my-taste-story.png";
      link.click();
      setTimeout(() => URL.revokeObjectURL(address), 10_000);
      setState("saved");
    } catch {
      setState("failed");
    }
  }
  return (
    <div className="grid justify-items-start gap-2 border-t border-[#3d6b55] pt-4">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
        <button
          type="button"
          className="btn btn-saffron"
          aria-disabled={state === "busy"}
          onClick={() => void save()}
        >
          {state === "busy" ? "Drawing…" : "Save as an image"}
        </button>
        <label className="flex min-h-11 items-center gap-2">
          <input
            type="checkbox"
            className="size-5 accent-[#f0a12b]"
            checked={withTotal}
            onChange={(e) => setWithTotal(e.target.checked)}
          />
          Show the total spent
        </label>
      </div>
      <p className="text-base text-[#c9dccb]" role="status">
        {state === "saved"
          ? "Saved to your downloads."
          : state === "failed"
            ? "The image could not be made. Please try again."
            : "The image has no name, address or date in it."}
      </p>
    </div>
  );
}

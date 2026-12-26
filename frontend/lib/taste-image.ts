import { dishArt } from "./art";
import { count, rupees, spiceWord } from "./format";
import type { Told } from "./types";

const WIDTH = 1080;
const HEIGHT = 1350;
const EDGE = 90;
const GREEN = "#1b4d37";
const PAPER = "#fffdf8";
const PALE = "#c9dccb";
const SAFFRON = "#f0a12b";

/** One drawing of the page's own sprite, as a picture that a canvas can take. */
async function drawing(name: string): Promise<HTMLImageElement> {
  const sprite = document.getElementById(name)?.closest("svg")?.querySelector("defs");
  if (!sprite) throw new Error(`No drawing called ${name}`);
  const defs = new XMLSerializer().serializeToString(sprite);
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="600" viewBox="-64 -60 128 120">${defs}<use href="#${name}"/></svg>`;
  const image = new Image();
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  await image.decode();
  return image;
}

/**
 * The taste story as a PNG, drawn in the browser and sent nowhere. It holds what is written below
 * and nothing else: no name, address, date or restaurant, and the money only when asked for.
 */
export async function tasteImage(story: Told, withTotal: boolean): Promise<Blob> {
  const font = (of: string) => getComputedStyle(document.querySelector(of)!).fontFamily;
  const [display, text] = [font("h2"), font("body")];
  const { art, background } = dishArt(story.dish.name, story.dish.cuisine);
  const [picture] = await Promise.all([
    drawing(art),
    document.fonts.load(`600 60px ${display}`),
    document.fonts.load(`400 40px ${text}`),
  ]);
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const pen = canvas.getContext("2d")!;
  /** One line, made smaller until it fits. */
  const line = (words: string, y: number, size: number, colour: string, family = display) => {
    pen.fillStyle = colour;
    do {
      pen.font = `${family === display ? 600 : 400} ${size}px ${family}`;
      size -= 2;
    } while (pen.measureText(words).width > WIDTH - 2 * EDGE && size > 20);
    pen.fillText(words, EDGE, y);
  };

  pen.fillStyle = GREEN;
  pen.fillRect(0, 0, WIDTH, HEIGHT);
  pen.fillStyle = background;
  pen.beginPath();
  pen.roundRect(EDGE, 220, WIDTH - 2 * EDGE, 420, 48);
  pen.fill();
  pen.drawImage(picture, (WIDTH - 405) / 2, 240, 405, 380);

  line("My taste story", 160, 88, PAPER);
  const facts: [string, string][] = [
    ["Most ordered", story.dish.name],
    ["Favourite cuisine", story.cuisine.name],
    ["Spice level", `${spiceWord(story.spice)}, ${story.spice} of 5`],
    withTotal
      ? ["Total spent", `${rupees(story.total_spent)} in ${count(story.orders, "order")}`]
      : ["So far", count(story.orders, "order")],
  ];
  facts.forEach(([label, value], i) => {
    const y = 720 + i * 128;
    line(label, y, 34, PALE, text);
    line(value, y + 60, 56, PAPER);
  });
  line("Twiggy Genie", HEIGHT - 60, 42, SAFFRON);
  return new Promise((done, fail) =>
    canvas.toBlob((blob) => (blob ? done(blob) : fail(new Error("No picture"))), "image/png"),
  );
}

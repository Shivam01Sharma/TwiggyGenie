import { dishArt } from "@/lib/art";
import { SPRITE } from "./sprite";

/** Every drawing once per page. <Art> refers to them by name. */
export function ArtSprite() {
  return (
    <svg width="0" height="0" className="absolute" aria-hidden="true">
      <defs dangerouslySetInnerHTML={{ __html: SPRITE }} />
    </svg>
  );
}

export function Art({ name, className }: { name: string; className?: string }) {
  return (
    <svg viewBox="-64 -60 128 120" className={className} aria-hidden="true">
      <use href={`#${name}`} />
    </svg>
  );
}

export function DishArt({
  dish,
  cuisine,
  className,
}: {
  dish: string;
  cuisine?: string;
  className?: string;
}) {
  return <Art name={dishArt(dish, cuisine).art} className={className} />;
}

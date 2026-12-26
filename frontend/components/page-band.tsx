import { Art } from "./art/art";

/** The green band on top of a public page, so that it belongs with the landing page. */
export function PageBand({
  art,
  title,
  children,
}: {
  art: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <header className="bg-[#1b4d37] text-[#fffdf8]">
      <div className="mx-auto flex max-w-4xl items-center gap-10 px-4 py-10 sm:px-8 sm:py-14">
        <div className="grid min-w-0 grow gap-3">
          <Art name={art} className={`w-28 sm:hidden ${art === "ticket" ? "-ml-6" : "-ml-2"}`} />
          <h1 className="text-4xl sm:text-5xl">{title}</h1>
          <p className="max-w-[36em] text-lg text-[#d6e4d6]">{children}</p>
        </div>
        <span className="hidden size-52 shrink-0 place-items-center rounded-full bg-[#2d7053] sm:grid">
          <Art name={art} className="w-40" />
        </span>
      </div>
    </header>
  );
}

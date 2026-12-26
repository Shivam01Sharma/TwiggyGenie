import { Bowl } from "@/components/bits";

/** Between the pages of the app, under the header that stays. */
export default function Loading() {
  return (
    <main className="soon mx-auto flex grow flex-col items-center justify-center gap-3 p-6 text-center">
      <Bowl busy className="w-16" />
      <p role="status" className="font-display text-2xl font-semibold">
        One moment…
      </p>
      <p className="later text-soft">
        The server is waking up. This can take about a minute.
      </p>
    </main>
  );
}

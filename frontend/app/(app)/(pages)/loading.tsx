import { CardSkeletons, Skeleton } from "@/components/page";

/** The shape of a page while its data is on the way, between the header and the footer. */
export default function Loading() {
  return (
    <main className="soon wrap page min-h-dvh">
      <div className="grid gap-3">
        <Skeleton className="h-12 w-64 max-w-full" />
        <Skeleton className="h-6 w-96 max-w-full" />
      </div>
      <CardSkeletons count={6} label="One moment…" />
      <p className="later text-soft">The server is waking up. This can take about a minute.</p>
    </main>
  );
}

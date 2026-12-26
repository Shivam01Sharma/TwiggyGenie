import { Bowl, StatusPage } from "@/components/bits";

/** Shown while the backend is asked who the visitor is. On a free host it may be asleep. */
export default function Loading() {
  return (
    <StatusPage
      className="soon"
      art={<Bowl busy className="w-28" />}
      title="Warming up the kitchen"
    >
      <p role="status" className="later text-soft">
        The server is waking up. This can take about a minute.
      </p>
    </StatusPage>
  );
}

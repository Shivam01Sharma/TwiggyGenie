"use client";

import { Art } from "@/components/art/art";
import { StatusPage } from "@/components/bits";

export default function ErrorPage({ retry }: { error: unknown; retry: () => void }) {
  return (
    <StatusPage art={<Art name="shut" className="w-44" />} title="The kitchen is not answering">
      <p className="text-soft">
        The server may be waking up, which can take about a minute. Your cart and orders are safe.
      </p>
      <button className="btn btn-main self-start" onClick={() => retry()}>
        Try again
      </button>
    </StatusPage>
  );
}

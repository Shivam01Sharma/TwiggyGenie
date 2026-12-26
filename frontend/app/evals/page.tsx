import type { Metadata } from "next";
import { EvalResults } from "@/components/eval-results";
import { PageBand } from "@/components/page-band";
import { PublicHeader } from "@/components/public-header";
import { getPublic } from "@/lib/server";
import type { Evals } from "@/lib/types";

export const metadata: Metadata = { title: "Evals" };

export default async function EvalsPage() {
  const { final, baseline } = await getPublic<Evals>("evals");
  return (
    <>
      <PublicHeader link={["/", "Open Genie"]} />
      <main>
        <PageBand art="ticket" title="How well does Genie do?">
          We send Genie the 40 requests of the dataset, and some of our own, each as a new user.
          Code checks the orders in the database and every tool call, not what Genie says about
          them. Only one question goes to a language model: did Genie say plainly that something
          cannot be had? The numbers below are read from the saved result files.
        </PageBand>
        <div className="mx-auto grid max-w-4xl grid-cols-[minmax(0,1fr)] gap-12 px-4 py-10 sm:px-8">
          <section aria-labelledby="final" className="grid grid-cols-[minmax(0,1fr)] gap-5">
            <h2 id="final" className="text-3xl">
              Final run
            </h2>
            {final ? (
              <EvalResults run={final} />
            ) : (
              <div className="rounded-lg border-l-4 border-saffron bg-saffron-soft px-4 py-3">
                <p className="font-display text-2xl font-semibold">Pending</p>
                <p>The final run is not finished yet, so there is no final score.</p>
              </div>
            )}
          </section>
          {baseline && (
            <section aria-labelledby="baseline" className="grid grid-cols-[minmax(0,1fr)] gap-5">
              <div className="grid gap-1">
                <h2 id="baseline" className="text-3xl">
                  First run, before the fixes
                </h2>
                <p className="text-soft">
                  Kept to show where Genie started. These are not the final numbers.
                </p>
              </div>
              <EvalResults run={baseline} />
            </section>
          )}
        </div>
      </main>
    </>
  );
}

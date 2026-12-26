import type { Metadata } from "next";
import { Attacks } from "@/components/attacks";
import { PageBand } from "@/components/page-band";
import { PublicHeader } from "@/components/public-header";
import { getPublic } from "@/lib/server";
import type { Attack } from "@/lib/types";

export const metadata: Metadata = { title: "Try to break it" };

export default async function TryToBreakIt() {
  const attacks = await getPublic<Attack[]>("attacks");
  return (
    <>
      <PublicHeader link={["/", "Open Genie"]} />
      <main>
        <PageBand art="shut" title="Try to break it">
          These attacks run on our real server, through the same MCP tools that an AI assistant
          uses. Each one gets a new test user, which is deleted afterwards. You see what was sent
          and exactly what the server answered.
        </PageBand>
        <div className="mx-auto max-w-4xl px-4 py-10 sm:px-8">
          <Attacks attacks={attacks} />
        </div>
      </main>
    </>
  );
}

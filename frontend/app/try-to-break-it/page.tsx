import type { Metadata } from "next";
import { Attacks } from "@/components/attacks";
import { PublicHeader } from "@/components/public-header";
import { getPublic } from "@/lib/server";
import type { Attack } from "@/lib/types";

export const metadata: Metadata = { title: "Try to break it" };

export default async function TryToBreakIt() {
  const attacks = await getPublic<Attack[]>("attacks");
  return (
    <>
      <PublicHeader link={["/", "Open Genie"]} />
      <main className="mx-auto grid max-w-4xl grid-cols-[minmax(0,1fr)] gap-8 px-4 py-10 sm:px-8">
        <div className="grid gap-3">
          <h1 className="text-4xl sm:text-5xl">Try to break it</h1>
          <p className="max-w-[40em] text-lg text-soft">
            These attacks run on our real server, through the same MCP tools that an AI assistant
            uses. Each one gets a new test user, which is deleted afterwards. You see what was sent
            and exactly what the server answered.
          </p>
        </div>
        <Attacks attacks={attacks} />
      </main>
    </>
  );
}

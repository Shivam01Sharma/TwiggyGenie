import type { Metadata } from "next";
import Link from "next/link";
import { AskWith } from "@/components/ask-about";
import { Answers, OrderProblem } from "@/components/help";
import { PageHead } from "@/components/page";
import { VisitorHeader } from "@/components/visitor-header";
import { getMe, needsSetup } from "@/lib/server";

export const metadata: Metadata = { title: "Help" };

/** Open to everybody. Orders and Genie need a login. */
export default async function Help({ searchParams }: PageProps<"/help">) {
  const { topic } = await searchParams;
  const me = await getMe();
  const ready = me != null && !needsSetup(me);
  return (
    <>
      <VisitorHeader />
      <main className="wrap page gap-10!">
        <PageHead
          title="Help"
          intro="Twiggy Genie is a demo without a human support team. Here is what you can do yourself, and what Genie can look up for you."
        >
          {ready ? (
            <AskWith text="I need help: " />
          ) : (
            <Link className="btn btn-main" href="/login">
              Log in to see your orders
            </Link>
          )}
        </PageHead>
        {ready && <OrderProblem />}
        <Answers topic={typeof topic === "string" ? topic : null} />
      </main>
    </>
  );
}

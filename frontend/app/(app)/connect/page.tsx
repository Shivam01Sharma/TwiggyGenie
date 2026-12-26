import type { Metadata } from "next";
import { TokenManager } from "@/components/token-manager";
import { Art } from "@/components/art/art";
import { MCP_URL, requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Connect" };

export default async function Connect() {
  await requireMe();
  return (
    <main className="min-h-0 grow overflow-y-auto px-4 py-8 sm:px-8">
      <div className="mx-auto grid max-w-3xl gap-8">
        <header className="grid gap-2">
          <Art name="key" className="w-32" />
          <h1 className="text-4xl">Use Genie from your own assistant</h1>
          <p className="text-soft">
            Any MCP client can search, fill your cart and order with your account. Your diet and
            allergy rules apply there too.
          </p>
        </header>
        <TokenManager mcpUrl={MCP_URL} />
      </div>
    </main>
  );
}

import type { Metadata } from "next";
import { ConnectedApps, ConnectLink } from "@/components/connect-link";
import { TokenManager } from "@/components/token-manager";
import { Art } from "@/components/art/art";
import { linkAddress, MCP_URL, requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Connect" };

export default async function Connect() {
  await requireMe();
  const link = await linkAddress();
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
        {link && (
          <>
            <ConnectLink mcpUrl={link} />
            <ConnectedApps />
            <div className="grid gap-1 pt-4">
              <h2 className="text-3xl">Or use a token</h2>
              <p className="text-soft">
                For apps that cannot open a login page, and for scripts. You paste it yourself.
              </p>
            </div>
          </>
        )}
        <TokenManager mcpUrl={link ?? MCP_URL} />
      </div>
    </main>
  );
}

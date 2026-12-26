import type { Metadata } from "next";
import { ConnectedAppsSection } from "@/components/connected-apps";
import { PageHead } from "@/components/page";
import { ProfileSettings } from "@/components/profile-settings";
import { linkAddress, MCP_URL, requireReady } from "@/lib/server";

export const metadata: Metadata = { title: "Profile" };

export default async function ProfilePage() {
  const me = await requireReady();
  const link = await linkAddress();
  return (
    <main className="wrap page">
      <PageHead
        title="Your profile"
        intro={
          <span className="wrap-anywhere">
            {me.is_guest
              ? "Guest visit. Logging out ends it, and its orders cannot be opened again."
              : me.email}
          </span>
        }
      />
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-x-8 gap-y-12 lg:grid-cols-2">
        <div className="grid grid-cols-[minmax(0,1fr)] gap-8">
          <ProfileSettings me={me} />
        </div>
        <ConnectedAppsSection link={link} mcpUrl={MCP_URL} />
      </div>
    </main>
  );
}

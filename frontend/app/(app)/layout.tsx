import { GenieProvider } from "@/components/genie-provider";
import { Header } from "@/components/header";
import { HeartsProvider } from "@/components/heart";
import { BottomMenu } from "@/components/menu";
import { PassportProvider } from "@/components/passport";
import { ReorderProvider } from "@/components/reorder";
import { ScreenSize } from "@/components/screen-size";
import { Toasts } from "@/components/toasts";
import { getMe, needsSetup } from "@/lib/server";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const me = await getMe();
  // Signed out: "/" is the landing page, and the other pages ask for a login (requireReady).
  if (!me || needsSetup(me)) return children;
  return (
    <GenieProvider key={me.id} userId={me.id} guest={me.is_guest}>
      <HeartsProvider>
        <ReorderProvider>
          <PassportProvider>
            <div className="shell">
              <ScreenSize />
              <Header me={me} />
              {children}
              <BottomMenu />
              <Toasts />
            </div>
          </PassportProvider>
        </ReorderProvider>
      </HeartsProvider>
    </GenieProvider>
  );
}

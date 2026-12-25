import { redirect } from "next/navigation";
import { GenieProvider } from "@/components/genie-provider";
import { Header } from "@/components/header";
import { getMe, needsSetup } from "@/lib/server";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const me = await getMe();
  if (!me) redirect("/login");
  if (needsSetup(me)) redirect("/onboarding");
  return (
    <GenieProvider key={me.id} userId={me.id}>
      <div className="flex h-dvh flex-col">
        <Header />
        {children}
      </div>
    </GenieProvider>
  );
}

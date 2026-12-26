import { getMe, needsSetup } from "@/lib/server";
import { PublicHeader } from "./public-header";

/** For pages that are open to everybody. Who is logged in already has the header of the app. */
export async function VisitorHeader() {
  const me = await getMe();
  return me && !needsSetup(me) ? null : <PublicHeader link={["/", "Open Genie"]} />;
}

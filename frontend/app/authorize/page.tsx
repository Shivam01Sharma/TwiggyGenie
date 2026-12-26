import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { Approval } from "@/components/approval";
import { Art } from "@/components/art/art";
import { StatusPage } from "@/components/bits";
import { appRequest, withApp } from "@/lib/app-request";
import { getMe, getMine, needsSetup } from "@/lib/server";
import type { AppRequest } from "@/lib/types";

export const metadata: Metadata = { title: "Connect an app", robots: { index: false } };

function Stopped({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <StatusPage art={<Art name="shut" className="w-44" />} title={title}>
      <p className="text-soft">{children}</p>
      <Link className="btn btn-main self-start" href="/genie">
        Go to Genie
      </Link>
    </StatusPage>
  );
}

/** Where /authorize of the backend sends the browser when an app wants to connect. */
export default async function Authorize({ searchParams }: PageProps<"/authorize">) {
  const { request, problem } = await searchParams;
  if (problem === "busy") {
    return (
      <Stopped title="Too many attempts">
        Wait ten minutes, then connect again from the app. Nothing was connected.
      </Stopped>
    );
  }
  const id = appRequest(request);
  if (problem || !id) {
    return (
      <Stopped title="This app cannot connect">
        It sent a request that Twiggy Genie does not accept. Nothing was connected. Remove Twiggy
        Genie in the app, then add it again.
      </Stopped>
    );
  }
  const me = await getMe();
  if (!me) redirect(withApp("/login", id));
  const asked = await getMine<AppRequest>(`oauth/requests/${id}`);
  if (!asked) {
    return (
      <Stopped title="This request has ended">
        It was already answered, or it took too long. If the app is not connected, connect again
        from there.
      </Stopped>
    );
  }
  if (needsSetup(me)) redirect(withApp("/onboarding", id));
  return <Approval id={id} asked={asked} account={me.email ?? "a guest"} />;
}

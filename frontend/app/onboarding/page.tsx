import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Art } from "@/components/art/art";
import { Logo } from "@/components/bits";
import { ProfileForm } from "@/components/profile-form";
import { appRequest, nextPage } from "@/lib/app-request";
import { needsSetup, requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Set up" };

export default async function Onboarding({ searchParams }: PageProps<"/onboarding">) {
  const me = await requireMe();
  const next = nextPage(appRequest((await searchParams).app));
  if (!needsSetup(me)) redirect(next);
  return (
    <main className="mx-auto grid max-w-2xl gap-8 px-4 py-8 sm:py-12">
      <Logo />
      <div className="grid gap-2">
        <Art name="scooter" className="w-36" />
        <h1 className="text-4xl">Tell Genie the basics</h1>
        <p className="text-soft">Asked once, used for every order. You can change it any time.</p>
      </div>
      <ProfileForm me={me} firstTime next={next} />
    </main>
  );
}

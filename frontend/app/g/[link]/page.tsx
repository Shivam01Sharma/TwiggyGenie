import type { Metadata } from "next";
import { cookies } from "next/headers";
import { Footer } from "@/components/footer";
import { FriendVisit, Over } from "@/components/group-friend";
import { PublicHeader } from "@/components/public-header";
import { friendCookie, friendFetch } from "@/lib/server";
import type { ApiError, Group, GroupLink } from "@/lib/types";

export const metadata: Metadata = {
  title: "Join a group order",
  description: "Choose your own dishes. No account needed.",
  robots: { index: false, follow: false }, // the address is the key
};

/** The answer or the backend's refusal. Throws when it is down, so error.tsx can say so. */
async function ask<T>(path: string, secret: string): Promise<[T | null, ApiError | null]> {
  const response = await friendFetch(path, encodeURIComponent(secret));
  if (response.status >= 500) throw new Error(`GET /api/friend/${path}: ${response.status}`);
  const body = await response.json();
  return response.ok ? [body, null] : [null, body];
}

export default async function JoinGroup({ params }: PageProps<"/g/[link]">) {
  const link = decodeURIComponent((await params).link);
  const session = (await cookies()).get(friendCookie(link))?.value;
  const [[about, refused], [joined]] = await Promise.all([
    ask<GroupLink>("link", link),
    session ? ask<Group>("group", session) : ([null, null] as const),
  ]);
  return (
    <>
      <PublicHeader link={["/", "About"]} />
      {about || joined ? (
        <FriendVisit link={link} about={about} joined={joined} />
      ) : (
        <Over error={refused} />
      )}
      <Footer />
    </>
  );
}

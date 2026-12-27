import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { GuestForm } from "@/components/guest-form";
import { getMe } from "@/lib/server";

export const metadata: Metadata = { title: "Try as a guest" };

export default async function Guest() {
  if (await getMe()) redirect("/");
  return <GuestForm />;
}

import type { Metadata } from "next";
import { GuestForm } from "@/components/guest-form";

export const metadata: Metadata = { title: "Try as a guest" };

export default function Guest() {
  return <GuestForm />;
}

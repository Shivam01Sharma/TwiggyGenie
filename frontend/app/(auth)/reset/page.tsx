import type { Metadata } from "next";
import { ResetForm } from "@/components/recovery";

export const metadata: Metadata = { title: "Set a new password" };

export default function Reset() {
  return <ResetForm />;
}

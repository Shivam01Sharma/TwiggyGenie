import type { Metadata } from "next";
import { AuthForm } from "@/components/auth-form";
import { appRequest } from "@/lib/app-request";

export const metadata: Metadata = { title: "Create account" };

export default async function Signup({ searchParams }: PageProps<"/signup">) {
  return <AuthForm mode="signup" app={appRequest((await searchParams).app)} />;
}

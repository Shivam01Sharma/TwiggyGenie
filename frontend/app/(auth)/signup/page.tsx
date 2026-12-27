import type { Metadata } from "next";
import { AuthForm } from "@/components/auth-form";
import { appRequest, orderRequest } from "@/lib/app-request";

export const metadata: Metadata = { title: "Create account" };

export default async function Signup({ searchParams }: PageProps<"/signup">) {
  const { app, order } = await searchParams;
  return <AuthForm mode="signup" app={appRequest(app)} order={orderRequest(order)} />;
}

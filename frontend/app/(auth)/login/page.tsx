import type { Metadata } from "next";
import { AuthForm } from "@/components/auth-form";
import { appRequest } from "@/lib/app-request";

export const metadata: Metadata = { title: "Log in" };

export default async function Login({ searchParams }: PageProps<"/login">) {
  const { expired, app } = await searchParams;
  return <AuthForm mode="login" expired={expired !== undefined} app={appRequest(app)} />;
}

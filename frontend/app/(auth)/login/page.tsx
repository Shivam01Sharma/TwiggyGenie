import type { Metadata } from "next";
import { AuthForm } from "@/components/auth-form";
import { appRequest, orderRequest } from "@/lib/app-request";

export const metadata: Metadata = { title: "Log in" };

export default async function Login({ searchParams }: PageProps<"/login">) {
  const { expired, app, order } = await searchParams;
  return (
    <AuthForm
      mode="login"
      expired={expired !== undefined}
      app={appRequest(app)}
      order={orderRequest(order)}
    />
  );
}

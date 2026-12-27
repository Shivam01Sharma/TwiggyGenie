import type { Metadata } from "next";
import { Checkout } from "@/components/checkout";
import { requireReady } from "@/lib/server";

export const metadata: Metadata = { title: "Your bill" };

export default async function CheckoutPage({ searchParams }: PageProps<"/checkout">) {
  await requireReady();
  const { cart } = await searchParams;
  return (
    <main className="wrap page">
      <Checkout cartKept={cart === "kept"} />
    </main>
  );
}

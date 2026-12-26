import type { Metadata } from "next";
import { Checkout } from "@/components/checkout";
import { requireReady } from "@/lib/server";

export const metadata: Metadata = { title: "Your bill" };

export default async function CheckoutPage() {
  await requireReady();
  return (
    <main className="wrap page">
      <Checkout />
    </main>
  );
}

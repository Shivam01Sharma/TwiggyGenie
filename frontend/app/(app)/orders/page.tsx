import type { Metadata } from "next";
import { OrderHistory } from "@/components/order-history";
import { requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Orders" };

export default async function Orders() {
  await requireMe();
  return (
    <main className="min-h-0 grow overflow-y-auto px-4 py-8 sm:px-8">
      <div className="mx-auto grid max-w-5xl gap-6">
        <h1 className="text-4xl">Your orders</h1>
        <OrderHistory />
      </div>
    </main>
  );
}

import type { Metadata } from "next";
import Link from "next/link";
import { Art } from "@/components/art/art";
import { OrderHistory } from "@/components/order-history";
import { requireMe } from "@/lib/server";

export const metadata: Metadata = { title: "Orders" };

export default async function Orders() {
  await requireMe();
  return (
    <main className="min-h-0 grow overflow-y-auto px-4 py-8 sm:px-8">
      <div className="mx-auto grid max-w-5xl gap-6">
        <header className="grid gap-2">
          <Art name="scooter" className="w-32" />
          <h1 className="text-4xl">Your orders</h1>
          <p className="text-soft">Orders under way are followed live here, older ones are kept.</p>
          <Link className="btn btn-quiet justify-self-start" href="/group">
            Order together with friends
          </Link>
        </header>
        <OrderHistory />
      </div>
    </main>
  );
}

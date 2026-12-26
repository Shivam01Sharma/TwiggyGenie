import type { Metadata } from "next";
import Link from "next/link";
import { OrderHistory } from "@/components/order-history";
import { PageHead } from "@/components/page";
import { requireReady } from "@/lib/server";

export const metadata: Metadata = { title: "Orders" };

export default async function Orders() {
  await requireReady();
  return (
    <main className="wrap page">
      <PageHead
        art="scooter"
        title="Your orders"
        intro="Orders under way are followed live here, older ones are kept."
      >
        <Link className="btn btn-quiet" href="/group">
          Order together with friends
        </Link>
      </PageHead>
      <OrderHistory />
    </main>
  );
}

import type { Metadata } from "next";
import Link from "next/link";
import { Art } from "@/components/art/art";
import { StatusPage } from "@/components/bits";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <StatusPage art={<Art name="plate" className="-mt-12 w-44" />} title="This page is not on the menu">
      <p className="text-soft">The address may be mistyped, or the page has moved.</p>
      <Link className="btn btn-main self-start" href="/">
        Back to the start
      </Link>
    </StatusPage>
  );
}

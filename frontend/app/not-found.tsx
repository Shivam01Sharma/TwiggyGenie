import Link from "next/link";
import { Logo } from "@/components/bits";

export default function NotFound() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 p-6">
      <Logo />
      <h1 className="text-3xl">This page is not on the menu</h1>
      <Link className="btn btn-main self-start" href="/">
        Back to Genie
      </Link>
    </main>
  );
}

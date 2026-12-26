"use client";

import { useRouter } from "next/navigation";
import { useGenie } from "./genie-provider";
import { Icon } from "./icons";

/** Opens the chat with the restaurant's name in the message box. The user writes the rest. */
export function AskAbout({ name }: { name: string }) {
  const router = useRouter();
  const { prepare } = useGenie();
  return (
    <button
      className="btn lively border-[#1e2a22] bg-[#fffdf8] text-[#1e2a22]"
      onClick={() => {
        prepare(`${name}: `);
        router.push("/genie");
      }}
    >
      <Icon name="genie" className="size-6" />
      Ask Genie about this place
    </button>
  );
}

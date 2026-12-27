"use client";

import { useRouter } from "next/navigation";
import { useGenie } from "./genie-provider";
import { Icon } from "./icons";

/**
 * Says words to Genie at once. While a bill waits for its yes, or Genie is answering, they only
 * wait in the message box, so that nothing said here can answer that bill.
 */
export function useAskGenie(): (text: string) => void {
  const { chat, streaming, prepare, send } = useGenie();
  const last = chat.messages.at(-1);
  const billWaits = last?.role === "genie" && last.preview != null;
  return (text) => (streaming || billWaits ? prepare(text.trim()) : send(text.trim()));
}

/** Opens the chat with these words in the message box. They are not sent. */
export function AskWith({
  text,
  className = "btn-main",
  children = "Ask Genie",
}: {
  text: string;
  className?: string;
  children?: React.ReactNode;
}) {
  const router = useRouter();
  const { prepare } = useGenie();
  return (
    <button
      type="button"
      className={`btn lively ${className}`}
      onClick={() => {
        prepare(text);
        router.push("/genie");
      }}
    >
      <Icon name="genie" />
      {children}
    </button>
  );
}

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

"use client";

import { usePathname, useRouter } from "next/navigation";
import { useCallback } from "react";
import { useGenie } from "@/components/genie-provider";

/** Sends a message from any page and opens the chat, where the answer comes in. */
export function useAskGenie(): (text: string) => void {
  const router = useRouter();
  const path = usePathname();
  const { send } = useGenie();
  return useCallback(
    (text: string) => {
      if (!text.trim()) return;
      send(text);
      if (path !== "/genie") router.push("/genie");
    },
    [path, router, send],
  );
}

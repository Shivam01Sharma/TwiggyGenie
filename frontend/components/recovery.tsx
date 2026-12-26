"use client";

import { useEffect, useRef } from "react";
import { restartAt } from "@/lib/api";
import { Copy } from "./token-manager";

function Code({ code }: { code: string }) {
  return (
    <div className="grid gap-3 rounded-2xl bg-saffron-soft p-4">
      <p>
        <strong>Save this recovery code now.</strong> It is shown only once. If you forget your
        password, you need it to set a new one.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <code className="min-w-0 rounded-lg bg-card px-3 py-2 font-mono text-base break-all">
          {code}
        </code>
        <Copy text={code} what="recovery code" />
      </div>
    </div>
  );
}

/** Shown in place of the form after a signup or a reset. */
export function SaveCode({ code, title }: { code: string; title: string }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  return (
    <div className="grid gap-4">
      <h1 ref={heading} tabIndex={-1} className="text-3xl outline-none!">
        {title}
      </h1>
      <Code code={code} />
      <button className="btn btn-main" onClick={() => restartAt("/")}>
        I have saved it, continue
      </button>
    </div>
  );
}

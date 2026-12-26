"use client";

import { useCallback, useEffect, useState } from "react";
import { call, errorOf } from "@/lib/api";
import { day } from "@/lib/format";
import type { ApiError, ConnectedApp } from "@/lib/types";
import { Problem } from "./bits";
import { Copy, Snippet } from "./token-manager";

function Steps({ title, note, children }: { title: string; note: string; children: React.ReactNode }) {
  return (
    <div className="grid min-w-0 gap-2 border-t border-line pt-4">
      <h3 className="text-lg">{title}</h3>
      <ol className="grid list-decimal gap-1 pl-6 marker:text-soft">{children}</ol>
      <p className="text-base text-soft">{note}</p>
    </div>
  );
}

const Site = ({ href, children }: { href: string; children: React.ReactNode }) => (
  <a
    className="font-semibold text-leaf underline underline-offset-4"
    href={href}
    target="_blank"
    rel="noreferrer"
  >
    {children}
  </a>
);

/** Connecting with nothing but the address. The app then opens our approval page. */
export function ConnectLink({ mcpUrl }: { mcpUrl: string }) {
  return (
    <section className="panel grid grid-cols-[minmax(0,1fr)] gap-4 p-4 sm:p-6">
      <h2 className="text-2xl">Connect with a link</h2>
      <p>Give your assistant this address. It opens a page here where you allow it to order.</p>
      <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-leaf-soft p-4">
        <code className="min-w-0 grow font-mono text-base break-all">{mcpUrl}</code>
        <Copy text={mcpUrl} what="address" />
      </div>
      <Steps
        title="Claude"
        note="On the Free plan you can add one custom connector. In a Team or Enterprise plan an owner adds it first."
      >
        <li>
          Open <Site href="https://claude.ai/customize/connectors">Connectors</Site>, then choose
          Add and “Add custom connector”.
        </li>
        <li>Paste the address and choose Continue.</li>
        <li>For the sign-in choose OAuth with automatic registration (DCR), then Add.</li>
        <li>Connect it, log in here and choose Allow.</li>
      </Steps>
      <Steps
        title="ChatGPT"
        note="OpenAI offers this on the web for Business, Enterprise and Edu plans."
      >
        <li>
          Open <Site href="https://chatgpt.com/plugins">Plugins</Site>, choose the plus button, then
          “Add custom MCP server”.
        </li>
        <li>Enter a name, paste the address and choose OAuth.</li>
        <li>Read the warning, then choose “Create as a plugin”.</li>
        <li>Install it, log in here and choose Allow. In a new chat, type @ to pick it.</li>
      </Steps>
      <Steps title="Cursor" note="Use .cursor/mcp.json in a project to add it there only.">
        <li>Add the text below to the file ~/.cursor/mcp.json.</li>
        <li>Open Customize, then MCPs, and turn the server on.</li>
        <li>Follow the login it asks for, then choose Allow here.</li>
      </Steps>
      <Snippet
        title="For Cursor"
        text={JSON.stringify({ mcpServers: { twiggy: { url: mcpUrl } } }, null, 2)}
      />
    </section>
  );
}

export function ConnectedApps() {
  const [apps, setApps] = useState<ConnectedApp[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(
    () => call<ConnectedApp[]>("apps").then(setApps, (caught) => setError(errorOf(caught))),
    [],
  );
  useEffect(() => {
    void load();
    // The user comes back here after allowing an app in another tab.
    window.addEventListener("focus", load);
    return () => window.removeEventListener("focus", load);
  }, [load]);

  async function disconnect(id: string) {
    setBusy(true);
    setError(null);
    try {
      await call(`apps/${id}`, "DELETE");
      await load();
    } catch (caught) {
      setError(errorOf(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel grid grid-cols-[minmax(0,1fr)] gap-3 p-4 sm:p-6">
      <h2 className="text-2xl">Connected apps</h2>
      <Problem error={error} />
      <div role="status">
        {apps?.length === 0 && (
          <p className="text-soft">No app is connected yet. It appears here once you allow one.</p>
        )}
      </div>
      <ul className="grid gap-2 empty:hidden">
        {apps?.map(({ id, app, returns_to, connected_at }) => (
          <li
            key={id}
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line p-3"
          >
            <span className="min-w-0">
              <span className="block font-semibold wrap-anywhere">{app}</span>
              <span className="text-base wrap-anywhere text-soft">
                {returns_to}, connected {day(connected_at)}
              </span>
            </span>
            <button
              className="btn btn-alert"
              disabled={busy}
              aria-label={`Disconnect ${app}`}
              onClick={() => disconnect(id)}
            >
              Disconnect
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

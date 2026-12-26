"use client";

import { useCallback, useEffect, useState } from "react";
import { call, errorOf } from "@/lib/api";
import { day } from "@/lib/format";
import type { ApiError, TokenInfo } from "@/lib/types";
import { Problem } from "./bits";

export function Copy({ text, what }: { text: string; what: string }) {
  const [state, setState] = useState("Copy");
  return (
    <button
      type="button"
      className="btn btn-quiet"
      aria-label={state === "Copy" ? `Copy ${what}` : state}
      onClick={async () => {
        await navigator.clipboard.writeText(text).then(
          () => setState("Copied"),
          () => setState("Select and copy it"),
        );
        setTimeout(() => setState("Copy"), 2000);
      }}
    >
      {state}
    </button>
  );
}

export function Snippet({ title, note, text }: { title: string; note?: string; text: string }) {
  return (
    <div className="grid min-w-0 gap-2">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-lg">{title}</h3>
        <Copy text={text} what={title} />
      </div>
      {note && <p className="text-base text-soft">{note}</p>}
      <pre
        tabIndex={0}
        aria-label={title}
        className="overflow-x-auto rounded-xl border border-line bg-well p-3 font-mono text-sm"
      >
        {text}
      </pre>
    </div>
  );
}

export function TokenManager({ mcpUrl }: { mcpUrl: string }) {
  const [tokens, setTokens] = useState<TokenInfo[] | null>(null);
  const [fresh, setFresh] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  const load = useCallback(
    () =>
      call<TokenInfo[]>("tokens").then(
        (list) =>
          setTokens(list.filter((t) => !t.revoked_at && Date.parse(t.expires_at) > Date.now())),
        (caught) => setError(errorOf(caught)),
      ),
    [],
  );
  useEffect(() => void load(), [load]);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await load();
    } catch (caught) {
      setError(errorOf(caught));
    } finally {
      setBusy(false);
    }
  }
  function create(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    void run(async () => {
      const { token } = await call<{ token: string }>("tokens", "POST", {
        label: data.get("label"),
        expires_in_days: Number(data.get("days")),
      });
      setFresh(token);
      form.reset();
    });
  }

  const shown = fresh ?? "YOUR_TOKEN";
  const config = {
    mcpServers: { twiggy: { url: mcpUrl, headers: { Authorization: `Bearer ${shown}` } } },
  };
  return (
    <>
      <section className="panel grid grid-cols-[minmax(0,1fr)] gap-4 p-4 sm:p-6">
        <h2 className="text-2xl">1. Create a token</h2>
        <form onSubmit={create} className="flex flex-wrap items-end gap-3">
          <label className="grid grow gap-1">
            <span className="font-semibold">Name</span>
            <input
              className="field"
              name="label"
              required
              maxLength={100}
              placeholder="For example Cursor on my laptop"
            />
          </label>
          <label className="grid gap-1">
            <span className="font-semibold">Valid for</span>
            <select className="field" name="days" defaultValue="90">
              <option value="7">7 days</option>
              <option value="30">30 days</option>
              <option value="90">90 days</option>
              <option value="365">1 year</option>
            </select>
          </label>
          <button className="btn btn-main min-h-12" disabled={busy}>
            Create token
          </button>
        </form>
        <Problem error={error} />
        <div role="status">
          {fresh && (
            <div className="grid gap-3 rounded-2xl bg-saffron-soft p-4">
              <p>
                <strong>Copy this token now.</strong> It is shown only once. Anyone who has it can
                order with your account.
              </p>
              <div className="flex flex-wrap items-center gap-3">
                <code className="min-w-0 rounded-lg bg-card px-3 py-2 font-mono text-sm break-all">
                  {fresh}
                </code>
                <Copy text={fresh} what="token" />
              </div>
            </div>
          )}
        </div>
      </section>

      <section className="panel grid grid-cols-[minmax(0,1fr)] gap-5 p-4 sm:p-6">
        <h2 className="text-2xl">2. Connect your client</h2>
        <Snippet title="Server address" note="Transport: Streamable HTTP" text={mcpUrl} />
        <Snippet
          title="Cursor and similar apps"
          note="Add this to the app's MCP settings file, for Cursor .cursor/mcp.json."
          text={JSON.stringify(config, null, 2)}
        />
        <Snippet
          title="Claude Code"
          text={`claude mcp add --transport http twiggy ${mcpUrl} --header "Authorization: Bearer ${shown}"`}
        />
        <Snippet
          title="MCP Inspector"
          note="Choose Streamable HTTP, enter the server address, and add the header Authorization with the value Bearer and your token."
          text="npx @modelcontextprotocol/inspector"
        />
      </section>

      <section className="panel grid grid-cols-[minmax(0,1fr)] gap-3 p-4 sm:p-6">
        <h2 className="text-2xl">3. Try it</h2>
        <p>
          Ask your client to find a dish and put it in the cart. It must show you a preview and get
          your yes before it orders. Orders placed there appear under Orders here.
        </p>
      </section>

      <section className="panel grid grid-cols-[minmax(0,1fr)] gap-3 p-4 sm:p-6">
        <h2 className="text-2xl">Who can use your account</h2>
        <p className="text-soft">
          Your tokens and the browsers that are logged in, this one included.
        </p>
        <ul className="grid gap-2">
          {tokens?.map((token) => {
            const name = token.label === "session" ? "Logged-in browser" : token.label;
            return (
              <li
                key={token.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line p-3"
              >
                <span className="min-w-0">
                  <span className="block font-semibold wrap-anywhere">{name}</span>
                  <span className="text-base text-soft">Expires {day(token.expires_at)}</span>
                </span>
                <button
                  className="btn btn-alert"
                  disabled={busy}
                  aria-label={`Revoke ${name}`}
                  onClick={() => run(() => call(`tokens/${token.id}`, "DELETE"))}
                >
                  Revoke
                </button>
              </li>
            );
          })}
        </ul>
      </section>
    </>
  );
}

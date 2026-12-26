import { ConnectedApps, ConnectLink } from "./connect-link";
import { TokenManager } from "./token-manager";

/** Using Genie from another assistant. `link` is null while the backend has the sign-in off. */
export function ConnectedAppsSection({ link, mcpUrl }: { link: string | null; mcpUrl: string }) {
  return (
    <section
      id="connected-apps"
      aria-labelledby="connected-apps-title"
      className="grid grid-cols-[minmax(0,1fr)] content-start gap-6"
    >
      <div className="grid gap-1">
        <h2 id="connected-apps-title" className="heading">
          Connected apps
        </h2>
        <p className="text-soft">
          Any MCP client can search, fill your cart and order with your account. Your diet and
          allergy rules apply there too.
        </p>
      </div>
      {link ? (
        <>
          <ConnectedApps />
          <ConnectLink mcpUrl={link} />
          <details className="group/tokens grid gap-6">
            <summary className="card font-semibold">
              Or use a token
              <span className="block font-normal text-soft">
                For apps that cannot open a login page, and for scripts. You paste it yourself.
              </span>
            </summary>
            <div className="mt-6 grid grid-cols-[minmax(0,1fr)] gap-6">
              <TokenManager mcpUrl={link} />
            </div>
          </details>
        </>
      ) : (
        <TokenManager mcpUrl={mcpUrl} />
      )}
    </section>
  );
}

import { useQuery } from "@tanstack/react-query";

import {
  api,
  STORE_NAMES,
  useChange,
  type Store,
  type StoreAccount,
  type Stores as StoresInfo,
} from "./api";
import { Field, Form } from "./forms";
import { leaveTo } from "./leave";

const RESULTS: Record<string, string> = {
  connected: "Steam is connected.",
  cancelled: "Connecting Steam was cancelled.",
  expired: "That Steam sign-in is no longer valid. Connect Steam again.",
  "signed-out": "You were signed out in the meantime. Connect Steam again.",
  taken: "Another user here has already connected that Steam account.",
  failed: "Steam could not confirm the sign-in. Try again.",
};

function AccountRow({ account }: { account: StoreAccount }) {
  const path = `/stores/accounts/${account.id}`;
  const sync = useChange(() => api("POST", `${path}/sync`));
  const change = useChange((is_private: boolean) =>
    api("PATCH", path, { is_private }),
  );
  const disconnect = useChange(() => api("DELETE", path));
  const syncing = sync.isPending || account.is_syncing;
  const error = sync.error ?? change.error ?? disconnect.error;

  return (
    <li>
      <div className="row">
        <strong>
          {STORE_NAMES[account.store]}: {account.name}
        </strong>
        <span>{account.games} games</span>
        <small>
          {account.synced_at
            ? `Synced ${new Date(account.synced_at).toLocaleString()}`
            : "Not synced yet"}
        </small>
        <button disabled={syncing} onClick={() => sync.mutate(undefined)}>
          {syncing ? "Syncing..." : "Sync"}
        </button>
        <button
          disabled={disconnect.isPending}
          onClick={() => {
            if (
              window.confirm(
                `Disconnect ${account.name} and remove its games from the library?`,
              )
            )
              disconnect.mutate(undefined);
          }}
        >
          Disconnect
        </button>
      </div>
      <label>
        <input
          type="checkbox"
          checked={account.is_private}
          disabled={change.isPending}
          onChange={(event) => change.mutate(event.target.checked)}
        />
        Private: hide these games from everyone else
      </label>
      {account.sync_error && !syncing && (
        <p role="alert">The last sync failed. {account.sync_error}.</p>
      )}
      {error && <p role="alert">{error.message}</p>}
    </li>
  );
}

type PastedStore = Exclude<Store, "steam">;

const COPY_STEPS: Record<PastedStore, string> = {
  epic: "Epic then shows a short block of text. Copy all of it.",
  gog: "GOG then ends on an empty page. Copy its whole address from the address bar.",
};

function ConnectPasted({ store, url }: { store: PastedStore; url?: string }) {
  const name = STORE_NAMES[store];
  const connect = useChange((fields: Record<string, string>) =>
    api("POST", `/stores/${store}/connect`, fields),
  );

  return (
    <>
      <h3>{name}</h3>
      {!url && (
        <p>
          An admin has to set <code>BASTNEXUS_SECRET_KEY</code> on the server
          first.
        </p>
      )}
      {url && (
        <>
          <ol>
            <li>
              <a href={url} target="_blank" rel="noreferrer">
                Sign in at {name}
              </a>{" "}
              in a new tab. BastNexus never sees your password.
            </li>
            <li>
              {COPY_STEPS[store]} Don&apos;t share it with anyone: it gives
              access to your {name} account.
            </li>
            <li>Paste it here within a few minutes.</li>
          </ol>
          <Form
            submit={`Connect ${name}`}
            busy={connect.isPending}
            error={connect.error}
            onSubmit={connect.mutateAsync}
          >
            <Field
              label={`Copied from ${name}`}
              name="pasted"
              type="password"
              autoComplete="off"
              maxLength={5000}
            />
          </Form>
          {connect.isSuccess && <p role="status">{name} is connected.</p>}
        </>
      )}
    </>
  );
}

export function Stores({ steamResult }: { steamResult: string | null }) {
  const { data, error } = useQuery({
    queryKey: ["stores"],
    queryFn: () => api<StoresInfo>("GET", "/stores"),
    refetchInterval: (query) =>
      query.state.data?.accounts.some((account) => account.is_syncing)
        ? 1_000
        : false,
  });
  const connect = useChange(async () => {
    const { url } = await api<{ url: string }>("POST", "/stores/steam/sign-in");
    leaveTo(url);
  });

  return (
    <section>
      <h2>Stores</h2>
      {steamResult && <p role="status">{RESULTS[steamResult]}</p>}
      {error && <p role="alert">{error.message}</p>}
      <ul className="list">
        {data?.accounts.map((account) => (
          <AccountRow key={account.id} account={account} />
        ))}
      </ul>
      {data && <h3>Steam</h3>}
      {data?.steam_ready === false && (
        <p>An admin has to set up Steam on the Settings page first.</p>
      )}
      {data?.steam_ready && (
        <>
          <p>
            You sign in on Steam&apos;s own website. BastNexus never sees your
            password.
          </p>
          <button
            disabled={connect.isPending}
            onClick={() => connect.mutate(undefined)}
          >
            {data.accounts.some((account) => account.store === "steam")
              ? "Connect another Steam account"
              : "Connect Steam"}
          </button>
        </>
      )}
      {connect.error && <p role="alert">{connect.error.message}</p>}
      {data && (
        <>
          <ConnectPasted store="epic" url={data.sign_in_urls.epic} />
          <ConnectPasted store="gog" url={data.sign_in_urls.gog} />
        </>
      )}
    </section>
  );
}

import { useQuery } from "@tanstack/react-query";

import { api, useChange, type ServerSettings } from "./api";
import { Field, Form } from "./forms";

function SteamKey({ isSet }: { isSet: boolean }) {
  const save = useChange((fields: Record<string, string>) =>
    api("PUT", "/settings/steam-key", fields),
  );
  const remove = useChange(() => api("DELETE", "/settings/steam-key"));

  return (
    <>
      <h3>Steam</h3>
      <p>
        One Steam Web API key lets everyone here sync their games. Get a free
        one from{" "}
        <a
          href="https://steamcommunity.com/dev/apikey"
          target="_blank"
          rel="noreferrer"
        >
          Steam
        </a>
        . Any domain name works there.
      </p>
      <p role="status">{isSet ? "A key is set." : "No key is set."}</p>
      <Form
        submit="Save key"
        busy={save.isPending}
        error={save.error}
        onSubmit={save.mutateAsync}
      >
        <Field
          label="Steam Web API key"
          name="key"
          type="password"
          autoComplete="off"
          maxLength={100}
        />
      </Form>
      {isSet && (
        <button
          disabled={remove.isPending}
          onClick={() => {
            if (window.confirm("Remove the key? Syncing Steam will stop."))
              remove.mutate(undefined);
          }}
        >
          Remove key
        </button>
      )}
      {remove.error && <p role="alert">{remove.error.message}</p>}
    </>
  );
}

function Igdb({ settings }: { settings: ServerSettings }) {
  const save = useChange((fields: Record<string, string>) =>
    api("PUT", "/settings/igdb", fields),
  );
  const remove = useChange(() => api("DELETE", "/settings/igdb"));
  const { igdb_set, igdb_problem, igdb_found, igdb_total } = settings;

  return (
    <>
      <h3>IGDB</h3>
      <p>
        Optional. IGDB is an online game database that adds better covers,
        release years, genres and summaries, and helps to match games between
        stores. It gets the titles and store IDs of the games here, but not who
        owns them. Create a free app at{" "}
        <a
          href="https://dev.twitch.tv/console/apps"
          target="_blank"
          rel="noreferrer"
        >
          Twitch
        </a>
        , with client type &ldquo;Confidential&rdquo; and the redirect URL{" "}
        <code>https://localhost</code>.
      </p>
      <p role="status">
        {igdb_set
          ? `IGDB is set up. It knows ${igdb_found.toLocaleString()} of ${igdb_total.toLocaleString()} store entries.`
          : "IGDB is not set up."}
      </p>
      {igdb_set && igdb_problem && (
        <p role="alert">{igdb_problem}. BastNexus tries again by itself.</p>
      )}
      <Form
        submit="Save IGDB app"
        busy={save.isPending}
        error={save.error}
        onSubmit={save.mutateAsync}
      >
        <Field
          label="Client ID"
          name="client_id"
          autoComplete="off"
          spellCheck={false}
          maxLength={100}
        />
        <Field
          label="Client secret"
          name="client_secret"
          type="password"
          autoComplete="off"
          maxLength={100}
        />
      </Form>
      {igdb_set && (
        <button
          disabled={remove.isPending}
          onClick={() => {
            if (window.confirm("Remove the IGDB app? Found details stay."))
              remove.mutate(undefined);
          }}
        >
          Remove IGDB app
        </button>
      )}
      {remove.error && <p role="alert">{remove.error.message}</p>}
    </>
  );
}

export function Settings() {
  const { data, error } = useQuery({
    queryKey: ["settings"],
    queryFn: () => api<ServerSettings>("GET", "/settings"),
    // Shows how far looking up games is.
    refetchInterval: (query) => (query.state.data?.igdb_set ? 5000 : false),
  });

  return (
    <section>
      <h2>Settings</h2>
      {error && <p role="alert">{error.message}</p>}
      {data?.can_store_secrets === false && (
        <p>
          Set <code>BASTNEXUS_SECRET_KEY</code> on the server first. It encrypts
          the keys on this page. <code>bastnexus generate-key</code> makes one.
        </p>
      )}
      {data?.can_store_secrets && (
        <>
          <SteamKey isSet={data.steam_key_set} />
          <Igdb settings={data} />
        </>
      )}
    </section>
  );
}

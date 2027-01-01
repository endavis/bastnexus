import { useQuery } from "@tanstack/react-query";

import { api, useChange, type ServerSettings } from "./api";
import { Field, Form } from "./forms";

export function Settings() {
  const { data, error } = useQuery({
    queryKey: ["settings"],
    queryFn: () => api<ServerSettings>("GET", "/settings"),
  });
  const save = useChange((fields: Record<string, string>) =>
    api("PUT", "/settings/steam-key", fields),
  );
  const remove = useChange(() => api("DELETE", "/settings/steam-key"));

  return (
    <section>
      <h2>Settings</h2>
      <h3>Steam</h3>
      {error && <p role="alert">{error.message}</p>}
      {data?.can_store_secrets === false && (
        <p>
          Set <code>BASTNEXUS_SECRET_KEY</code> on the server first. It encrypts
          the Steam key. <code>bastnexus generate-key</code> makes one.
        </p>
      )}
      {data?.can_store_secrets && (
        <>
          <p>
            One Steam Web API key lets everyone here sync their games. Get a
            free one from{" "}
            <a
              href="https://steamcommunity.com/dev/apikey"
              target="_blank"
              rel="noreferrer"
            >
              Steam
            </a>
            . Any domain name works there.
          </p>
          <p role="status">
            {data.steam_key_set ? "A key is set." : "No key is set."}
          </p>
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
          {data.steam_key_set && (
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
      )}
    </section>
  );
}

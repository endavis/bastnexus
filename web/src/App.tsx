import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { Account } from "./Account";
import { api, useChange, type Session, type User } from "./api";
import { Library } from "./Library";
import { Settings } from "./Settings";
import { Setup, SignIn } from "./SignIn";
import { Stores } from "./Stores";
import { Users } from "./Users";

type Page = "library" | "stores" | "users" | "settings" | "account";

function SignedIn({ user }: { user: User }) {
  // Set when Steam's sign-in page sent the browser back here.
  const [steamResult] = useState(() =>
    new URLSearchParams(window.location.search).get("steam"),
  );
  const [page, setPage] = useState<Page>(steamResult ? "stores" : "library");
  useEffect(() => {
    // So that reloading the page doesn't show the result again.
    if (steamResult)
      window.history.replaceState(null, "", window.location.pathname);
  }, [steamResult]);
  const client = useQueryClient();
  const signOut = useChange(async () => {
    await api("POST", "/auth/logout");
    // The next person on this browser must not see what this one loaded.
    client.removeQueries({
      predicate: ({ queryKey }) => queryKey[0] !== "session",
    });
  });
  const pages: [Page, string][] = [
    ["library", "Library"],
    ["stores", "Stores"],
  ];
  if (user.role === "admin")
    pages.push(["users", "Users"], ["settings", "Settings"]);
  pages.push(["account", "Account"]);

  return (
    <>
      <nav>
        {pages.map(([name, title]) => (
          <button
            key={name}
            aria-current={page === name ? "page" : undefined}
            onClick={() => setPage(name)}
          >
            {title}
          </button>
        ))}
        <button
          disabled={signOut.isPending}
          onClick={() => signOut.mutate(undefined)}
        >
          Sign out
        </button>
      </nav>
      {signOut.error && <p role="alert">{signOut.error.message}</p>}
      {page === "library" && <Library isAdmin={user.role === "admin"} />}
      {page === "stores" && <Stores steamResult={steamResult} />}
      {page === "users" && user.role === "admin" && <Users me={user} />}
      {page === "settings" && user.role === "admin" && <Settings />}
      {page === "account" && <Account user={user} />}
    </>
  );
}

export function App() {
  const { data, error } = useQuery({
    queryKey: ["session"],
    queryFn: () => api<Session>("GET", "/auth/session"),
    // Keeps trying while the server or its database starts.
    refetchInterval: (query) => (query.state.error ? 5_000 : false),
  });

  return (
    <main>
      <h1>BastNexus</h1>
      {error ? (
        <p role="status">{error.message}. Trying again shortly.</p>
      ) : !data ? (
        <p role="status">Connecting to the server...</p>
      ) : data.user ? (
        <SignedIn key={data.user.id} user={data.user} />
      ) : data.setup_required ? (
        <Setup />
      ) : (
        <SignIn />
      )}
    </main>
  );
}

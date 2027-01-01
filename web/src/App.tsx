import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Account } from "./Account";
import { api, useChange, type Session, type User } from "./api";
import { Setup, SignIn } from "./SignIn";
import { Users } from "./Users";

type Page = "library" | "users" | "account";

function SignedIn({ user }: { user: User }) {
  const [page, setPage] = useState<Page>("library");
  const client = useQueryClient();
  const signOut = useChange(async () => {
    await api("POST", "/auth/logout");
    // The next person on this browser must not see what this one loaded.
    client.removeQueries({
      predicate: ({ queryKey }) => queryKey[0] !== "session",
    });
  });
  const pages: [Page, string][] = [["library", "Library"]];
  if (user.role === "admin") pages.push(["users", "Users"]);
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
      {page === "library" && (
        <section>
          <h2>Library</h2>
          <p>Connecting your game stores comes next.</p>
        </section>
      )}
      {page === "users" && user.role === "admin" && <Users me={user} />}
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

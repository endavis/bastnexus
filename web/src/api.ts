import { useMutation, useQueryClient } from "@tanstack/react-query";

export type Role = "admin" | "member";

export interface User {
  id: string;
  username: string;
  role: Role;
  created_at: string;
}

export interface Session {
  user: User | null;
  setup_required: boolean;
}

export type Store = "steam" | "epic" | "gog";

export const STORE_NAMES: Record<Store, string> = {
  steam: "Steam",
  epic: "Epic",
  gog: "GOG",
};

export interface StoreAccount {
  id: string;
  store: Store;
  name: string;
  is_private: boolean;
  synced_at: string | null;
  sync_error: string | null;
  is_syncing: boolean;
  games: number;
}

export interface Stores {
  steam_ready: boolean;
  /** For the stores where the user pastes something back. */
  sign_in_urls: Partial<Record<Store, string>>;
  accounts: StoreAccount[];
}

/** A game at one store. */
export interface Entry {
  id: string;
  store: Store;
  title: string;
  launch_url: string | null;
  copies: {
    owner: string;
    is_mine: boolean;
    removed: boolean;
    minutes_played: number | null;
    last_played_at: string | null;
  }[];
}

export interface Game {
  id: string;
  title: string;
  /** Like "2007-08-21". This and the next three are empty if IGDB isn't set up. */
  released: string | null;
  genres: string[];
  summary: string;
  cover: string | null;
  entries: Entry[];
}

export interface ServerSettings {
  can_store_secrets: boolean;
  steam_key_set: boolean;
  igdb_set: boolean;
  igdb_problem: string | null;
  igdb_found: number;
  igdb_total: number;
}

/** Calls the server. A failure becomes an Error whose message can be shown. */
export async function api<T = void>(
  method: string,
  path: string,
  body?: unknown,
): Promise<T> {
  // The server refuses changes without this header, which other websites can't send.
  const headers: Record<string, string> = { "X-BastNexus": "1" };
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("The server can't be reached");
  }
  if (response.ok) {
    return (response.status === 204 ? undefined : await response.json()) as T;
  }
  const answer = (await response.json().catch(() => null)) as {
    detail?: unknown;
  } | null;
  throw new Error(
    typeof answer?.detail === "string"
      ? answer.detail
      : response.status === 422
        ? "Check what you entered"
        : `The server answered with error ${response.status}`,
  );
}

/** A change on the server. Everything shown is loaded again afterwards, even if it failed. */
export function useChange<T>(change: (input: T) => Promise<unknown>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSettled: () => client.invalidateQueries(),
  });
}

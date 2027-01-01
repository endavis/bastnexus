import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { App } from "./App";
import type { Entry, Game, Session, StoreAccount, User } from "./api";
import { leaveTo } from "./leave";

vi.mock("./leave", () => ({ leaveTo: vi.fn() }));

const eric: User = {
  id: "1",
  username: "Eric",
  role: "admin",
  created_at: "2027-01-01T00:00:00Z",
};
const sam: User = { ...eric, id: "2", username: "sam", role: "member" };

/** A stand-in for the server. Tests change `session` and `answers`. */
let session: Session;
let answers: Record<string, () => Response>;
let calls: { request: string; body: unknown; headers: Headers }[];

// jsdom can't open dialogs.
HTMLDialogElement.prototype.showModal ??= function () {
  this.open = true;
};
HTMLDialogElement.prototype.close ??= function () {
  this.open = false;
  this.dispatchEvent(new Event("close"));
};

beforeEach(() => {
  session = { user: null, setup_required: false };
  answers = {
    "GET /auth/session": () => Response.json(session),
    "GET /users": () => Response.json([eric, sam]),
    "GET /library": () => Response.json([]),
  };
  calls = [];
  vi.stubGlobal("fetch", (url: string, init: RequestInit) => {
    const request = `${init.method} ${url.replace("/api/v1", "")}`;
    calls.push({
      request,
      body: init.body ? JSON.parse(init.body as string) : undefined,
      headers: new Headers(init.headers),
    });
    const answer = answers[request];
    if (!answer) throw new Error(`Unexpected request: ${request}`);
    return Promise.resolve(answer());
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function renderApp() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
}

async function fill(fields: Record<string, string>, submit: string) {
  for (const [label, value] of Object.entries(fields)) {
    fireEvent.change(await screen.findByLabelText(label, { exact: false }), {
      target: { value },
    });
  }
  fireEvent.click(screen.getByRole("button", { name: submit }));
}

/** Opens a game's details from the library. */
const choose = async (title: string) =>
  fireEvent.click(await screen.findByRole("button", { name: title }));

const call = (request: string) => calls.find((c) => c.request === request);

test("signs in, and out again", async () => {
  answers["POST /auth/login"] = () => {
    session = { ...session, user: sam };
    return Response.json(sam);
  };
  answers["POST /auth/logout"] = () => {
    session = { ...session, user: null };
    return new Response(null, { status: 204 });
  };
  renderApp();

  await fill({ Username: "sam", Password: "secret" }, "Sign in");

  await screen.findByRole("heading", { name: "Library" });
  expect(screen.queryByRole("button", { name: "Users" })).toBeNull();
  const login = call("POST /auth/login");
  expect(login?.body).toEqual({ username: "sam", password: "secret" });
  expect(login?.headers.has("X-BastNexus")).toBe(true);

  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  await screen.findByRole("heading", { name: "Sign in" });
});

test("shows why signing in failed, and keeps the form filled in", async () => {
  answers["POST /auth/login"] = () =>
    Response.json({ detail: "Wrong username or password" }, { status: 401 });
  renderApp();

  await fill({ Username: "sam", Password: "wrong" }, "Sign in");

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toBe("Wrong username or password");
  expect(screen.getByLabelText<HTMLInputElement>("Username").value).toBe("sam");
});

test("a new server asks for its first admin", async () => {
  session.setup_required = true;
  answers["POST /auth/setup"] = () => {
    session = { user: eric, setup_required: false };
    return Response.json(eric, { status: 201 });
  };
  renderApp();

  await fill(
    { "Setup code": "ab-cd", Username: "Eric", Password: "long enough" },
    "Create account",
  );

  await screen.findByRole("heading", { name: "Library" });
  expect(call("POST /auth/setup")?.body).toEqual({
    code: "ab-cd",
    username: "Eric",
    password: "long enough",
  });
});

test("says so when the database is not ready", async () => {
  answers["GET /auth/session"] = () =>
    Response.json({ detail: "The database is not ready" }, { status: 503 });
  renderApp();

  const status = await screen.findByText(/database is not ready/);
  expect(status.textContent).toContain("Trying again");
});

test("an admin adds, changes and deletes users", async () => {
  session.user = eric;
  const done = () => Response.json(sam);
  answers["POST /users"] = done;
  answers["PATCH /users/2"] = done;
  answers["DELETE /users/2"] = () => new Response(null, { status: 204 });
  const confirm = vi.fn().mockReturnValueOnce(false).mockReturnValue(true);
  vi.stubGlobal("confirm", confirm);
  renderApp();
  fireEvent.click(await screen.findByRole("button", { name: "Users" }));

  await screen.findByText("sam");
  expect(
    screen.getByLabelText<HTMLSelectElement>("Role of Eric").disabled,
  ).toBe(true);
  expect(screen.getAllByRole("button", { name: "Delete" })).toHaveLength(1);

  fireEvent.change(screen.getByLabelText("Role of sam"), {
    target: { value: "admin" },
  });
  await waitFor(() =>
    expect(call("PATCH /users/2")?.body).toEqual({ role: "admin" }),
  );

  fireEvent.change(screen.getByLabelText("New username"), {
    target: { value: "alex" },
  });
  fireEvent.change(screen.getByLabelText(/^Password/), {
    target: { value: "long enough" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Add user" }));
  await waitFor(() =>
    expect(call("POST /users")?.body).toEqual({
      username: "alex",
      password: "long enough",
      role: "member",
    }),
  );

  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  expect(call("DELETE /users/2")).toBeUndefined();
  fireEvent.click(screen.getByRole("button", { name: "Delete" }));
  await waitFor(() => expect(call("DELETE /users/2")).toBeTruthy());
});

test("changing your password sends both and empties the form", async () => {
  session.user = sam;
  answers["PUT /auth/password"] = () => new Response(null, { status: 204 });
  renderApp();
  fireEvent.click(await screen.findByRole("button", { name: "Account" }));

  await fill(
    { "Current password": "old one", "New password": "long enough" },
    "Change password",
  );

  await screen.findByText("Password changed");
  expect(call("PUT /auth/password")?.body).toEqual({
    current_password: "old one",
    new_password: "long enough",
  });
  expect(
    screen.getByLabelText<HTMLInputElement>("Current password").value,
  ).toBe("");
});

const portal: Game = {
  id: "g1",
  title: "Portal",
  released: null,
  genres: [],
  summary: "",
  cover: null,
  entries: [
    {
      id: "e1",
      store: "steam",
      title: "Portal",
      launch_url: "steam://rungameid/400",
      copies: [
        {
          owner: "sam",
          is_mine: true,
          removed: false,
          minutes_played: 90,
          last_played_at: null,
        },
      ],
    },
  ],
};

/** `game` with its entries changed. */
const withEntries = (game: Game, change: Partial<Entry>): Game => ({
  ...game,
  entries: game.entries.map((entry) => ({ ...entry, ...change })),
});
const steamAccount: StoreAccount = {
  id: "a1",
  store: "steam",
  name: "Sam on Steam",
  is_private: false,
  synced_at: "2027-01-01T00:00:00Z",
  sync_error: null,
  is_syncing: false,
  games: 1,
};

test("the library can be searched, and plays only your own games", async () => {
  session.user = sam;
  const erics: Game = {
    ...withEntries(portal, {
      id: "e2",
      title: "Hades",
      launch_url: null,
      copies: portal.entries.flatMap(({ copies }) =>
        copies.map((copy) => ({ ...copy, owner: "Eric", is_mine: false })),
      ),
    }),
    id: "g2",
    title: "Hades",
  };
  answers["GET /library"] = () => Response.json([erics, portal]);
  renderApp();

  await choose("Hades");
  expect(screen.getByText(/Eric, 2 h/)).toBeTruthy();
  expect(screen.queryByRole("link", { name: /Play Hades/ })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Close" }));
  expect(screen.queryByRole("dialog")).toBeNull();

  await choose("Portal");
  const play = screen.getByRole("link", { name: "Play Portal with Steam" });
  expect(play.getAttribute("href")).toBe("steam://rungameid/400");
  fireEvent.click(play);
  await screen.findByText(/Sent to Steam/);
  fireEvent.click(screen.getByRole("button", { name: "Close" }));

  fireEvent.click(screen.getByLabelText("Only my games"));
  expect(screen.queryByText("Hades")).toBeNull();
  fireEvent.click(screen.getByLabelText("Only my games"));

  fireEvent.change(screen.getByLabelText("Search games"), {
    target: { value: "hades" },
  });
  await waitFor(() => expect(screen.queryByText("Portal")).toBeNull());
  expect(screen.getByText("1 game")).toBeTruthy();
});

test("connects Steam, and manages the account", async () => {
  session.user = sam;
  const stores = {
    steam_ready: true,
    sign_in_urls: {},
    accounts: [] as StoreAccount[],
  };
  answers["GET /stores"] = () => Response.json(stores);
  answers["POST /stores/steam/sign-in"] = () =>
    Response.json({ url: "https://steamcommunity.com/openid/login?x" });
  renderApp();
  fireEvent.click(await screen.findByRole("button", { name: "Stores" }));
  expect(screen.queryByRole("button", { name: "Settings" })).toBeNull();

  fireEvent.click(await screen.findByRole("button", { name: "Connect Steam" }));
  await waitFor(() =>
    expect(leaveTo).toHaveBeenCalledWith(
      "https://steamcommunity.com/openid/login?x",
    ),
  );

  answers["POST /stores/accounts/a1/sync"] = () => {
    stores.accounts = [{ ...steamAccount, is_syncing: true }];
    return Response.json(stores.accounts[0], { status: 202 });
  };
  answers["PATCH /stores/accounts/a1"] = () => Response.json(steamAccount);
  answers["DELETE /stores/accounts/a1"] = () =>
    new Response(null, { status: 204 });
  vi.stubGlobal("confirm", vi.fn().mockReturnValue(true));
  stores.accounts = [steamAccount];
  cleanup();
  renderApp();
  fireEvent.click(await screen.findByRole("button", { name: "Stores" }));

  fireEvent.click(await screen.findByRole("button", { name: "Sync" }));
  await screen.findByRole("button", { name: "Syncing..." });
  // The page asks again by itself until the sync has ended.
  stores.accounts = [{ ...steamAccount, sync_error: "Steam is down" }];
  const alert = await screen.findByText(/Steam is down/, {}, { timeout: 3000 });
  expect(alert.getAttribute("role")).toBe("alert");
  fireEvent.click(screen.getByLabelText(/^Private/));
  await waitFor(() =>
    expect(call("PATCH /stores/accounts/a1")?.body).toEqual({
      is_private: true,
    }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Disconnect" }));
  await waitFor(() => expect(call("DELETE /stores/accounts/a1")).toBeTruthy());
});

test("shows how connecting Steam went, once", async () => {
  session.user = sam;
  answers["GET /stores"] = () =>
    Response.json({
      steam_ready: false,
      sign_in_urls: {},
      accounts: [],
    });
  window.history.pushState(null, "", "/?steam=taken");
  renderApp();

  await screen.findByText(/already connected that Steam account/);
  await screen.findByText(/An admin has to set up Steam/);
  expect(window.location.search).toBe("");
});

test("an admin saves and removes the Steam key", async () => {
  session.user = eric;
  const settings = {
    can_store_secrets: false,
    steam_key_set: false,
    igdb_set: false,
    igdb_problem: null as string | null,
    igdb_found: 0,
    igdb_total: 0,
  };
  answers["GET /settings"] = () => Response.json(settings);
  answers["PUT /settings/steam-key"] = () => {
    settings.steam_key_set = true;
    return new Response(null, { status: 204 });
  };
  answers["DELETE /settings/steam-key"] = () => {
    settings.steam_key_set = false;
    return new Response(null, { status: 204 });
  };
  vi.stubGlobal("confirm", vi.fn().mockReturnValue(true));
  renderApp();
  fireEvent.click(await screen.findByRole("button", { name: "Settings" }));
  await screen.findByText("BASTNEXUS_SECRET_KEY");

  settings.can_store_secrets = true;
  cleanup();
  renderApp();
  fireEvent.click(await screen.findByRole("button", { name: "Settings" }));
  await fill({ "Steam Web API key": "abc" }, "Save key");
  await screen.findByText("A key is set.");
  expect(call("PUT /settings/steam-key")?.body).toEqual({ key: "abc" });

  fireEvent.click(screen.getByRole("button", { name: "Remove key" }));
  await screen.findByText("No key is set.");
});

test("connects Epic with what the user copied", async () => {
  session.user = sam;
  const stores = {
    steam_ready: false,
    sign_in_urls: { epic: "https://www.epicgames.com/id/login?x" },
    accounts: [] as StoreAccount[],
  };
  answers["GET /stores"] = () => Response.json(stores);
  answers["POST /stores/epic/connect"] = () => {
    stores.accounts = [{ ...steamAccount, store: "epic", name: "Sam" }];
    return Response.json(stores.accounts[0], { status: 202 });
  };
  renderApp();
  fireEvent.click(await screen.findByRole("button", { name: "Stores" }));

  const link = await screen.findByRole("link", { name: "Sign in at Epic" });
  expect(link.getAttribute("href")).toBe(stores.sign_in_urls.epic);
  await fill(
    { "Copied from Epic": '{"authorizationCode":"x"}' },
    "Connect Epic",
  );

  await screen.findByText("Epic: Sam");
  await screen.findByText("Epic is connected.");
  expect(call("POST /stores/epic/connect")?.body).toEqual({
    pasted: '{"authorizationCode":"x"}',
  });
});

test("says that GOG games need one more click", async () => {
  session.user = sam;
  const url = "goggalaxy://openGameView/1207658787";
  answers["GET /library"] = () =>
    Response.json([withEntries(portal, { store: "gog", launch_url: url })]);
  renderApp();

  await choose("Portal");
  const open = screen.getByRole("link", { name: "Open Portal with GOG" });
  expect(open.getAttribute("href")).toBe(url);
  fireEvent.click(open);

  await screen.findByText(/Press Play there/);
});

test("an admin joins and separates games", async () => {
  session.user = eric;
  const hades: Game = {
    ...withEntries(portal, { id: "e2", title: "Hades" }),
    id: "g2",
    title: "Hades",
  };
  const done = () => new Response(null, { status: 204 });
  answers["GET /library"] = () => Response.json([hades, portal]);
  answers["POST /library/entries/e9/separate"] = done;
  answers["POST /library/games/g2/join"] = () => {
    const entry = { ...portal.entries[0], id: "e9", store: "epic" };
    answers["GET /library"] = () =>
      Response.json([{ ...hades, entries: [...hades.entries, entry] }]);
    return done();
  };
  renderApp();

  await choose("Hades");
  fireEvent.click(screen.getByText("Join with another game"));
  await screen.findByText(/same as Hades/);
  const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false);
  await choose("Portal");
  expect(call("POST /library/games/g2/join")).toBeUndefined();
  confirm.mockReturnValue(true);
  await choose("Portal");

  await screen.findByText("1 game");
  await choose("Hades");
  const separate = screen.getByText("Separate Epic (Portal)");
  expect(call("POST /library/games/g2/join")?.body).toEqual({ other_id: "g1" });
  expect(screen.queryByText(/same as Hades/)).toBeNull();
  fireEvent.click(separate);
  await waitFor(() =>
    expect(call("POST /library/entries/e9/separate")).toBeTruthy(),
  );
});

test("members can't change matches", async () => {
  session.user = sam;
  answers["GET /library"] = () => Response.json([portal]);
  renderApp();

  await choose("Portal");
  expect(screen.getByRole("dialog")).toBeTruthy();
  expect(screen.queryByText("Fix match")).toBeNull();
});

test("an admin sets up IGDB and sees what goes wrong", async () => {
  session.user = eric;
  const settings = {
    can_store_secrets: true,
    steam_key_set: true,
    igdb_set: false,
    igdb_problem: null as string | null,
    igdb_found: 0,
    igdb_total: 1512,
  };
  answers["GET /settings"] = () => Response.json(settings);
  answers["PUT /settings/igdb"] = () => {
    settings.igdb_set = true;
    settings.igdb_found = 1400;
    settings.igdb_problem = "IGDB can't be reached";
    return new Response(null, { status: 204 });
  };
  renderApp();

  fireEvent.click(await screen.findByRole("button", { name: "Settings" }));
  await screen.findByText("IGDB is not set up.");
  fireEvent.change(screen.getByLabelText("Client ID"), {
    target: { value: "app" },
  });
  fireEvent.change(screen.getByLabelText("Client secret"), {
    target: { value: "hush" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save IGDB app" }));

  await screen.findByText(/It knows 1,400 of 1,512 store entries/);
  await screen.findByText(/IGDB can't be reached/);
  expect(call("PUT /settings/igdb")?.body).toEqual({
    client_id: "app",
    client_secret: "hush",
  });
});

test("the library shows what IGDB knows", async () => {
  session.user = sam;
  const known = {
    ...portal,
    released: "2007-10-10",
    genres: ["Puzzle", "Shooter"],
    summary: "Think with portals.",
    cover: "c1",
  };
  answers["GET /library"] = () => Response.json([known]);
  renderApp();

  await choose("Portal");
  expect(document.querySelector("img")?.getAttribute("src")).toBe(
    "/api/v1/library/covers/c1",
  );
  expect(screen.getByText("2007, Puzzle, Shooter")).toBeTruthy();
  expect(screen.getByText("Think with portals.")).toBeTruthy();
  expect(screen.getByText("IGDB.com")).toBeTruthy();
});

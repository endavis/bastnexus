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
import type { Session, User } from "./api";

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

beforeEach(() => {
  session = { user: null, setup_required: false };
  answers = {
    "GET /auth/session": () => Response.json(session),
    "GET /users": () => Response.json([eric, sam]),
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

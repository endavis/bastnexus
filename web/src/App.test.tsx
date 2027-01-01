import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "./App";

function renderApp(response: Response) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows the server version when it is ready", async () => {
  renderApp(Response.json({ status: "ok", version: "1.2.3" }));

  expect(await screen.findByText("Server ready, version 1.2.3")).toBeTruthy();
});

test("says so when the database is down", async () => {
  renderApp(Response.json({ detail: "down" }, { status: 503 }));

  expect(await screen.findByText(/can't be reached/)).toBeTruthy();
});

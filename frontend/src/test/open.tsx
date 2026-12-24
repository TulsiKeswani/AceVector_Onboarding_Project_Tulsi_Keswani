import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";

import { App } from "../App";
import { createQueryClient } from "../api/queryClient";
import { ToastProvider } from "../components/Toast";

export type Reply = unknown | (() => Response | Promise<Response>);

export const reply = (data: unknown, status = 200) =>
  new Response(JSON.stringify(status < 400 ? { data } : { error: { message: data } }), { status });

/** Opens the app at a path, with stand-in replies from the API. */
export function open(path: string, routes: Record<string, Reply>) {
  const fetchMock = vi.fn(async (url: string, options: RequestInit) => {
    const found = routes[`${options.method} ${url.replace("/api", "")}`];
    if (found === undefined) return reply("Not found", 404);
    return typeof found === "function" ? found() : reply(found);
  });
  vi.stubGlobal("fetch", fetchMock);
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <ToastProvider>
          <App />
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const calls = (method: string) => fetchMock.mock.calls.filter(([, o]) => o.method === method);
  return { user: userEvent.setup(), calls };
}

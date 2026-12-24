import "@fontsource-variable/figtree";
import "./index.css";

import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { App } from "./App";
import { ApiError, NetworkError } from "./api/client";
import { ToastProvider } from "./components/Toast";

const queries: QueryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: (error) => {
      // The session ended, so go back to sign-in.
      if (error instanceof ApiError && error.status === 401) queries.setQueryData(["me"], null);
    },
  }),
  defaultOptions: {
    queries: {
      retry: (count, error) => error instanceof NetworkError && count < 2,
      // Picks up changes made by managers, buddies and HR.
      refetchInterval: 60_000,
    },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      <BrowserRouter>
        <ToastProvider>
          <App />
        </ToastProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);

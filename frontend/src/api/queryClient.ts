import { QueryCache, QueryClient } from "@tanstack/react-query";

import { ApiError, NetworkError } from "./client";
import { endSession } from "./session";

export function createQueryClient(): QueryClient {
  const queries: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error) => {
        if (error instanceof ApiError && error.status === 401) endSession(queries);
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
  return queries;
}

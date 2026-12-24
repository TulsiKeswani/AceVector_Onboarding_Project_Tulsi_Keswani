import type { QueryClient } from "@tanstack/react-query";

/** Shows sign-in and forgets everything loaded for the previous person. */
export function endSession(queries: QueryClient) {
  // Update "me" in place: removing it would leave the old screen showing.
  queries.setQueryData(["me"], null);
  queries.removeQueries({ predicate: (query) => query.queryKey[0] !== "me" });
}

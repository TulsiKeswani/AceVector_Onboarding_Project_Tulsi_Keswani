import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import { endSession } from "../api/session";
import type { Me } from "../api/types";
import { Button, Field, inputStyle } from "../components/ui";

const MIN_LENGTH = 12;

/** Opened from a sign-up link. The new joiner sets a password and lands on their plan. */
export function WelcomePage() {
  const queries = useQueryClient();
  const navigate = useNavigate();
  const token = useLocation().hash.slice(1);
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const accept = useMutation({
    mutationFn: () => api.post<Me>("/auth/accept-invite", { token, password }),
    onSuccess: (me) => {
      endSession(queries); // Someone else may have been signed in on this computer.
      queries.setQueryData(["me"], me);
      navigate("/", { replace: true });
    },
  });
  const differs = again.length > 0 && again !== password;

  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <div className="w-full max-w-sm">
        <p className="mb-6 text-center text-xl font-bold">
          AceVector <span className="text-brand">Onboarding</span>
        </p>
        {token ? (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (password === again) accept.mutate();
            }}
            className="space-y-4 rounded-xl border border-line bg-white p-6"
          >
            <h1 className="text-2xl font-semibold">Welcome to AceVector</h1>
            <p className="text-muted">Choose a password to open your 90-day plan.</p>
            <Field label="New password" hint={`At least ${MIN_LENGTH} characters.`}>
              <input
                type="password"
                required
                minLength={MIN_LENGTH}
                maxLength={128}
                autoComplete="new-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className={inputStyle}
              />
            </Field>
            <Field label="Type it again">
              <input
                type="password"
                required
                autoComplete="new-password"
                value={again}
                onChange={(event) => setAgain(event.target.value)}
                className={inputStyle}
              />
            </Field>
            {(differs || accept.isError) && (
              <p role="alert" className="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">
                {differs ? "The two passwords do not match yet." : accept.error?.message}
              </p>
            )}
            <Button type="submit" busy={accept.isPending} disabled={differs} className="w-full">
              Open my plan
            </Button>
          </form>
        ) : (
          <div className="rounded-xl border border-line bg-white p-6">
            <h1 className="text-2xl font-semibold">This link is not complete</h1>
            <p className="mt-2 text-muted">Open the full link from HR, or ask them for a new one.</p>
            <Link to="/sign-in" className="mt-3 inline-block font-medium text-brand underline">
              Go to sign in
            </Link>
          </div>
        )}
      </div>
    </main>
  );
}

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import { endSession } from "../api/session";
import type { Me } from "../api/types";
import { Button, Field, inputStyle } from "../components/ui";
import { Brand } from "../features/landing/parts";

const MIN_LENGTH = 12;

/** Opened from a sign-up link. The new joiner sets a password and lands on their plan. */
export function WelcomePage() {
  const queries = useQueryClient();
  const navigate = useNavigate();
  const { hash, search } = useLocation();
  const token = hash.slice(1);
  const reset = search === "?reset";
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
    <div className="ace-look min-h-dvh bg-canvas">
      <header className="bg-ace-petrol px-5 py-4">
        <Brand />
      </header>
      <main className="mx-auto w-full max-w-md px-4 py-10">
        {token ? (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (password === again) accept.mutate();
            }}
            className="space-y-4 rounded-xl border border-line bg-white p-6"
          >
            <h1 className="text-2xl font-bold">{reset ? "Choose a new password" : "Welcome to AceVector"}</h1>
            <p className="text-muted">
              {reset
                ? "Your old password stops working, and you are signed out everywhere else."
                : "Choose a password. You will use it with your work email each time you sign in."}
            </p>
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
            <h1 className="text-2xl font-bold">This link is not complete</h1>
            <p className="mt-2 text-muted">Open the full link from HR, or ask them for a new one.</p>
            <Link to="/sign-in" className="mt-3 inline-block font-medium text-brand underline">
              Go to sign in
            </Link>
          </div>
        )}
      </main>
    </div>
  );
}

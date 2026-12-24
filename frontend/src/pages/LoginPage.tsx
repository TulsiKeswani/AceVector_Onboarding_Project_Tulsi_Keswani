import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { useEffect, useState } from "react";

import { api } from "../api/client";
import { useSampleAccounts } from "../api/hooks";
import type { Me, SampleAccount } from "../api/types";
import { Button, inputStyle } from "../components/ui";

function Problem({ message }: { message: string }) {
  return (
    <p role="alert" className="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">
      {message}
    </p>
  );
}

/** Lets a first-time visitor see each role with data already in it. */
function SampleAccounts({ accounts }: { accounts: SampleAccount[] }) {
  const queries = useQueryClient();
  const open = useMutation({
    mutationFn: (key: string) => api.post<Me>("/auth/sample", { key }),
    onSuccess: (me) => queries.setQueryData(["me"], me),
  });
  return (
    <section className="rounded-xl border border-line bg-white p-6">
      <h1 className="text-2xl font-semibold">New here? Try it with sample data</h1>
      <p className="mt-1 mb-4 text-muted">
        Choose who you want to be. No password is needed, and you can sign out to try another role.
      </p>
      {open.isError && <Problem message={open.error.message} />}
      <ul className="grid gap-3 sm:grid-cols-2">
        {accounts.map((account) => (
          <li key={account.key}>
            <button
              type="button"
              disabled={open.isPending}
              onClick={() => open.mutate(account.key)}
              className="flex h-full w-full flex-col rounded-lg border border-line p-4 text-left hover:border-brand hover:bg-brand-soft disabled:opacity-60"
            >
              <span className="flex items-center justify-between gap-2 text-lg font-semibold">
                {account.title}
                <ArrowRight size={18} aria-hidden className="shrink-0 text-brand" />
              </span>
              <span className="text-sm text-muted">as {account.full_name}</span>
              <span className="mt-2 text-sm">{account.about}</span>
            </button>
          </li>
        ))}
      </ul>
      <p aria-live="polite" className="mt-3 text-sm text-muted">
        {open.isPending
          ? "Opening the dashboard…"
          : "Everyone who tries this shares the same sample data, so please do not enter real details."}
      </p>
    </section>
  );
}

function SignIn({ first }: { first: boolean }) {
  const queries = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({
    mutationFn: () => api.post<Me>("/auth/login", { email, password }),
    onSuccess: (me) => queries.setQueryData(["me"], me),
  });
  const Heading = first ? "h1" : "h2";
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        login.mutate();
      }}
      className="mx-auto w-full max-w-sm space-y-4 rounded-xl border border-line bg-white p-6"
    >
      <Heading className="text-2xl font-semibold">
        {first ? "Sign in" : "Sign in with your account"}
      </Heading>
      <label className="block">
        <span className="mb-1 block text-sm font-medium">Work email</span>
        <input
          type="email"
          required
          autoComplete="username"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          className={inputStyle}
        />
      </label>
      <label className="block">
        <span className="mb-1 block text-sm font-medium">Password</span>
        <input
          type="password"
          required
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          className={inputStyle}
        />
      </label>
      {login.isError && <Problem message={login.error.message} />}
      <Button type="submit" busy={login.isPending} className="w-full">
        Sign in
      </Button>
    </form>
  );
}

export function LoginPage() {
  // If this fails, the normal sign-in still works, so no error is shown.
  const accounts = useSampleAccounts().data ?? [];
  useEffect(() => {
    document.title = "Sign in | AceVector Onboarding";
  }, []);
  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <div className="w-full max-w-2xl space-y-6">
        <p className="text-center text-xl font-bold">
          AceVector <span className="text-brand">Onboarding</span>
        </p>
        {accounts.length > 0 && <SampleAccounts accounts={accounts} />}
        <SignIn first={accounts.length === 0} />
      </div>
    </main>
  );
}

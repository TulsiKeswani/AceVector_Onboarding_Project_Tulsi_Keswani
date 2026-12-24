import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api/client";
import type { Me } from "../api/types";
import { Button, inputStyle } from "../components/ui";

export function LoginPage() {
  const queries = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({
    mutationFn: () => api.post<Me>("/auth/login", { email, password }),
    onSuccess: (me) => queries.setQueryData(["me"], me),
  });

  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <div className="w-full max-w-sm">
        <p className="mb-6 text-center text-xl font-bold">
          AceVector <span className="text-brand">Onboarding</span>
        </p>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            login.mutate();
          }}
          className="space-y-4 rounded-xl border border-line bg-white p-6"
        >
          <h1 className="text-2xl font-semibold">Sign in</h1>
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
          {login.isError && (
            <p role="alert" className="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">
              {login.error.message}
            </p>
          )}
          <Button type="submit" busy={login.isPending} className="w-full">
            Sign in
          </Button>
        </form>
      </div>
    </main>
  );
}

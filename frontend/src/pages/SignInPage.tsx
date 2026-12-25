import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowLeft, ArrowRight, LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";

import { api } from "../api/client";
import { useSampleAccounts } from "../api/hooks";
import type { Me } from "../api/types";
import { Button, inputStyle } from "../components/ui";
import { HrGuide } from "../features/landing/HrGuide";
import { Brand, PrototypeNote, redButton } from "../features/landing/parts";
import { type RoleKey, roleKeys, roles, signInPath } from "../features/landing/roles";

function Problem({ message }: { message: string }) {
  return (
    <p role="alert" className="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">
      {message}
    </p>
  );
}

/** Lets a first-time visitor open a dashboard with data already in it. */
function SampleAccounts({ role }: { role?: RoleKey }) {
  const queries = useQueryClient();
  const samples = useSampleAccounts();
  const open = useMutation({
    mutationFn: (key: string) => api.post<Me>("/auth/sample", { key }),
    onSuccess: (me) => queries.setQueryData(["me"], me),
  });
  const accounts = samples.data?.filter((a) => !role || roles[role].samples.includes(a.key));
  if (accounts?.length === 0) return null;

  return (
    <section className="rounded-2xl border border-ace-line bg-white p-6">
      <h2 className="text-xl font-bold">First time here? Use a sample account</h2>
      <p className="mt-1 mb-4 text-ace-text">No password needed. The dashboard opens with sample data.</p>
      {open.isError && <Problem message={open.error.message} />}
      {samples.isPending && (
        <p role="status" className="flex items-center gap-3 rounded-xl bg-ace-soft px-4 py-4">
          <LoaderCircle size={20} aria-hidden className="shrink-0 animate-spin" />
          Getting the sample accounts. The first visit can take up to a minute.
        </p>
      )}
      {samples.isError && (
        <div className="space-y-3">
          <Problem message="We could not load the sample accounts." />
          <Button look="secondary" busy={samples.isFetching} onClick={() => samples.refetch()}>
            Try again
          </Button>
        </div>
      )}
      {accounts && (
        <>
          <ul className="space-y-3">
            {accounts.map((account) => (
              <li key={account.key}>
                <button
                  type="button"
                  disabled={open.isPending}
                  onClick={() => open.mutate(account.key)}
                  className="group flex w-full items-center gap-4 rounded-xl border border-ace-line p-4 text-left transition-colors duration-200 hover:border-ace-red hover:bg-ace-soft disabled:opacity-60"
                >
                  <span className="flex-1">
                    <span className="block text-lg font-bold">Continue as {account.full_name}</span>
                    <span className="block font-semibold text-ace-petrol">{account.title}</span>
                    <span className="block text-sm text-ace-text">{account.about}</span>
                  </span>
                  <ArrowRight size={20} aria-hidden className="shrink-0 text-ace-red-dark" />
                </button>
              </li>
            ))}
          </ul>
          <p aria-live="polite" className="mt-3 text-sm text-ace-text">
            {open.isPending
              ? "Opening the dashboard…"
              : "Everyone who tries this shares the same sample data, so please do not enter real details."}
          </p>
        </>
      )}
    </section>
  );
}

function SignIn() {
  const queries = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({
    mutationFn: () => api.post<Me>("/auth/login", { email, password }),
    onSuccess: (me) => queries.setQueryData(["me"], me),
  });
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        login.mutate();
      }}
      className="space-y-4 rounded-2xl border border-ace-line bg-white p-6"
    >
      <h2 className="text-xl font-bold">Sign in with your account</h2>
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
      <button type="submit" disabled={login.isPending} className={`${redButton} w-full disabled:opacity-60`}>
        {login.isPending ? "Signing in…" : "Sign in"}
      </button>
      <p className="text-sm text-ace-text">
        We open the dashboard that belongs to your account. New joiner without a password? Use the
        private link from HR.
      </p>
    </form>
  );
}

/** Sign-in for one dashboard, such as /sign-in/hr, or for all of them. */
export function SignInPage() {
  const { pathname } = useLocation();
  const role = roleKeys.find((key) => pathname === signInPath(key));
  const title = role ? `${roles[role].name} Dashboard` : "Choose your dashboard";
  useEffect(() => {
    document.title = "Sign in | AceVector Onboarding";
    document.documentElement.scrollTop = 0;
  }, []);
  return (
    <div className="landing flex min-h-dvh flex-col bg-ace-grey font-ace text-ace-navy">
      <header className="bg-ace-petrol text-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <Brand />
          <Link to="/" className="flex items-center gap-2 py-2 font-medium underline-offset-4 hover:underline">
            <ArrowLeft size={18} aria-hidden />
            <span>
              Back<span className="hidden sm:inline"> to home</span>
            </span>
          </Link>
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-5">
          <div>
            <h1 className="font-display text-3xl font-semibold sm:text-4xl">{title}</h1>
            <span aria-hidden className="mt-3 block h-0.5 w-24 bg-ace-red" />
          </div>
          <nav aria-label="Dashboards" className="grid w-full grid-cols-3 gap-1 rounded-full border border-ace-line bg-white p-1 sm:w-auto">
            {roleKeys.map((key) => (
              <NavLink
                key={key}
                to={signInPath(key)}
                className={({ isActive }) =>
                  `grid min-h-11 place-items-center rounded-full px-2 text-center text-sm font-semibold transition-colors duration-200 sm:px-7 sm:text-base ${isActive ? "bg-ace-petrol text-white" : "hover:bg-ace-soft"}`
                }
              >
                {roles[key].name}
              </NavLink>
            ))}
          </nav>
        </div>
        <p className="mt-4 mb-6 text-lg text-ace-text">
          {role ? roles[role].about : "Open a sample account below, or sign in with your own."}
        </p>
        {role === "hr" && (
          <a
            href="#guide"
            className="mb-6 flex w-fit items-center gap-2 font-semibold lg:hidden text-ace-petrol underline underline-offset-4"
          >
            New to this dashboard? See how it works in 8 steps <ArrowDown size={18} aria-hidden />
          </a>
        )}
        {role === "hr" ? (
          // Sign-in comes first on phones, and sits on the right on wide screens.
          <div className="grid items-start gap-10 lg:grid-cols-[1.1fr_1fr]">
            <div className="space-y-6 lg:col-start-2 lg:row-start-1">
              <SignIn />
              <SampleAccounts role={role} />
            </div>
            <div className="lg:col-start-1 lg:row-start-1">
              <HrGuide />
            </div>
          </div>
        ) : (
          <div className="grid items-start gap-6 md:grid-cols-[repeat(auto-fit,minmax(20rem,1fr))]">
            <SampleAccounts role={role} />
            <SignIn />
          </div>
        )}
      </main>
      <PrototypeNote className="mx-auto max-w-5xl px-4 py-6 text-center text-ace-text sm:px-6" />
    </div>
  );
}

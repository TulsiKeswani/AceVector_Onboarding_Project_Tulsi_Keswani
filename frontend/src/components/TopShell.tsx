import { LogOut, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";

import type { Me } from "../api/types";
import { Brand } from "../features/landing/parts";
import { type Tab, dashboardName, useSignOut } from "./Shell";

const small =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-full px-4 text-sm font-semibold whitespace-nowrap transition-colors focus-visible:outline-white";

/** The new joiner's look: one bar at the top, with every page in a capsule at its centre. */
export function TopShell({ me, tabs, onAsk, children }: {
  me: Me;
  tabs: Tab[];
  /** Left out for people without a plan to ask about. */
  onAsk?: () => void;
  children: ReactNode;
}) {
  const signOut = useSignOut(me);
  return (
    <div className="ace-look min-h-dvh bg-canvas">
      <header className="sticky top-0 z-10 bg-ace-petrol text-white">
        <div className="mx-auto grid max-w-7xl grid-cols-[1fr_auto] items-center gap-x-4 gap-y-3 px-4 py-3 xl:grid-cols-[1fr_auto_1fr]">
          <div>
            <Brand logoOnly />
            <p className="mt-1 text-xs font-semibold text-white/80">{dashboardName(me)}</p>
          </div>
          <div className="flex items-center justify-end gap-2 xl:order-last">
            <span className="mr-1 text-sm font-semibold whitespace-nowrap max-md:hidden xl:max-2xl:hidden">{me.full_name}</span>
            {onAsk && (
              <button
                type="button"
                data-tour="ask"
                onClick={onAsk}
                className={`${small} bg-white text-ace-petrol hover:bg-ace-soft`}
              >
                <Sparkles size={16} aria-hidden />
                <span>
                  Ask <span className="max-sm:hidden xl:max-2xl:hidden">a question</span>
                </span>
              </button>
            )}
            <button
              type="button"
              onClick={signOut}
              aria-label="Sign out"
              title="Sign out"
              className={`${small} border border-white/35 px-3 hover:bg-white/10`}
            >
              <LogOut size={16} aria-hidden />
            </button>
          </div>
          {tabs.length > 0 && (
            <nav
              aria-label="Main"
              className="col-span-2 grid w-full auto-cols-auto grid-flow-col justify-self-center rounded-2xl bg-white/12 p-1 sm:w-auto sm:rounded-full xl:col-span-1"
            >
              {tabs.map(({ to, label, icon: Icon, count, end }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  data-tour={`tab:${to}`}
                  className={({ isActive }) =>
                    `relative flex flex-col items-center justify-center gap-0.5 rounded-xl px-0.5 py-1.5 text-xs min-[360px]:px-1 font-semibold whitespace-nowrap transition-colors focus-visible:outline-white sm:min-h-10 sm:flex-row sm:gap-2 sm:rounded-full sm:px-4 sm:text-sm ${isActive ? "bg-white text-ace-petrol" : "text-white/90 hover:bg-white/12"}`
                  }
                >
                  <Icon size={17} aria-hidden />
                  {label}{" "}
                  {!!count && (
                    <span className="grid h-5 min-w-5 place-items-center rounded-full bg-ace-red-dark px-1 text-xs text-white max-sm:absolute max-sm:top-0 max-sm:right-1">
                      {count}
                      <span className="sr-only"> new</span>
                    </span>
                  )}
                </NavLink>
              ))}
            </nav>
          )}
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl px-4 py-6">{children}</main>
    </div>
  );
}

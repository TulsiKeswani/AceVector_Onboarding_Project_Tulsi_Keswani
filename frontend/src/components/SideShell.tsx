import { LogOut, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";

import type { Me } from "../api/types";
import { Brand } from "../features/landing/parts";
import { type Tab, dashboardName, useSignOut } from "./Shell";

const small =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-full px-4 text-sm font-semibold transition-colors";

/** AceVector's look with a side menu. On a phone the menu becomes a bar that scrolls sideways. */
export function SideShell({ me, tabs, onAsk, children }: {
  me: Me;
  tabs: Tab[];
  /** Left out for people without a plan or team to ask about. */
  onAsk?: () => void;
  children: ReactNode;
}) {
  const signOut = useSignOut(me);
  return (
    <div className="ace-look min-h-dvh bg-canvas lg:grid lg:grid-cols-[15rem_minmax(0,1fr)]">
      <header className="flex flex-wrap items-center justify-between gap-x-3 bg-ace-petrol text-white lg:sticky lg:top-0 lg:h-dvh lg:flex-col lg:flex-nowrap lg:items-stretch lg:overflow-x-hidden lg:overflow-y-auto lg:px-3 lg:py-4">
        <div className="px-4 pt-3 lg:px-2 lg:pt-0">
          <Brand logoOnly />
          <p className="mt-1.5 text-sm font-semibold text-white/80 lg:mt-4 lg:text-base">{dashboardName(me)}</p>
        </div>
        <nav
          aria-label="Main"
          className="order-last mt-2 flex w-full overflow-x-auto px-2 [scrollbar-width:none] lg:order-none lg:mt-4 lg:flex-1 lg:flex-col lg:overflow-visible lg:px-0"
        >
          {tabs.map(({ to, label, icon: Icon, count, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              data-tour={`tab:${to}`}
              className={({ isActive }) =>
                `flex shrink-0 items-center gap-2 border-b-3 px-3 py-2.5 text-sm font-semibold transition-colors focus-visible:outline-white lg:gap-3 lg:rounded-r-xl lg:border-b-0 lg:border-l-3 lg:py-3 lg:text-base ${isActive ? "border-ace-red bg-white/12" : "border-transparent text-white/80 hover:bg-white/8 hover:text-white"}`
              }
            >
              <Icon size={19} aria-hidden className="max-lg:hidden" />
              {label}
              {!!count && (
                <span className="rounded-full bg-ace-red-dark px-2 py-0.5 text-xs text-white lg:ml-auto">
                  {count}
                </span>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="flex items-center gap-2 px-4 pt-3 lg:flex-col lg:items-stretch lg:gap-3 lg:px-2">
          {onAsk && (
            <button
              type="button"
              data-tour="ask"
              onClick={onAsk}
              className={`${small} bg-white text-ace-petrol hover:bg-ace-soft focus-visible:outline-white`}
            >
              <Sparkles size={16} aria-hidden />
              <span>
                Ask <span className="max-lg:hidden">a question</span>
              </span>
            </button>
          )}
          <p className="text-sm max-lg:hidden">
            <span className="block font-bold">{me.full_name}</span>
            <span className="block text-white/75">{me.designation}</span>
          </p>
          <button
            type="button"
            onClick={signOut}
            aria-label="Sign out"
            title="Sign out"
            className={`${small} border border-white/35 hover:bg-white/10 focus-visible:outline-white`}
          >
            <LogOut size={16} aria-hidden />
            <span className="max-lg:hidden">Sign out</span>
          </button>
        </div>
      </header>
      <main className="mx-auto w-full max-w-[100rem] px-4 py-5 lg:px-8">{children}</main>
    </div>
  );
}

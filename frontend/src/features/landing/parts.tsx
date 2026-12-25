import { ArrowRight } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import logo from "../../assets/acevector-logo.png";
import { roleKeys, roles, signInPath } from "./roles";

export const redButton =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-full bg-ace-red-dark px-6 py-2 font-semibold text-white transition-colors duration-200 hover:bg-ace-red-deep";

/** The logo, linked to the first page. Made for dark backgrounds. */
export function Brand({ logoOnly }: { logoOnly?: boolean }) {
  return (
    <Link to="/" className="flex shrink-0 items-center gap-2 sm:gap-3" aria-label="AceVector Onboarding home">
      <img src={logo} alt="" width={138} height={39} />
      {!logoOnly && (
        <span aria-hidden className="border-l border-white/30 pl-2 font-medium text-white max-[359px]:hidden sm:pl-3 sm:text-lg">
          Onboarding
        </span>
      )}
    </Link>
  );
}

/** Says plainly that this is not AceVector's own website. */
export function PrototypeNote({ className = "" }: { className?: string }) {
  return (
    <p className={`text-sm ${className}`}>
      A prototype made for the AceVector onboarding challenge, with sample data only. This is not an
      official AceVector website.
    </p>
  );
}

/** The three ways into the product. */
export function RoleLinks({ className = "" }: { className?: string }) {
  return (
    <ul className={`grid gap-3 ${className}`}>
      {roleKeys.map((key) => {
        const { visit, about, icon: Icon } = roles[key];
        return (
          <li key={key}>
            <Link
              to={signInPath(key)}
              className="group flex h-full items-center gap-4 rounded-2xl border border-ace-line bg-white px-4 py-3 text-ace-navy shadow-sm transition duration-200 hover:-translate-y-0.5 hover:border-ace-red hover:shadow-lg"
            >
              <span className="grid size-10 shrink-0 place-items-center rounded-full bg-ace-petrol text-white">
                <Icon size={20} aria-hidden />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-lg leading-snug font-bold">{visit}</span>
                <span className="block text-sm text-ace-text">{about}</span>
              </span>
              <ArrowRight
                size={20}
                aria-hidden
                className="shrink-0 text-ace-red-dark transition-transform duration-200 group-hover:translate-x-1"
              />
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

/** A heading with the short line that AceVector uses under its own headings. */
export function Heading({ children, intro, dark }: {
  children: ReactNode;
  intro?: ReactNode;
  dark?: boolean;
}) {
  return (
    <div className="mb-10 max-w-2xl">
      <h2 className="font-display text-3xl font-semibold text-balance sm:text-[2.6rem] sm:leading-tight">{children}</h2>
      <span aria-hidden className={`mt-3 block h-0.5 w-24 ${dark ? "bg-white" : "bg-ace-red"}`} />
      {intro && <p className={`mt-5 text-lg ${dark ? "text-white/85" : "text-ace-text"}`}>{intro}</p>}
    </div>
  );
}

/** Fades its content in once, when it first scrolls into view. */
export function Reveal({ children, delay = 0, className = "" }: {
  children: ReactNode;
  delay?: number;
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [shown, setShown] = useState(typeof IntersectionObserver === "undefined");
  useEffect(() => {
    if (shown || !ref.current) return;
    const observer = new IntersectionObserver(
      ([entry]) => entry?.isIntersecting && setShown(true),
      { rootMargin: "0px 0px -8% 0px" },
    );
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [shown]);
  return (
    <div
      ref={ref}
      style={{ transitionDelay: `${delay}ms` }}
      className={`transition duration-[260ms] ease-out motion-reduce:translate-y-0 motion-reduce:opacity-100 ${shown ? "" : "translate-y-3 opacity-0"} ${className}`}
    >
      {children}
    </div>
  );
}

/** Frames a drawing of a screen, so nobody mistakes it for live data. */
export function SampleFrame({ title, children, className = "" }: {
  title: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <figure className={`rounded-2xl border border-ace-line bg-white text-ace-navy shadow-xl ${className}`}>
      <figcaption className="flex items-center justify-between gap-3 border-b border-ace-line px-5 py-3">
        <span className="font-bold">{title}</span>
        <span className="rounded-full bg-ace-soft px-3 py-1 text-xs font-semibold whitespace-nowrap text-ace-petrol">
          Sample preview
        </span>
      </figcaption>
      <div className="p-5">{children}</div>
    </figure>
  );
}

export function Bar({ percent }: { percent: number }) {
  return (
    <div aria-hidden className="h-2 overflow-hidden rounded-full bg-ace-soft">
      <div className="ace-grow h-full rounded-full bg-ace-petrol" style={{ width: `${percent}%` }} />
    </div>
  );
}

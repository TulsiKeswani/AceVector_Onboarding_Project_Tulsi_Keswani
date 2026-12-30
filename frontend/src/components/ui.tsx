import type { UseQueryResult } from "@tanstack/react-query";
import { LoaderCircle, RefreshCw, X } from "lucide-react";
import { type ButtonHTMLAttributes, type ReactNode, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { photoUrl } from "../api/client";

const buttonStyles = {
  primary: "bg-brand text-white hover:bg-brand-dark",
  secondary: "border border-line bg-white text-ink hover:bg-canvas",
  quiet: "text-brand hover:bg-brand-soft",
  /** The one main action of a page in AceVector's look. */
  accent: "bg-ace-red-dark text-white hover:bg-ace-red-deep",
};

const buttonShape =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-button px-4 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-60";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  look?: keyof typeof buttonStyles;
  busy?: boolean;
}

export function Button({ look = "primary", busy, className = "", children, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      {...rest}
      disabled={busy || rest.disabled}
      className={`${buttonShape} ${buttonStyles[look]} ${className}`}
    >
      {busy && <LoaderCircle size={16} className="animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

/** A link that looks like a button, for moving to another page. */
export function ButtonLink({ to, look = "primary", label, children }: {
  to: string;
  /** Says more than the words on the button, for people who cannot see what it is next to. */
  label?: string;
  look?: keyof typeof buttonStyles;
  children: ReactNode;
}) {
  return (
    <Link to={to} aria-label={label} className={`${buttonShape} ${buttonStyles[look]}`}>
      {children}
    </Link>
  );
}

export function Card({ title, children, className = "" }: {
  title?: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-xl border border-line bg-white p-5 ${className}`}>
      {title && <h2 className="mb-3 text-lg font-semibold">{title}</h2>}
      {children}
    </section>
  );
}

/** Someone's photo, or their initials when there is none or it cannot be loaded. */
export function Avatar({ name, photoId, large }: {
  name: string;
  photoId?: string | null;
  large?: boolean;
}) {
  const [broken, setBroken] = useState<string | null>(null);
  if (photoId && broken !== photoId) {
    return (
      <img
        src={photoUrl(photoId)}
        alt=""
        loading="lazy"
        onError={() => setBroken(photoId)}
        className={`shrink-0 rounded-full object-cover ${large ? "size-16" : "size-10"}`}
      />
    );
  }
  const words = name.split(" ").filter(Boolean);
  const initials = [words[0], words.length > 1 ? words.at(-1) : ""].map((w) => w?.[0] ?? "");
  return (
    <span
      aria-hidden
      className={`grid shrink-0 place-items-center rounded-full font-bold ${large ? "size-16 bg-white text-xl text-ace-petrol" : "size-10 bg-brand-soft text-sm text-brand"}`}
    >
      {initials}
    </span>
  );
}

const badgeStyles = {
  neutral: "bg-canvas text-muted",
  brand: "bg-brand-soft text-brand-dark",
  good: "bg-good-soft text-good",
  warn: "bg-warn-soft text-warn",
  bad: "bg-bad-soft text-bad",
};
export type Tone = keyof typeof badgeStyles;

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-flex rounded-md px-2 py-0.5 text-xs font-semibold whitespace-nowrap ${badgeStyles[tone]}`}>
      {children}
    </span>
  );
}

/** A titled part of a side panel. */
export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-2 font-semibold">{title}</h3>
      {children}
    </section>
  );
}

/** Switches between the parts of a side panel. */
export function Tabs<T extends string>({ label, names, current, onChange }: {
  label: string;
  names: Record<T, string>;
  current: T;
  onChange: (name: T) => void;
}) {
  return (
    <div role="tablist" aria-label={label} className="flex flex-wrap gap-1 border-b border-line">
      {(Object.keys(names) as T[]).map((name) => (
        <button
          key={name}
          type="button"
          role="tab"
          aria-selected={current === name}
          onClick={() => onChange(name)}
          className={`border-b-2 px-2 py-2 text-sm font-semibold sm:px-3 ${current === name ? "border-brand text-brand" : "border-transparent text-muted hover:text-ink"}`}
        >
          {names[name]}
        </button>
      ))}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-lg bg-canvas px-4 py-5 text-sm text-muted">{children}</p>;
}

/** Shows loading and error states, so each screen only describes its content. */
export function Loaded<T>({ query, children }: {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
}) {
  if (query.data !== undefined) return children(query.data);
  if (query.isError) {
    return (
      <div role="alert" className="rounded-xl border border-line bg-white p-6 text-center">
        <p className="font-semibold">We could not load this.</p>
        <p className="mt-1 mb-4 text-sm text-muted">{query.error.message}</p>
        <Button look="secondary" busy={query.isFetching} onClick={() => query.refetch()}>
          <RefreshCw size={16} aria-hidden /> Try again
        </Button>
      </div>
    );
  }
  return (
    <div role="status" aria-label="Loading" className="animate-pulse space-y-4">
      <div className="h-28 rounded-xl bg-line" />
      <div className="h-48 rounded-xl bg-line" />
    </div>
  );
}

interface PanelProps {
  title: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}

/** The browser's own dialog keeps keyboard focus inside and closes on Escape. */
function Panel({ title, onClose, children, footer, shape }: PanelProps & { shape: string }) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => event.target === ref.current && onClose()}
      className={`bg-white text-ink shadow-xl ${shape}`}
    >
      <div className="flex h-full flex-col">
        <header className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
          <h2 id={titleId} className="text-xl font-semibold">
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="-m-1 rounded-lg p-2 text-muted hover:bg-canvas"
          >
            <X size={20} aria-hidden />
          </button>
        </header>
        <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5">{children}</div>
        {footer && <footer className="border-t border-line px-5 py-4 empty:hidden">{footer}</footer>}
      </div>
    </dialog>
  );
}

/** A panel at the side of the screen, for acting on one thing. */
export const Drawer = ({ wide, ...rest }: PanelProps & { wide?: boolean }) => (
  <Panel
    {...rest}
    shape={`fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-full ${wide ? "max-w-2xl" : "max-w-lg"}`}
  />
);

/** A window over the page. For a long list its height stays the same from page to page. */
export const Popup = ({ short, ...rest }: PanelProps & { short?: boolean }) => (
  <Panel
    {...rest}
    shape={`m-auto w-[calc(100%-1.5rem)] rounded-xl ${short ? "max-h-[calc(100dvh-2rem)] max-w-2xl overflow-y-auto" : "h-[min(46rem,calc(100dvh-2rem))] max-h-none max-w-3xl"}`}
  />
);

/** Moves through a long list one page at a time. Hidden when everything fits. */
export function Pager({ total, size, offset, onChange }: {
  total: number;
  size: number;
  offset: number;
  onChange: (offset: number) => void;
}) {
  if (total <= size && offset === 0) return null;
  return (
    <nav aria-label="Pages" className="flex items-center justify-between gap-3">
      <Button look="secondary" disabled={offset === 0} onClick={() => onChange(offset - size)}>
        Previous
      </Button>
      <p className="text-sm text-muted">
        {Math.min(offset + 1, total)} to {Math.min(offset + size, total)} of {total}
      </p>
      <Button
        look="secondary"
        disabled={offset + size >= total}
        onClick={() => onChange(offset + size)}
      >
        Next
      </Button>
    </nav>
  );
}

/** A labelled form field. */
export function Field({ label, hint, children }: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-muted">{hint}</span>}
    </label>
  );
}

export const inputStyle =
  "w-full rounded-lg border border-line bg-white px-3 py-2 text-base placeholder:text-muted";

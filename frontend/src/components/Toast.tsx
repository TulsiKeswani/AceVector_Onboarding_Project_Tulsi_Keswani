import { CircleAlert, CircleCheck } from "lucide-react";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useState,
} from "react";
import { createPortal } from "react-dom";

type Tone = "success" | "error";
type Show = (message: string, tone?: Tone) => void;

const ToastContext = createContext<Show>(() => undefined);
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<{ message: string; tone: Tone; id: number } | null>(null);
  const show = useCallback<Show>((message, tone = "success") => {
    setToast({ message, tone, id: Date.now() });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), toast.tone === "error" ? 7000 : 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  // An open drawer hides everything outside it, so the message lives inside the top drawer.
  // It moves back out when that drawer closes, so the message is never lost with it.
  const [host] = useState(() => document.createElement("div"));
  useLayoutEffect(() => {
    if (!toast) return;
    const place = () => {
      const target = [...document.querySelectorAll("dialog[open]")].at(-1) ?? document.body;
      if (host.parentElement !== target) target.append(host);
    };
    place();
    const observer = new MutationObserver(place);
    observer.observe(document.body, { childList: true, subtree: true, attributeFilter: ["open"] });
    return () => {
      observer.disconnect();
      host.remove();
    };
  }, [toast, host]);

  const Icon = toast?.tone === "error" ? CircleAlert : CircleCheck;

  return (
    <ToastContext.Provider value={show}>
      {children}
      {toast &&
        createPortal(
          <div
            key={toast.id}
            role={toast.tone === "error" ? "alert" : "status"}
            className={`fixed bottom-5 left-1/2 z-50 flex w-max max-w-[90vw] -translate-x-1/2 items-center gap-2 rounded-lg px-4 py-3 text-sm font-medium text-white shadow-lg ${toast.tone === "error" ? "bg-bad" : "bg-ink"}`}
          >
            <Icon size={18} aria-hidden className="shrink-0" />
            {toast.message}
          </div>,
          host,
        )}
    </ToastContext.Provider>
  );
}

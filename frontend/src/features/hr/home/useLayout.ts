import { useState } from "react";

import { useChange, useHomeLayout } from "../../../api/hooks";
import type { HomeLayout, Me } from "../../../api/types";
import { useToast } from "../../../components/Toast";
import { type Layout, fit, same, usual } from "./layout";

/** The sample account is shared by everyone, so its layout stays in this browser. */
const KEY = "hr-home-layout";

function fromBrowser(): Layout {
  try {
    return fit(JSON.parse(localStorage.getItem(KEY) ?? "null") as HomeLayout | null);
  } catch {
    return usual;
  }
}

export function useLayout(me: Me) {
  const toast = useToast();
  const change = useChange();
  const query = useHomeLayout(!me.is_sample);
  const [local, setLocal] = useState(fromBrowser);
  const layout = me.is_sample ? local : fit(query.data?.layout);

  const save = (next: Layout, onSaved: () => void) => {
    const reset = same(next, usual);
    const success = reset ? "Your Home page is back to the usual one" : "Your Home page is saved";
    if (!me.is_sample) {
      change.save(
        reset
          ? { method: "DELETE", path: "/hr/home-layout", success }
          : { path: "/hr/home-layout", body: next, success },
        onSaved,
      );
      return;
    }
    try {
      if (reset) localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, JSON.stringify(next));
      toast(success);
    } catch {
      toast("This browser cannot save it, so it stays until you close the page.", "error");
    }
    setLocal(next);
    onSaved();
  };
  return {
    layout,
    save,
    saving: change.isPending,
    /** Waits for the person's own page, so the usual one does not flash first. */
    ready: me.is_sample || !query.isPending,
    /** If their own page could not be loaded, saving would replace it unseen. */
    canChange: me.is_sample || query.data !== undefined,
  };
}

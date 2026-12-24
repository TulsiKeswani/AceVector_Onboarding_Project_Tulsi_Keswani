import { useSearchParams } from "react-router-dom";

/** Keeps filters in the address, so a filtered list can be linked to and survives a reload. */
export function useFilters<K extends string>(names: readonly K[]) {
  const [params, setParams] = useSearchParams();
  const values = Object.fromEntries(names.map((n) => [n, params.get(n) ?? ""])) as Record<K, string>;
  const update = (changes: Record<string, string>) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        for (const [name, value] of Object.entries(changes)) {
          if (value) next.set(name, value);
          else next.delete(name);
        }
        return next;
      },
      { replace: true },
    );
  return {
    values,
    offset: Math.max(0, Number.parseInt(params.get("from") ?? "0", 10) || 0),
    set: (name: K, value: string) => update({ [name]: value, from: "" }),
    setOffset: (offset: number) => update({ from: offset ? String(offset) : "" }),
    clear: () => update({ ...Object.fromEntries(names.map((n) => [n, ""])), from: "" }),
  };
}

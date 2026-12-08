import { useCallback, useEffect, useRef, useState } from "react";

// Run an async loader whenever `deps` change. Returns { data, error, loading, reload }.
// Out-of-order responses are ignored so a slow old request can't overwrite a newer one.
export function useFetch(loader, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const run = useRef(0);

  const load = useCallback(async () => {
    const id = ++run.current;
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const data = await loader();
      if (id === run.current) setState({ data, error: null, loading: false });
    } catch (err) {
      if (err.name === "AbortError") return;
      if (id === run.current) setState((s) => ({ data: s.data, error: err.message, loading: false }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    load();
  }, [load]);

  return { ...state, reload: load };
}

export function useDebounced(value, ms = 300) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function useTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} · QuickCart Hub` : "QuickCart Hub";
  }, [title]);
}

// Wrap a mutation: tracks `busy`, captures the error message, returns the result (or undefined on failure).
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = useCallback(async (fn) => {
    setBusy(true);
    setError("");
    try {
      return await fn();
    } catch (err) {
      setError(err.message);
      return undefined;
    } finally {
      setBusy(false);
    }
  }, []);
  return { run, busy, error, setError };
}

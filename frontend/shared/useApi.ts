// 읽기 API 를 부르는 훅. 화면이 닫히면 요청을 끊고, poll 을 주면 그 간격(ms)으로 다시 읽는다.
import { useCallback, useEffect, useRef, useState } from "react";
import { apiGet } from "./api";

export interface ApiState<T> {
  data: T | null;
  error: unknown;
  loading: boolean;
  reload: () => void;
  updatedAt: number | null;
}

export function useApi<T>(path: string | null, poll?: number): ApiState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState<boolean>(path !== null);
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  const [tick, setTick] = useState(0);
  const lastPath = useRef<string | null>(null);

  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (path === null) {
      setData(null);
      setLoading(false);
      return undefined;
    }
    if (lastPath.current !== path) {
      setData(null);
      lastPath.current = path;
    }
    const ctl = new AbortController();
    setLoading(true);
    apiGet<T>(path, ctl.signal)
      .then((d) => {
        setData(d);
        setError(null);
        setUpdatedAt(Date.now());
      })
      .catch((e: unknown) => {
        if (e instanceof DOMException && e.name === "AbortError") return;
        setError(e);
      })
      .finally(() => {
        if (!ctl.signal.aborted) setLoading(false);
      });
    return () => ctl.abort();
  }, [path, tick]);

  useEffect(() => {
    if (!poll || path === null) return undefined;
    const id = window.setInterval(() => setTick((t) => t + 1), poll);
    return () => window.clearInterval(id);
  }, [poll, path]);

  return { data, error, loading, reload, updatedAt };
}

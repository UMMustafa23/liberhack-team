"use client";

import { useCallback, useEffect, useRef, useState } from "react";

interface QueryState<T> {
  key: string | null;
  data?: T;
  error?: unknown;
}

export interface QueryResult<T> {
  /** Данните за текущия key (по време на презареждане остават последните). */
  data: T | undefined;
  error: unknown;
  loading: boolean;
  reload: () => void;
}

/**
 * Зарежда данни при смяна на key (напр. бизнес + филтри) и отказва старата заявка.
 * key = null — не зарежда нищо. Данни от друг key (напр. друг бизнес) не се показват.
 */
export function useQuery<T>(
  key: string | null,
  fetcher: (signal: AbortSignal) => Promise<T>,
): QueryResult<T> {
  const [state, setState] = useState<QueryState<T>>({ key: null });
  const [version, setVersion] = useState(0);
  const fetcherRef = useRef(fetcher);

  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  const requestKey = key === null ? null : `${key}#${version}`;

  useEffect(() => {
    if (key === null) return;
    const controller = new AbortController();
    const stamp = `${key}#${version}`;
    fetcherRef.current(controller.signal).then(
      (data) => setState({ key: stamp, data }),
      (error: unknown) => {
        if (controller.signal.aborted) return;
        setState({ key: stamp, error });
      },
    );
    return () => controller.abort();
  }, [key, version]);

  const reload = useCallback(() => setVersion((value) => value + 1), []);

  const sameKey = key !== null && state.key?.startsWith(`${key}#`) === true;
  return {
    data: sameKey ? state.data : undefined,
    error: state.key === requestKey ? state.error : undefined,
    loading: key !== null && state.key !== requestKey,
    reload,
  };
}

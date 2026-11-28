"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { apiJson } from "@/lib/api-fetch";

/** Filters sent as query parameters (`{available: "1"}` -> `?available=1`). Empty values are dropped. */
export type TableFilters = Record<string, string>;

type Options<T> = {
  /** BFF route, e.g. `/api/library/books`. Receives `?page=&page_size=&q=` plus the filters. */
  endpoint: string;
  perPage?: number;
  /** Backend item -> table row. Declare it at module level (stable reference). */
  mapRow?: (item: Record<string, unknown>) => T;
  debounceMs?: number;
  /** Mirror page / search / filters in the URL (`?page=&q=&f_x=`): reload and "back" find the same state. */
  syncUrl?: boolean;
};

type Envelope = { count?: number; results?: unknown[] };

function readUrl(): { query: string; filters: TableFilters; page: number } {
  if (typeof window === "undefined") return { query: "", filters: {}, page: 1 };
  const params = new URLSearchParams(window.location.search);
  const filters: TableFilters = {};
  params.forEach((value, key) => {
    if (key.startsWith("f_") && value.trim()) filters[key.slice(2)] = value;
  });
  const page = Number(params.get("page") ?? "1");
  return { query: params.get("q") ?? "", filters, page: Number.isInteger(page) && page > 0 ? page : 1 };
}

function writeUrl(page: number, query: string, filters: TableFilters): void {
  const params = new URLSearchParams(window.location.search);
  // Only our keys: the rest of the query string is preserved.
  ["q", "page"].forEach((key) => params.delete(key));
  [...params.keys()].filter((key) => key.startsWith("f_")).forEach((key) => params.delete(key));
  if (query) params.set("q", query);
  if (page > 1) params.set("page", String(page));
  Object.entries(filters).forEach(([key, value]) => value.trim() && params.set(`f_${key}`, value.trim()));
  const search = params.toString();
  window.history.replaceState(null, "", search ? `${window.location.pathname}?${search}` : window.location.pathname);
}

/** Module-level, hence stable: a new function per render would refetch forever. */
const identity = (item: Record<string, unknown>): unknown => item;

/**
 * A table paginated, searched and filtered BY THE SERVER (Django `EnvelopePagination`).
 *
 * Why not fetch 100 rows and filter in the browser? The search would miss every match
 * outside the loaded page, and "no data" would look like "no result".
 *
 * - typing is debounced; changing the search or a filter goes back to page 1;
 * - only the latest request may write (older ones are aborted): no flicker of stale rows;
 * - loading and error are explicit, so the table never shows old data as current.
 *
 *     const table = useServerTable<Book>({ endpoint: "/api/library/books" });
 *     <DataTable rows={table.rows} loading={table.isLoading} ... />
 *     <TablePagination page={table.page} count={table.count} perPage={table.perPage} onPageChange={table.setPage} />
 */
export function useServerTable<T>({ endpoint, perPage = 20, mapRow, debounceMs = 300, syncUrl = false }: Options<T>) {
  const initial = useMemo(() => (syncUrl ? readUrl() : { query: "", filters: {}, page: 1 }), [syncUrl]);
  const [query, setQueryState] = useState(initial.query);
  const [debouncedQuery, setDebouncedQuery] = useState(initial.query.trim());
  const [filters, setFiltersState] = useState<TableFilters>(initial.filters);
  const [page, setPage] = useState(initial.page);
  const [rows, setRows] = useState<T[]>([]);
  const [count, setCount] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef<AbortController | null>(null);
  const toRow = (mapRow ?? identity) as (item: Record<string, unknown>) => T;

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(query.trim()), debounceMs);
    return () => clearTimeout(timer);
  }, [query, debounceMs]);

  // Stable key: no refetch when an identical filters object is rebuilt.
  const filtersKey = JSON.stringify(filters);

  const load = useCallback(async () => {
    latest.current?.abort();
    const controller = new AbortController();
    latest.current = controller;
    setIsLoading(true);
    setError(null);

    const params = new URLSearchParams({ page: String(page), page_size: String(perPage) });
    if (debouncedQuery) params.set("q", debouncedQuery);
    Object.entries(JSON.parse(filtersKey) as TableFilters).forEach(([key, value]) => value.trim() && params.set(key, value.trim()));

    try {
      const result = await apiJson<Envelope | unknown[]>(`${endpoint}?${params}`, {
        signal: controller.signal,
        fallback: "Could not load the list. Try again in a moment.",
      });
      if (controller.signal.aborted) return;
      if (!result.ok) {
        if (!result.silent) setError(result.message);
        return;
      }
      const data = result.data;
      const items = Array.isArray(data) ? data : (data?.results ?? []);
      const total = Array.isArray(data) ? items.length : (data?.count ?? 0);
      // A page kept in the URL that no longer exists (?page=3 with 5 rows): back to page 1.
      if (items.length === 0 && total > 0 && page > 1) {
        setPage(1);
        return;
      }
      setRows((items as Record<string, unknown>[]).map(toRow));
      setCount(total);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return; // replaced or unmounted
      setError("Could not load the list. Try again in a moment.");
    } finally {
      if (latest.current === controller) setIsLoading(false);
    }
  }, [endpoint, page, perPage, debouncedQuery, filtersKey, toRow]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- loading from the server is this hook's job.
    void load();
  }, [load]);

  useEffect(() => () => latest.current?.abort(), []);

  useEffect(() => {
    if (syncUrl) writeUrl(page, debouncedQuery, JSON.parse(filtersKey) as TableFilters);
  }, [syncUrl, page, debouncedQuery, filtersKey]);

  const setQuery = useCallback((next: string) => {
    setQueryState(next);
    setPage(1);
  }, []);

  const setFilter = useCallback((key: string, value: string) => {
    setFiltersState((current) => ({ ...current, [key]: value }));
    setPage(1);
  }, []);

  return {
    rows,
    count,
    page,
    perPage,
    query,
    filters,
    isLoading,
    error,
    setQuery,
    setFilter,
    setPage,
    /** Reload the current page (after an action that changed the data). */
    refresh: load,
    hasActiveSearch: debouncedQuery !== "" || Object.values(filters).some((value) => value.trim() !== ""),
  };
}

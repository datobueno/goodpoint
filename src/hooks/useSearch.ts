/**
 * useSearch - Custom hook for search and filtering
 */
import { useState, useCallback } from "react";
import * as api from "../lib/api";
import type { HighlightItem } from "./useHighlights";

export type SearchParams = {
  query?: string;
  sources?: string;
  colors?: string;
  pages?: string;
  fuzzyThreshold?: number;
};

export const useSearch = () => {
  const [results, setResults] = useState<HighlightItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastQuery, setLastQuery] = useState<SearchParams>({});

  const search = useCallback(async (params: SearchParams) => {
    setLoading(true);
    setError(null);
    setLastQuery(params);
    
    try {
      const data = await api.searchHighlights(params);
      const grouped: Array<{ highlights?: HighlightItem[] }> = Array.isArray(data?.grouped_results)
        ? data.grouped_results
        : [];
      const flattened: HighlightItem[] = [];

      grouped.forEach((group) => {
        if (Array.isArray(group?.highlights)) {
          flattened.push(...group.highlights);
        }
      });
      setResults(flattened);
      return data;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Search failed");
      setResults([]);
      throw err;
    } finally {
      setLoading(false);
    }
  }, []);

  const clear = useCallback(() => {
    setResults([]);
    setError(null);
    setLastQuery({});
  }, []);

  return {
    results,
    loading,
    error,
    lastQuery,
    search,
    clear
  };
};

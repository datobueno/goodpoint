import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CornerDownLeft, FileText, FolderClosed, X } from "lucide-react";
import { cn } from "../lib/utils";
import { mapColorToHex } from "../lib/colorMap";
import {
  fetchSearchScopes,
  searchAll,
  searchHighlights,
} from "../lib/api";
import {
  SearchGroup,
  SearchHighlight,
  SearchResultsList,
  UnifiedSearchGroup,
  UnifiedSearchResult,
  UnifiedSearchResultsList
} from "./HighlightsSearchResults";

export type SearchScopeOption = {
  key: string;
  label: string;
  type?: "folder" | "file";
};

export type SearchScopeData = {
  highlights: SearchHighlight[];
  pdfHashes: string[];
};

type HighlightsSearchPanelProps = {
  apiBase: string;
  sourceOptions: string[];
  colorOptions: string[];
  className?: string;
  autoFocus?: boolean;
  query?: string;
  selectedSources?: string[];
  selectedColors?: string[];
  scopeOptions?: SearchScopeOption[];
  selectedScopes?: string[];
  scopeDataByKey?: Record<string, SearchScopeData>;
  onResolveScope?: (scopeKey: string) => Promise<SearchScopeData>;
  onQueryChange?: (value: string) => void;
  onSelectedSourcesChange?: (values: string[]) => void;
  onSelectedColorsChange?: (values: string[]) => void;
  onSelectedScopesChange?: (values: string[]) => void;
  onSelectResult?: (highlightId: string) => void;
  searchMode?: "highlights" | "all";
  onSearchModeChange?: (mode: "highlights" | "all") => void;
};

type Suggestion = {
  type: "scope" | "source" | "color";
  label: string;
  value: string;
  scopeType?: "folder" | "file";
  colorHex?: string;
};

const SEARCH_CACHE_TTL_MS = 5 * 60 * 1000;

const highlightsResultsCache = new Map<string, { timestamp: number; groups: SearchGroup[] }>();
const unifiedResultsCache = new Map<string, { timestamp: number; groups: UnifiedSearchGroup[] }>();
const scopeSuggestionsCache = new Map<string, { timestamp: number; scopes: SearchScopeOption[] }>();

const readFreshCache = <T,>(
  cache: Map<string, { timestamp: number } & T>,
  key: string
): T | null => {
  const entry = cache.get(key);
  if (!entry) return null;
  if (Date.now() - entry.timestamp > SEARCH_CACHE_TTL_MS) {
    cache.delete(key);
    return null;
  }
  const { timestamp: _timestamp, ...value } = entry;
  return value as T;
};

const writeCache = <T,>(
  cache: Map<string, { timestamp: number } & T>,
  key: string,
  value: T
) => {
  cache.set(key, {
    timestamp: Date.now(),
    ...value,
  });
};

const buildCacheKey = (parts: Array<string | string[]>) =>
  parts
    .map((part) =>
      Array.isArray(part) ? [...part].sort().join("|") : part
    )
    .join("::");

const normalizeText = (value: string) => value.trim().toLowerCase();

const formatMatchCount = (index: number, count: number) => {
  const safeCount = Math.max(0, count);
  if (safeCount === 0) return "0/0";
  const safeIndex = Math.min(Math.max(index + 1, 1), safeCount);
  return `${safeIndex}/${safeCount}`;
};

const isDarkColor = (hex: string) => {
  const cleaned = hex.replace("#", "");
  if (cleaned.length !== 6) return false;
  const r = parseInt(cleaned.slice(0, 2), 16);
  const g = parseInt(cleaned.slice(2, 4), 16);
  const b = parseInt(cleaned.slice(4, 6), 16);
  const luminance = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
  return luminance < 0.45;
};

const SearchBadge = ({
  label,
  onRemove,
  className,
  textClassName,
  style
}: {
  label: string;
  onRemove: () => void;
  className?: string;
  textClassName?: string;
  style?: React.CSSProperties;
}) => (
  <div
    className={cn(
      "flex h-8 min-w-[80px] max-w-[148px] items-center gap-1 rounded-[4px] px-2",
      className
    )}
    style={style}
  >
    <span
      className={cn(
        "flex-1 truncate text-[14px] font-semibold leading-4",
        textClassName
      )}
      title={label}
    >
      {label}
    </span>
    <button
      type="button"
      className="flex h-4 w-4 items-center justify-center"
      onClick={onRemove}
      aria-label={`Remove ${label}`}
    >
      <X className="h-4 w-4" />
    </button>
  </div>
);

const SearchItem = ({
  label,
  active = false,
  icon = "file",
  prefix
}: {
  label: string;
  active?: boolean;
  icon?: "folder" | "file" | "none";
  prefix?: React.ReactNode;
}) => (
  <div
    className={cn(
      "flex min-h-[40px] items-center gap-2 rounded-sm px-2 py-2 text-[16px] text-black transition-colors hover:bg-neutral-200",
      active && "bg-neutral-200"
    )}
  >
    {icon === "folder" ? (
      <FolderClosed className="h-5 w-5 shrink-0 text-black" aria-hidden="true" />
    ) : null}
    {icon === "file" ? (
      <FileText className="h-6 w-6 shrink-0 text-black" aria-hidden="true" />
    ) : null}
    {prefix}
    <span className="flex-1 truncate">{label}</span>
  </div>
);

const SearchScopeBadge = ({
  label,
  scopeType,
  onRemove,
}: {
  label: string;
  scopeType?: "folder" | "file";
  onRemove: () => void;
}) => (
  <SearchBadge
    label={`@${label}`}
    onRemove={onRemove}
    className={scopeType === "file" ? "bg-neutral-900 text-white" : "bg-neutral-100 text-black"}
    textClassName={scopeType === "file" ? "text-white" : undefined}
  />
);

export const HighlightsSearchPanel: React.FC<HighlightsSearchPanelProps> = ({
  apiBase,
  sourceOptions,
  colorOptions,
  className,
  autoFocus = false,
  query: queryProp,
  selectedSources: selectedSourcesProp,
  selectedColors: selectedColorsProp,
  scopeOptions = [],
  selectedScopes: selectedScopesProp,
  onQueryChange,
  onSelectedSourcesChange,
  onSelectedColorsChange,
  onSelectedScopesChange,
  onSelectResult,
  searchMode: searchModeProp,
  onSearchModeChange
}) => {
  const [groups, setGroups] = useState<SearchGroup[]>([]);
  const [unifiedGroups, setUnifiedGroups] = useState<UnifiedSearchGroup[]>([]);
  const [localQuery, setLocalQuery] = useState(queryProp ?? "");
  const [localSelectedSources, setLocalSelectedSources] = useState<string[]>(
    selectedSourcesProp ?? []
  );
  const [localSelectedColors, setLocalSelectedColors] = useState<string[]>(
    selectedColorsProp ?? []
  );
  const [localSelectedScopes, setLocalSelectedScopes] = useState<string[]>(
    selectedScopesProp ?? []
  );
  const [localSearchMode, setLocalSearchMode] = useState<"highlights" | "all">(
    searchModeProp ?? "highlights"
  );
  const [knownScopeOptions, setKnownScopeOptions] = useState<SearchScopeOption[]>(scopeOptions);
  const [scopeError, setScopeError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeSuggestionIndex, setActiveSuggestionIndex] = useState(-1);
  const [activeResultIndex, setActiveResultIndex] = useState(-1);
  const [searchRequestVersion, setSearchRequestVersion] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const resultRefs = useRef<Map<number, HTMLDivElement>>(new Map());
  const immediateSearchRef = useRef(false);

  const registerResultRef = useCallback((index: number, node: HTMLDivElement | null) => {
    if (node) {
      resultRefs.current.set(index, node);
    } else {
      resultRefs.current.delete(index);
    }
  }, []);

  const isQueryControlled = queryProp !== undefined && !!onQueryChange;
  const isSourcesControlled = selectedSourcesProp !== undefined && !!onSelectedSourcesChange;
  const isColorsControlled = selectedColorsProp !== undefined && !!onSelectedColorsChange;
  const isScopesControlled = selectedScopesProp !== undefined && !!onSelectedScopesChange;
  const isSearchModeControlled = searchModeProp !== undefined && !!onSearchModeChange;

  const query = isQueryControlled ? (queryProp ?? "") : localQuery;
  const selectedSources = isSourcesControlled ? (selectedSourcesProp ?? []) : localSelectedSources;
  const selectedColors = isColorsControlled ? (selectedColorsProp ?? []) : localSelectedColors;
  const selectedScopes = isScopesControlled ? (selectedScopesProp ?? []) : localSelectedScopes;
  const searchMode = isSearchModeControlled ? searchModeProp ?? "highlights" : localSearchMode;
  const hasActiveFilters =
    selectedSources.length > 0 || selectedColors.length > 0 || selectedScopes.length > 0;
  const hasSearchSignal = query.trim().length > 0 || hasActiveFilters;

  const setQueryValue = (value: string) => {
    if (isQueryControlled) {
      onQueryChange?.(value);
    } else {
      setLocalQuery(value);
    }
  };

  const updateSelectedSources = (updater: (prev: string[]) => string[]) => {
    const next = updater(selectedSources);
    if (isSourcesControlled) {
      onSelectedSourcesChange?.(next);
    } else {
      setLocalSelectedSources(next);
    }
  };

  const updateSelectedColors = (updater: (prev: string[]) => string[]) => {
    const next = updater(selectedColors);
    if (isColorsControlled) {
      onSelectedColorsChange?.(next);
    } else {
      setLocalSelectedColors(next);
    }
  };

  const updateSelectedScopes = (updater: (prev: string[]) => string[]) => {
    const next = updater(selectedScopes);
    setScopeError(null);
    if (isScopesControlled) {
      onSelectedScopesChange?.(next);
    } else {
      setLocalSelectedScopes(next);
    }
  };

  const setSearchModeValue = (next: "highlights" | "all") => {
    if (isSearchModeControlled) {
      onSearchModeChange?.(next);
    } else {
      setLocalSearchMode(next);
    }
  };

  const triggerSearch = useCallback(
    (immediate = false) => {
      immediateSearchRef.current = immediate;
      setSearchRequestVersion((previous) => previous + 1);
    },
    []
  );

  const normalizedBase = apiBase ? apiBase.replace(/\/$/, "") : "";
  const mentionMatch = query?.match(/(?:^|\s)@([\w\-.]*)$/);
  const mentionQuery = mentionMatch ? mentionMatch[1] : "";
  const normalizedMention = normalizeText(mentionQuery);
  const selectedSourceKeys = useMemo(
    () => new Set(selectedSources.map((source) => normalizeText(source))),
    [selectedSources]
  );
  const selectedColorKeys = useMemo(
    () => new Set(selectedColors.map((color) => normalizeText(color))),
    [selectedColors]
  );
  const selectedScopeKeys = useMemo(
    () => new Set(selectedScopes.map((scopeKey) => scopeKey.trim().toLowerCase())),
    [selectedScopes]
  );
  const scopeSuggestionsCacheKey = useMemo(
    () => buildCacheKey([normalizedBase, mentionQuery.trim(), "folder,file", "30"]),
    [mentionQuery, normalizedBase]
  );
  const highlightsCacheKey = useMemo(
    () =>
      buildCacheKey([
        normalizedBase,
        query.trim(),
        selectedSources.map((source) => normalizeText(source)),
        selectedColors.map((color) => normalizeText(color)),
        selectedScopes.map((scopeKey) => scopeKey.trim().toLowerCase()),
      ]),
    [normalizedBase, query, selectedColors, selectedScopes, selectedSources]
  );
  const unifiedCacheKey = useMemo(
    () =>
      buildCacheKey([
        normalizedBase,
        query.trim(),
        selectedScopes.map((scopeKey) => scopeKey.trim().toLowerCase()),
      ]),
    [normalizedBase, query, selectedScopes]
  );

  useEffect(() => {
    if (!scopeOptions.length) return;
    setKnownScopeOptions((previous) => {
      const next = new Map(previous.map((option) => [option.key, option]));
      scopeOptions.forEach((option) => next.set(option.key, option));
      return Array.from(next.values());
    });
  }, [scopeOptions]);

  useEffect(() => {
    if (!mentionMatch) return;

    const cached = readFreshCache(scopeSuggestionsCache, scopeSuggestionsCacheKey);
    if (cached?.scopes?.length) {
      setKnownScopeOptions((previous) => {
        const next = new Map(previous.map((option) => [option.key, option]));
        cached.scopes.forEach((scope) => next.set(scope.key, scope));
        return Array.from(next.values());
      });
      return;
    }

    const controller = new AbortController();

    fetchSearchScopes({
      query: mentionQuery,
      types: ["folder", "file"],
      limit: 30,
      apiBase: normalizedBase,
      signal: controller.signal,
    })
      .then((response) => {
        const scopes = Array.isArray(response?.scopes) ? response.scopes : [];
        const cachedScopes: SearchScopeOption[] = scopes.map((scope) => ({
          key: scope.key,
          label: scope.label,
          type: scope.type,
        }));
        writeCache(scopeSuggestionsCache, scopeSuggestionsCacheKey, {
          scopes: cachedScopes,
        });
        setKnownScopeOptions((previous) => {
          const next = new Map(previous.map((option) => [option.key, option]));
          cachedScopes.forEach((scope) => {
            next.set(scope.key, scope);
          });
          return Array.from(next.values());
        });
      })
      .catch((err) => {
        if (err instanceof Error && err.name === "AbortError") return;
        setScopeError("No se pudieron cargar las opciones de carpeta/archivo.");
      });

    return () => {
      controller.abort();
    };
  }, [mentionMatch, mentionQuery, normalizedBase, scopeSuggestionsCacheKey]);

  const scopeLookup = useMemo(
    () => new Map(knownScopeOptions.map((option) => [option.key, option])),
    [knownScopeOptions]
  );

  const scopeSuggestions = useMemo(() => {
    const available = knownScopeOptions.filter(
      (scope) => !selectedScopeKeys.has(scope.key.trim().toLowerCase())
    );
    if (!normalizedMention) return available;

    return available.filter((scope) => {
      const normalizedLabel = normalizeText(scope.label);
      const normalizedKey = normalizeText(scope.key);
      return (
        normalizedLabel.includes(normalizedMention) ||
        normalizedKey.includes(normalizedMention)
      );
    });
  }, [knownScopeOptions, normalizedMention, selectedScopeKeys]);

  const colorSuggestions = useMemo(() => {
    const deduped = new Map<string, string>();
    colorOptions.forEach((color) => {
      if (!color || typeof color !== "string") return;
      const normalized = normalizeText(color);
      if (!normalized || deduped.has(normalized)) return;
      deduped.set(normalized, color.trim());
    });
    const list = Array.from(deduped.values()).filter(
      (color) => !selectedColorKeys.has(normalizeText(color))
    );
    if (!normalizedMention) return list;
    return list.filter((color) => normalizeText(color).includes(normalizedMention));
  }, [colorOptions, normalizedMention, selectedColorKeys]);

  const sourceSuggestions = useMemo(() => {
    const list = sourceOptions.filter(
      (source) =>
        source &&
        typeof source === "string" &&
        !selectedSourceKeys.has(normalizeText(source))
    );
    if (!normalizedMention) return list;
    return list.filter((source) => normalizeText(source).includes(normalizedMention));
  }, [normalizedMention, selectedSourceKeys, sourceOptions]);

  const suggestions: Suggestion[] = useMemo(() => {
    if (!mentionMatch) return [];
    const items: Suggestion[] = [];

    scopeSuggestions.forEach((scope) => {
      items.push({
        type: "scope",
        label: `@${scope.label}`,
        value: scope.key,
        scopeType: scope.type,
      });
    });

    sourceSuggestions.forEach((source) => {
      items.push({
        type: "source",
        label: source,
        value: source
      });
    });

    colorSuggestions.forEach((color) => {
      items.push({
        type: "color",
        label: color,
        value: color,
        colorHex: mapColorToHex(color)
      });
    });

    return items;
  }, [colorSuggestions, mentionMatch, scopeSuggestions, sourceSuggestions]);

  useEffect(() => {
    if (!mentionMatch || suggestions.length === 0) {
      setActiveSuggestionIndex(-1);
      return;
    }
    setActiveSuggestionIndex((prev) =>
      prev < 0 || prev >= suggestions.length ? 0 : prev
    );
  }, [mentionMatch, suggestions]);

  const currentResults = useMemo(() => {
    if (searchMode === "all") {
      return unifiedGroups.reduce<UnifiedSearchResult[]>((acc, group) => {
        if (Array.isArray(group.items)) {
          acc.push(...group.items);
        }
        return acc;
      }, []);
    }

    return groups.reduce<SearchHighlight[]>((acc, group) => {
      if (Array.isArray(group.highlights)) {
        acc.push(...group.highlights);
      }
      return acc;
    }, []);
  }, [groups, searchMode, unifiedGroups]);

  const resultsCount = currentResults.length;
  const countLabel = formatMatchCount(activeResultIndex, resultsCount);

  useEffect(() => {
    if (mentionMatch) {
      setActiveResultIndex(-1);
      return;
    }
    if (resultsCount === 0) {
      setActiveResultIndex(-1);
      return;
    }
    setActiveResultIndex((prev) =>
      prev < 0 || prev >= resultsCount ? 0 : prev
    );
  }, [mentionMatch, resultsCount]);

  useEffect(() => {
    if (activeResultIndex < 0) return;
    const target = resultRefs.current.get(activeResultIndex);
    if (target) {
      target.scrollIntoView({ block: "start", behavior: "smooth" });
    }
  }, [activeResultIndex]);

  useEffect(() => {
    if (searchMode !== "highlights") {
      setGroups([]);
      return;
    }
    if (mentionMatch) {
      setIsLoading(false);
      return;
    }
    if (!hasSearchSignal) {
      setIsLoading(false);
      setError(null);
      setGroups([]);
      return;
    }

    const cached = readFreshCache(highlightsResultsCache, highlightsCacheKey);
    if (cached?.groups) {
      setIsLoading(false);
      setError(null);
      setGroups(cached.groups);
      return;
    }

    const controller = new AbortController();
    const delayMs = immediateSearchRef.current ? 0 : 300;
    immediateSearchRef.current = false;
    const handle = window.setTimeout(() => {
      setIsLoading(true);
      setError(null);
      searchHighlights({
        query: query.trim(),
        sources: selectedSources.length ? selectedSources.join(",") : undefined,
        colors: selectedColors.length ? selectedColors.join(",") : undefined,
        scopeKeys: selectedScopes,
        apiBase: normalizedBase,
        signal: controller.signal,
      })
        .then((data) => {
          const grouped = Array.isArray(data?.grouped_results) ? data.grouped_results : [];
          writeCache(highlightsResultsCache, highlightsCacheKey, { groups: grouped });
          setGroups(grouped);
        })
        .catch((err) => {
          if (err instanceof Error && err.name === "AbortError") return;
          setError("No se pudo cargar la busqueda.");
          setGroups([]);
        })
        .finally(() => setIsLoading(false));
    }, delayMs);

    return () => {
      window.clearTimeout(handle);
      controller.abort();
    };
  }, [
    hasSearchSignal,
    mentionMatch,
    normalizedBase,
    query,
    searchMode,
    highlightsCacheKey,
    searchRequestVersion,
    selectedColors,
    selectedScopes,
    selectedSources
  ]);

  useEffect(() => {
    if (searchMode !== "all") {
      setUnifiedGroups([]);
      return;
    }
    if (mentionMatch) {
      setUnifiedGroups([]);
      return;
    }
    if (!hasSearchSignal) {
      setIsLoading(false);
      setError(null);
      setUnifiedGroups([]);
      return;
    }

    const cached = readFreshCache(unifiedResultsCache, unifiedCacheKey);
    if (cached?.groups) {
      setIsLoading(false);
      setError(null);
      setUnifiedGroups(cached.groups);
      return;
    }

    const controller = new AbortController();
    const delayMs = immediateSearchRef.current ? 0 : 300;
    immediateSearchRef.current = false;
    const handle = window.setTimeout(async () => {
      const trimmedQuery = query.trim();
      if (!trimmedQuery) {
        setIsLoading(false);
        setUnifiedGroups([]);
        return;
      }

      try {
        setIsLoading(true);
        setError(null);
        const response = await searchAll({
          query: trimmedQuery,
          limit: 20,
          threshold: 0.5,
          scopeKeys: selectedScopes,
          contentOnly: false,
          apiBase: normalizedBase,
          signal: controller.signal,
        });

        const highlightItems: UnifiedSearchResult[] = response.results.highlights.map((item) => ({
          id: item.id,
          text: item.text,
          source_type: "highlight" as const,
          is_highlighted: true,
          page: item.page || 1,
          source: item.source || "Unknown",
          similarity_score: item.similarity_score || 0,
          color: item.color,
          color_hex: item.color_hex,
          pdf_hash: item.pdf_hash || ""
        }));
        const blockItems: UnifiedSearchResult[] = response.results.blocks.map((item) => ({
          id: item.id,
          text: item.text,
          source_type: "block" as const,
          is_highlighted: false,
          page: item.page || 1,
          source: item.source || "Unknown",
          similarity_score: item.similarity_score || 0,
          pdf_hash: item.pdf_hash || ""
        }));

        setUnifiedGroups([
          {
            section: "highlights",
            label: "Highlights",
            count: highlightItems.length,
            items: highlightItems
          },
          {
            section: "blocks",
            label: "En el contenido",
            count: blockItems.length,
            items: blockItems
          }
        ]);
        writeCache(unifiedResultsCache, unifiedCacheKey, {
          groups: [
            {
              section: "highlights",
              label: "Highlights",
              count: highlightItems.length,
              items: highlightItems
            },
            {
              section: "blocks",
              label: "En el contenido",
              count: blockItems.length,
              items: blockItems
            }
          ]
        });
      } catch (err) {
        if ((err as { name?: string })?.name === "AbortError") return;
        setError("No se pudo cargar la búsqueda.");
        setUnifiedGroups([]);
      } finally {
        setIsLoading(false);
      }
    }, delayMs);

    return () => {
      window.clearTimeout(handle);
      controller.abort();
    };
  }, [
    hasSearchSignal,
    mentionMatch,
    normalizedBase,
    query,
    searchMode,
    searchRequestVersion,
    selectedScopes,
    unifiedCacheKey,
  ]);

  useEffect(() => {
    if (!autoFocus) return;
    inputRef.current?.focus();
  }, [autoFocus]);

  const handleSelectSuggestion = (suggestion: Suggestion) => {
    if (suggestion.type === "scope") {
      updateSelectedScopes((prev) =>
        prev.some((item) => item.trim().toLowerCase() === suggestion.value.trim().toLowerCase())
          ? prev
          : [...prev, suggestion.value]
      );
    } else if (suggestion.type === "source") {
      updateSelectedSources((prev) =>
        prev.some((item) => normalizeText(item) === normalizeText(suggestion.value))
          ? prev
          : [...prev, suggestion.value]
      );
    } else {
      updateSelectedColors((prev) =>
        prev.some((item) => normalizeText(item) === normalizeText(suggestion.value))
          ? prev
          : [...prev, suggestion.value]
      );
    }
    setQueryValue(query.replace(/(?:^|\s)@[\w\-.]*$/, "").trim());
    setActiveSuggestionIndex(-1);
    inputRef.current?.focus();
  };

  const removeLastBadge = () => {
    if (selectedColors.length > 0) {
      updateSelectedColors((prev) => prev.slice(0, -1));
      return;
    }
    if (selectedScopes.length > 0) {
      updateSelectedScopes((prev) => prev.slice(0, -1));
      return;
    }
    if (selectedSources.length > 0) {
      updateSelectedSources((prev) => prev.slice(0, -1));
    }
  };

  const handleInputKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (mentionMatch) {
      if (suggestions.length === 0) return;
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setActiveSuggestionIndex((prev) =>
          prev < 0 ? 0 : (prev + 1) % suggestions.length
        );
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        setActiveSuggestionIndex((prev) =>
          prev <= 0 ? suggestions.length - 1 : prev - 1
        );
        return;
      }
      if (event.key === "Enter") {
        event.preventDefault();
        const fallbackIndex = activeSuggestionIndex >= 0 ? activeSuggestionIndex : 0;
        const selected = suggestions[fallbackIndex];
        if (selected) {
          handleSelectSuggestion(selected);
        }
      }
      return;
    }

    if ((event.key === "Backspace" || event.key === "Delete") && query.trim().length === 0) {
      if (selectedSources.length > 0 || selectedColors.length > 0 || selectedScopes.length > 0) {
        event.preventDefault();
        removeLastBadge();
      }
      return;
    }

    if (event.key === "Enter") {
      event.preventDefault();
      triggerSearch(true);
      return;
    }

    if (resultsCount === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveResultIndex((prev) =>
        prev < 0 ? 0 : (prev + 1) % resultsCount
      );
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveResultIndex((prev) =>
        prev <= 0 ? resultsCount - 1 : prev - 1
      );
      return;
    }
  };

  const removeSource = (value: string) => {
    updateSelectedSources((prev) =>
      prev.filter((item) => normalizeText(item) !== normalizeText(value))
    );
  };

  const removeColor = (value: string) => {
    updateSelectedColors((prev) =>
      prev.filter((item) => normalizeText(item) !== normalizeText(value))
    );
  };

  const removeScope = (value: string) => {
    updateSelectedScopes((prev) =>
      prev.filter((item) => item.trim().toLowerCase() !== value.trim().toLowerCase())
    );
  };

  const displayedError = error ?? scopeError;

  return (
    <section
      className={cn(
        "w-full max-w-[672px] h-[466px] rounded-lg border border-neutral-200 bg-white p-4 shadow-[0px_4px_6px_-1px_rgba(0,0,0,0.1),0px_2px_4px_-2px_rgba(0,0,0,0.1)]",
        className
      )}
      style={{ fontFamily: "IBM Plex Sans" }}
    >
      <div className="flex h-full flex-col gap-4">
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-2">
            <button
              type="button"
              className={cn(
                "rounded px-2 py-1 text-xs font-medium transition-colors",
                searchMode === "highlights"
                  ? "bg-neutral-900 text-white"
                  : "bg-neutral-100 text-neutral-600 hover:bg-neutral-200"
              )}
              onClick={() => setSearchModeValue("highlights")}
            >
              Solo highlights
            </button>
            <button
              type="button"
              className={cn(
                "rounded px-2 py-1 text-xs font-medium transition-colors",
                searchMode === "all"
                  ? "bg-neutral-900 text-white"
                  : "bg-neutral-100 text-neutral-600 hover:bg-neutral-200"
              )}
              onClick={() => setSearchModeValue("all")}
            >
              Todo el contenido
            </button>
          </div>

          <div
            className="flex min-h-[48px] w-full flex-wrap items-center gap-2 rounded-md border border-neutral-200 px-3 py-2 text-[16px] text-black focus-within:border-black"
            onMouseDown={(event) => {
              if (event.target === event.currentTarget) {
                event.preventDefault();
                inputRef.current?.focus();
              }
            }}
          >
            {selectedSources.map((source) => (
              <SearchBadge
                key={`source-${source}`}
                label={source}
                onRemove={() => removeSource(source)}
                className="bg-neutral-900 text-white"
                textClassName="text-white"
              />
            ))}
            {selectedScopes.map((scopeKey) => {
              const scope = scopeLookup.get(scopeKey);
              return (
                <SearchScopeBadge
                  key={`scope-${scopeKey}`}
                  label={scope?.label ?? scopeKey}
                  scopeType={scope?.type}
                  onRemove={() => removeScope(scopeKey)}
                />
              );
            })}
            {selectedColors.map((color) => {
              const colorHex = mapColorToHex(color);
              const textClass = isDarkColor(colorHex) ? "text-white" : "text-black";
              return (
                <SearchBadge
                  key={`color-${color}`}
                  label={color}
                  onRemove={() => removeColor(color)}
                  className={cn("gap-2", textClass)}
                  textClassName={textClass}
                  style={{ backgroundColor: colorHex }}
                />
              );
            })}
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={(event) => setQueryValue(event.target.value)}
              onKeyDown={handleInputKeyDown}
              placeholder={
                selectedSources.length || selectedColors.length || selectedScopes.length
                  ? ""
                  : "Search highlights"
              }
              className="min-w-[140px] flex-1 border-none bg-transparent text-[16px] text-black placeholder:text-neutral-500 focus:outline-none focus:placeholder:text-neutral-500/40"
            />
            {!mentionMatch ? (
              <div className="ml-auto flex shrink-0 items-center gap-3 text-neutral-500">
                <span className="inline-flex items-center gap-1 rounded border border-neutral-200 px-2 py-1 text-[11px] font-medium leading-none">
                  <CornerDownLeft className="h-3.5 w-3.5" />
                  Enter
                </span>
                {hasSearchSignal ? (
                  <span className="text-[12px] font-medium leading-[16px]">
                    {countLabel}
                  </span>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto">
          {mentionMatch ? (
            <div className="rounded-md border border-neutral-200 bg-white p-2 shadow-[0px_4px_6px_-1px_rgba(0,0,0,0.1),0px_2px_4px_-2px_rgba(0,0,0,0.1)]">
              <div className="flex flex-col gap-1">
                {suggestions.length === 0 ? (
                  <p className="px-2 py-3 text-sm text-neutral-500">Sin resultados.</p>
                ) : (
                  suggestions.map((suggestion, index) => (
                    <button
                      key={`${suggestion.type}-${suggestion.value}`}
                      type="button"
                      className="text-left"
                      onMouseDown={(event) => event.preventDefault()}
                      onMouseEnter={() => setActiveSuggestionIndex(index)}
                      onClick={() => handleSelectSuggestion(suggestion)}
                    >
                      <SearchItem
                        label={suggestion.label}
                        active={index === activeSuggestionIndex}
                        icon={
                          suggestion.type === "scope"
                            ? suggestion.scopeType === "file"
                              ? "file"
                              : "folder"
                            : suggestion.type === "source"
                              ? "file"
                              : "none"
                        }
                        prefix={
                          suggestion.type === "color" ? (
                            <span
                              className="h-3 w-3 rounded-full"
                              style={{ backgroundColor: suggestion.colorHex }}
                            />
                          ) : undefined
                        }
                      />
                    </button>
                  ))
                )}
              </div>
            </div>
          ) : (
            <div className="flex flex-col gap-4">
              {isLoading && (
                <p className="text-sm text-neutral-500">
                  {searchMode === "all" ? "Buscando en el contenido..." : "Buscando highlights..."}
                </p>
              )}
              {displayedError && <p className="text-sm text-red-500">{displayedError}</p>}
              {!isLoading && !displayedError && !hasSearchSignal && (
                <p className="text-sm text-neutral-500">Empieza a escribir para buscar.</p>
              )}
              {!isLoading && !displayedError && hasSearchSignal && searchMode === "highlights" && groups.length === 0 && (
                <p className="text-sm text-neutral-500">Sin resultados.</p>
              )}
              {!isLoading && !displayedError && hasSearchSignal && searchMode === "all" && unifiedGroups.length === 0 && (
                <p className="text-sm text-neutral-500">Sin resultados.</p>
              )}
              {searchMode === "all" ? (
                <UnifiedSearchResultsList
                  groups={Array.isArray(unifiedGroups) ? unifiedGroups : []}
                  activeIndex={activeResultIndex}
                  query={query}
                  onSelectResult={onSelectResult}
                  onRegisterItem={registerResultRef}
                />
              ) : (
                <SearchResultsList
                  groups={Array.isArray(groups) ? groups : []}
                  activeIndex={activeResultIndex}
                  query={query}
                  onSelectResult={onSelectResult}
                  onRegisterItem={registerResultRef}
                />
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
};

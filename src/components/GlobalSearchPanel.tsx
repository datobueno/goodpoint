import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { FileText, FolderClosed, Search, X } from "lucide-react";

import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { mapColorToHex } from "@/lib/colorMap";
import {
  fetchSearchScopes,
  searchHighlights,
  searchSemanticV2,
  type SemanticSearchResult,
  type SemanticSearchV2Response,
} from "@/lib/api";

import {
  SearchResultsList,
  type SearchGroup,
} from "./HighlightsSearchResults";
import type { SearchScopeData, SearchScopeOption } from "./HighlightsSearchPanel";

type GlobalSearchPanelProps = {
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
  onSelectSemanticResult?: (result: SemanticSearchResult) => void;
  searchMode?: "highlights" | "all";
  onSearchModeChange?: (mode: "highlights" | "all") => void;
  floatingPane?: boolean;
  onExpandedChange?: (expanded: boolean) => void;
};

type Suggestion = {
  type: "scope" | "source" | "color";
  label: string;
  value: string;
  scopeType?: "folder" | "file";
  colorHex?: string;
};

const SEARCH_CACHE_TTL_MS = 5 * 60 * 1000;
const SOFT_MIN_QUERY_WORDS = 3;
const RECOMMENDED_MIN_QUERY_WORDS = 5;
const SOFT_MAX_QUERY_WORDS = 30;
const HARD_MAX_QUERY_WORDS = 60;

const highlightsResultsCache = new Map<string, { timestamp: number; groups: SearchGroup[] }>();
const semanticResultsCache = new Map<
  string,
  { timestamp: number; response: SemanticSearchV2Response }
>();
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
    .map((part) => (Array.isArray(part) ? [...part].sort().join("|") : part))
    .join("::");

const normalizeText = (value: string) => value.trim().toLowerCase();

const SearchTag = ({
  label,
  onRemove,
  variant = "dark",
  colorHex,
}: {
  label: string;
  onRemove: () => void;
  variant?: "dark" | "light" | "color";
  colorHex?: string;
}) => {
  const tagClassName =
    variant === "dark"
      ? "border-transparent bg-[#171717] text-[#fafafa] hover:bg-[#171717]"
      : variant === "color"
        ? "border-transparent text-black hover:opacity-100"
        : "border-transparent bg-[#f5f5f5] text-[#171717] hover:bg-[#f5f5f5]";

  return (
    <Badge
      className={cn(
        "h-8 max-w-[164px] rounded-[4px] px-2 py-0 text-[14px] font-semibold leading-4 shadow-none",
        tagClassName
      )}
      style={variant === "color" && colorHex ? { backgroundColor: colorHex } : undefined}
    >
      <span className="truncate">{label}</span>
      <button
        type="button"
        className="ml-1 inline-flex h-4 w-4 items-center justify-center"
        onClick={onRemove}
        aria-label={`Remove ${label}`}
      >
        <X className="h-4 w-4" />
      </button>
    </Badge>
  );
};

const SearchSuggestionRow = ({
  suggestion,
  active,
  onSelect,
}: {
  suggestion: Suggestion;
  active: boolean;
  onSelect: () => void;
}) => (
  <button
    type="button"
    className={cn(
      "flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm text-[#171717] transition-colors",
      active ? "bg-[#f5f5f5]" : "hover:bg-[#fafafa]"
    )}
    onMouseDown={(event) => event.preventDefault()}
    onClick={onSelect}
  >
    {suggestion.type === "scope" ? (
      suggestion.scopeType === "file" ? (
        <FileText className="h-4 w-4 shrink-0 text-[#171717]" />
      ) : (
        <FolderClosed className="h-4 w-4 shrink-0 text-[#171717]" />
      )
    ) : suggestion.type === "source" ? (
      <FileText className="h-4 w-4 shrink-0 text-[#171717]" />
    ) : (
      <span
        className="h-3 w-3 shrink-0 rounded-full border border-black/10"
        style={{ backgroundColor: suggestion.colorHex }}
      />
    )}
    <span className="min-w-0 truncate">{suggestion.label}</span>
  </button>
);

const escapeRegExp = (value: string) => value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

const renderSemanticText = (text: string, query: string) => {
  const normalizedQuery = query.trim();
  const terms = normalizedQuery
    .split(/\s+/)
    .map((part) => part.trim())
    .filter((part) => part.length >= 3);

  if (terms.length === 0) return text;

  const matcher = new RegExp(`(${terms.map(escapeRegExp).join("|")})`, "gi");
  const parts = text.split(matcher);

  return parts.map((part, index) => {
    if (!part) return null;
    const isMatch = terms.some((term) => part.toLowerCase() === term.toLowerCase());
    if (!isMatch) {
      return <React.Fragment key={`semantic-${index}`}>{part}</React.Fragment>;
    }

    return (
      <span
        key={`semantic-${index}`}
        className="decoration-[rgba(0,0,0,0.65)] underline decoration-[1.5px] underline-offset-[3px]"
      >
        {part}
      </span>
    );
  });
};

const SemanticMatchCard = ({
  item,
  query,
  active,
  onSelect,
  registerResultRef,
}: {
  item: SemanticSearchResult;
  query: string;
  active: boolean;
  onSelect: () => void;
  registerResultRef?: (node: HTMLElement | null) => void;
}) => {
  const primaryExcerpt = item.excerpts[0];
  const pageLabel = typeof item.location?.page === "number" ? `p. ${item.location.page}` : null;
  const sectionLabel =
    typeof item.location?.section === "string" ? item.location.section.trim() : "";

  return (
    <article
      ref={registerResultRef}
      className={cn(
        "cursor-pointer border-b border-[#ebebeb] px-2 py-4 transition-colors last:border-b-0 hover:bg-[#fafafa]",
        active && "bg-[#fafafa]"
      )}
      onClick={onSelect}
    >
      <div className="flex flex-col gap-3">
        <header className="flex items-center gap-3 text-[12px] font-medium leading-4 text-black">
          <p className="min-w-0 flex-1 truncate" style={{ fontFamily: "IBM Plex Sans" }}>
            {item.source_title || "Source"}
          </p>
          {pageLabel ? (
            <span className="shrink-0 text-[#737373]" style={{ fontFamily: "IBM Plex Sans" }}>
              {pageLabel}
            </span>
          ) : null}
        </header>
        {sectionLabel ? (
          <p
            className="line-clamp-1 text-[12px] leading-4 text-[#737373]"
            style={{ fontFamily: "IBM Plex Sans" }}
          >
            {sectionLabel}
          </p>
        ) : null}
        <p
          className="text-[16px] leading-6 text-black"
          style={{ fontFamily: "\"Playfair Display\", serif" }}
        >
          {renderSemanticText(primaryExcerpt?.excerpt_text || "", query)}
        </p>
      </div>
    </article>
  );
};

const SemanticProgressState = ({
  message,
  details = [],
}: {
  message: string;
  details?: string[];
}) => (
  <div className="flex flex-col gap-2 px-2 py-3">
    <p className="text-sm text-[#737373]">{message}</p>
    {details.length > 0 ? (
      <div className="flex flex-col gap-1">
        {details.map((detail) => (
          <p key={detail} className="text-xs text-[#8a8a8a]">
            {detail}
          </p>
        ))}
      </div>
    ) : null}
  </div>
);

const SemanticSourcePlaceholderCard = ({
  sourceTitle,
}: {
  sourceTitle: string;
}) => (
  <article className="border-b border-[#ebebeb] px-2 py-4 last:border-b-0">
    <div className="flex flex-col gap-3">
      <header className="flex items-center gap-3 text-[12px] font-medium leading-4 text-black">
        <p className="min-w-0 flex-1 truncate" style={{ fontFamily: "IBM Plex Sans" }}>
          {sourceTitle || "Source"}
        </p>
      </header>
      <div className="flex flex-col gap-2">
        <Skeleton className="h-4 w-[92%] rounded-[4px] bg-black/5" />
        <Skeleton className="h-4 w-[84%] rounded-[4px] bg-black/5" />
        <Skeleton className="h-4 w-[66%] rounded-[4px] bg-black/5" />
      </div>
    </div>
  </article>
);

const clampProgress = (value: number) => Math.max(0, Math.min(100, value));

const SemanticProgressBar = ({
  value,
}: {
  value: number;
}) => (
  <div className="h-[3px] w-full bg-[#f1f1f1]">
    <div
      className="h-full bg-[#171717] transition-[width] duration-500 ease-out"
      style={{ width: `${clampProgress(value)}%` }}
    />
  </div>
);

const getQueryWordCount = (value: string) =>
  value
    .trim()
    .split(/\s+/)
    .map((part) => part.trim())
    .filter(Boolean).length;

export const GlobalSearchPanel: React.FC<GlobalSearchPanelProps> = ({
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
  onSelectSemanticResult,
  searchMode: searchModeProp,
  floatingPane = false,
  onExpandedChange,
}) => {
  const [groups, setGroups] = useState<SearchGroup[]>([]);
  const [semanticResults, setSemanticResults] = useState<SemanticSearchResult[]>([]);
  const [semanticResponse, setSemanticResponse] = useState<SemanticSearchV2Response | null>(null);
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
  const [knownScopeOptions, setKnownScopeOptions] = useState<SearchScopeOption[]>(scopeOptions);
  const [scopeError, setScopeError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeSuggestionIndex, setActiveSuggestionIndex] = useState(-1);
  const [activeResultIndex, setActiveResultIndex] = useState(-1);
  const [searchRequestVersion, setSearchRequestVersion] = useState(0);
  const [isInputFocused, setIsInputFocused] = useState(false);
  const [semanticRequestStartedAt, setSemanticRequestStartedAt] = useState<number | null>(null);
  const [semanticRequestNow, setSemanticRequestNow] = useState<number>(() => Date.now());

  const inputRef = useRef<HTMLInputElement | null>(null);
  const resultRefs = useRef<Map<number, HTMLElement>>(new Map());
  const immediateSearchRef = useRef(false);

  const registerResultRef = useCallback((index: number, node: HTMLElement | null) => {
    if (node) {
      resultRefs.current.set(index, node);
      return;
    }
    resultRefs.current.delete(index);
  }, []);

  const isQueryControlled = queryProp !== undefined && !!onQueryChange;
  const isSourcesControlled = selectedSourcesProp !== undefined && !!onSelectedSourcesChange;
  const isColorsControlled = selectedColorsProp !== undefined && !!onSelectedColorsChange;
  const isScopesControlled = selectedScopesProp !== undefined && !!onSelectedScopesChange;

  const query = isQueryControlled ? queryProp ?? "" : localQuery;
  const selectedSources = isSourcesControlled ? selectedSourcesProp ?? [] : localSelectedSources;
  const selectedColors = isColorsControlled ? selectedColorsProp ?? [] : localSelectedColors;
  const selectedScopes = isScopesControlled ? selectedScopesProp ?? [] : localSelectedScopes;

  const hasVisibleFilters = selectedSources.length > 0 || selectedColors.length > 0;
  const hasActiveFilters = hasVisibleFilters || selectedScopes.length > 0;
  const hasTypedQuery = query.trim().length > 0;
  const hasSearchSignal = hasTypedQuery || hasActiveFilters;

  const setQueryValue = (value: string) => {
    if (isQueryControlled) {
      onQueryChange?.(value);
      return;
    }
    setLocalQuery(value);
  };

  const updateSelectedSources = (updater: (prev: string[]) => string[]) => {
    const next = updater(selectedSources);
    if (isSourcesControlled) {
      onSelectedSourcesChange?.(next);
      return;
    }
    setLocalSelectedSources(next);
  };

  const updateSelectedColors = (updater: (prev: string[]) => string[]) => {
    const next = updater(selectedColors);
    if (isColorsControlled) {
      onSelectedColorsChange?.(next);
      return;
    }
    setLocalSelectedColors(next);
  };

  const updateSelectedScopes = (updater: (prev: string[]) => string[]) => {
    const next = updater(selectedScopes);
    setScopeError(null);
    if (isScopesControlled) {
      onSelectedScopesChange?.(next);
      return;
    }
    setLocalSelectedScopes(next);
  };

  const triggerSearch = useCallback((immediate = false) => {
    immediateSearchRef.current = immediate;
    setSearchRequestVersion((previous) => previous + 1);
  }, []);

  const requestedSearchMode = searchModeProp ?? "all";
  const effectiveSearchMode: "highlights" | "all" =
    selectedSources.length > 0 || selectedColors.length > 0
      ? "highlights"
      : requestedSearchMode;

  const normalizedBase = apiBase ? apiBase.replace(/\/$/, "") : "";
  const mentionMatch = query.match(/(?:^|\s)@([\w\-.]*)$/);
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
    () =>
      buildCacheKey([
        normalizedBase,
        mentionQuery.trim(),
        effectiveSearchMode === "all" ? "folder" : "folder,file",
        "30",
      ]),
    [effectiveSearchMode, mentionQuery, normalizedBase]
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

    // Debounce the API call to prevent excessive requests while typing
    const debounceTimer = setTimeout(() => {
      const controller = new AbortController();

      fetchSearchScopes({
        query: mentionQuery,
        types: effectiveSearchMode === "all" ? ["folder"] : ["folder", "file"],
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
            cachedScopes.forEach((scope) => next.set(scope.key, scope));
            return Array.from(next.values());
          });
        })
        .catch((err) => {
          if (err instanceof Error && err.name === "AbortError") return;
          setScopeError("No se pudieron cargar las opciones de carpeta/archivo.");
        });

      return () => controller.abort();
    }, 300); // 300ms debounce time

    // Cleanup function to clear the timer if the effect runs again before the timeout
    return () => clearTimeout(debounceTimer);
  }, [effectiveSearchMode, mentionMatch, mentionQuery, normalizedBase, scopeSuggestionsCacheKey]);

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
        normalizedLabel.includes(normalizedMention) || normalizedKey.includes(normalizedMention)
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
      (source) => source && typeof source === "string" && !selectedSourceKeys.has(normalizeText(source))
    );
    if (!normalizedMention) return list;
    return list.filter((source) => normalizeText(source).includes(normalizedMention));
  }, [normalizedMention, selectedSourceKeys, sourceOptions]);

  const suggestions = useMemo<Suggestion[]>(() => {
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
    if (effectiveSearchMode !== "all") {
      sourceSuggestions.forEach((source) => {
        items.push({
          type: "source",
          label: source,
          value: source,
        });
      });
      colorSuggestions.forEach((color) => {
        items.push({
          type: "color",
          label: color,
          value: color,
          colorHex: mapColorToHex(color),
        });
      });
    }
    return items;
  }, [colorSuggestions, effectiveSearchMode, mentionMatch, scopeSuggestions, sourceSuggestions]);

  useEffect(() => {
    if (!mentionMatch || suggestions.length === 0) {
      setActiveSuggestionIndex(-1);
      return;
    }
    setActiveSuggestionIndex((previous) =>
      previous < 0 || previous >= suggestions.length ? 0 : previous
    );
  }, [mentionMatch, suggestions]);

  const currentResults = useMemo(() => {
    if (effectiveSearchMode === "all") {
      return semanticResults;
    }

    return groups.reduce<Array<{ id: string }>>((accumulator, group) => {
      if (Array.isArray(group.highlights)) {
        accumulator.push(...group.highlights);
      }
      return accumulator;
    }, []);
  }, [effectiveSearchMode, groups, semanticResults]);

  const resultsCount = currentResults.length;
  const queryWordCount = useMemo(() => getQueryWordCount(query), [query]);
  const canRunSemanticSearch = useMemo(
    () => queryWordCount >= SOFT_MIN_QUERY_WORDS && queryWordCount <= HARD_MAX_QUERY_WORDS,
    [queryWordCount]
  );
  const semanticGuidance = useMemo(() => {
    if (!hasTypedQuery) {
      return 'Describe lo que buscas en una frase breve. Ejemplo: "workers losing agency under algorithmic control".';
    }
    if (queryWordCount < SOFT_MIN_QUERY_WORDS) {
      return "Query muy corta. Intenta incluir sujeto + relacion + concepto.";
    }
    if (queryWordCount < RECOMMENDED_MIN_QUERY_WORDS) {
      return "Vas bien. Si añades un poco de contexto, la búsqueda suele mejorar.";
    }
    if (queryWordCount > SOFT_MAX_QUERY_WORDS) {
      if (queryWordCount > HARD_MAX_QUERY_WORDS) {
        return "Query demasiado larga. Resume la idea principal en una frase mas corta.";
      }
      return "Query larga. Intenta resumir la idea central para mejorar el matching.";
    }
    return null;
  }, [hasTypedQuery, queryWordCount]);

  const semanticPhase = semanticResponse?.phase ?? null;
  const semanticMatchedSources = semanticResponse?.matched_sources ?? [];
  const semanticSummaryStatus = semanticResponse?.summary_status ?? null;
  const semanticExpansionStatus = semanticResponse?.expansion_status ?? null;
  const semanticExpansionJob = semanticResponse?.expansion_job ?? semanticExpansionStatus?.expand_job ?? null;
  const semanticMatchedSourceCount =
    semanticResponse?.matched_source_count ?? semanticMatchedSources.length;
  const semanticExcerptCount = semanticResponse?.excerpt_count ?? semanticResults.length;
  const semanticSourcesCompleted =
    semanticResponse?.sources_completed ??
    semanticExpansionJob?.processed_sources ??
    semanticExpansionStatus?.ready_source_count ??
    0;
  const semanticCurrentSourceHash =
    typeof semanticResponse?.current_source_hash === "string"
      ? semanticResponse.current_source_hash.trim()
      : typeof semanticExpansionJob?.current_source_hash === "string"
        ? semanticExpansionJob.current_source_hash.trim()
        : "";
  const semanticCurrentSourceTitle = useMemo(() => {
    const explicitTitle =
      typeof semanticResponse?.current_source_title === "string"
        ? semanticResponse.current_source_title.trim()
        : "";
    if (explicitTitle) return explicitTitle;
    if (!semanticCurrentSourceHash) return null;
    const matchedSource = semanticMatchedSources.find(
      (source) => source.source_hash.trim() === semanticCurrentSourceHash
    );
    if (matchedSource?.source_title) return matchedSource.source_title;
    const expandedSource = semanticExpansionStatus?.sources.find(
      (source) => source.source_hash.trim() === semanticCurrentSourceHash
    );
    return expandedSource?.source_title ?? null;
  }, [
    semanticCurrentSourceHash,
    semanticExpansionStatus?.sources,
    semanticMatchedSources,
    semanticResponse?.current_source_title,
  ]);
  const semanticMatchCountLabel = useMemo(() => {
    if (semanticMatchedSourceCount <= 0) return null;
    return `${semanticMatchedSourceCount} fuente${semanticMatchedSourceCount === 1 ? "" : "s"} con coincidencias`;
  }, [semanticMatchedSourceCount]);
  const semanticBlockingElapsedMs =
    isLoading && !semanticResponse && semanticRequestStartedAt
      ? Math.max(0, semanticRequestNow - semanticRequestStartedAt)
      : 0;
  const semanticBlockingElapsedLabel =
    semanticBlockingElapsedMs > 0
      ? `${(semanticBlockingElapsedMs / 1000).toFixed(1)}s`
      : null;
  const semanticProgressDetails = useMemo(() => {
    if (effectiveSearchMode !== "all") return [];
    if (isLoading && !semanticResponse) {
      return semanticBlockingElapsedLabel
        ? [`Tiempo esperando la primera respuesta: ${semanticBlockingElapsedLabel}`]
        : [];
    }
    if (semanticPhase === "summary_ingest") {
      return [
        `Summaries listos: ${semanticSummaryStatus?.ready_source_count ?? 0}/${Math.max(semanticSummaryStatus?.source_count ?? 0, 1)}`,
      ];
    }
    if (semanticPhase === "source_expansion") {
      const details: string[] = [
        `Fuentes relevantes encontradas: ${semanticMatchedSourceCount}`,
        `Fuentes procesadas: ${semanticSourcesCompleted}/${Math.max(semanticMatchedSourceCount, 1)}`,
        `Excerpts encontrados: ${semanticExcerptCount}`,
      ];
      if (semanticCurrentSourceTitle) {
        details.splice(1, 0, `Fuente en proceso: ${semanticCurrentSourceTitle}`);
      }
      return details;
    }
    if (semanticPhase === "completed") {
      return [
        `Fuentes relevantes encontradas: ${semanticMatchedSourceCount}`,
        `Excerpts encontrados: ${semanticExcerptCount}`,
      ];
    }
    return [];
  }, [
    effectiveSearchMode,
    isLoading,
    semanticBlockingElapsedLabel,
    semanticCurrentSourceTitle,
    semanticExcerptCount,
    semanticMatchedSourceCount,
    semanticPhase,
    semanticResponse,
    semanticSourcesCompleted,
    semanticSummaryStatus?.ready_source_count,
    semanticSummaryStatus?.source_count,
  ]);

  const semanticProgressMessage = useMemo(() => {
    if (effectiveSearchMode !== "all") return null;
    if (semanticPhase === "summary_ingest") {
      return "Construyendo summaries pendientes.";
    }
    if (semanticPhase === "source_expansion") {
      return semanticExcerptCount > 0
        ? "Extrayendo y acumulando excerpts."
        : "Buscando y preparando fuentes relevantes.";
    }
    if (isLoading && !semanticResponse) {
      return "Esperando la primera respuesta del backend.";
    }
    return null;
  }, [
    effectiveSearchMode,
    isLoading,
    semanticExcerptCount,
    semanticPhase,
    semanticResponse,
  ]);
  const semanticProgressValue = useMemo(() => {
    if (effectiveSearchMode !== "all") return null;
    if (semanticPhase === "summary_ingest") {
      const ready = semanticSummaryStatus?.ready_source_count ?? 0;
      const total = Math.max(semanticSummaryStatus?.source_count ?? 0, 1);
      return clampProgress(10 + (ready / total) * 30);
    }
    if (semanticPhase === "source_expansion") {
      const processed =
        semanticExpansionJob?.processed_sources ??
        semanticExpansionStatus?.ready_source_count ??
        0;
      const total = Math.max(
        semanticExpansionJob?.requested_source_count ??
          semanticExpansionStatus?.source_count ??
          semanticMatchedSourceCount,
        1
      );
      const baseProgress = semanticExcerptCount > 0 ? 72 : 45;
      const range = semanticExcerptCount > 0 ? 23 : 35;
      return clampProgress(baseProgress + (processed / total) * range);
    }
    if (isLoading && !semanticResponse) {
      return 8;
    }
    if (semanticPhase === "completed") return 100;
    return null;
  }, [
    effectiveSearchMode,
    isLoading,
    semanticExcerptCount,
    semanticExpansionJob?.processed_sources,
    semanticExpansionJob?.requested_source_count,
    semanticExpansionStatus?.ready_source_count,
    semanticExpansionStatus?.source_count,
    semanticMatchedSourceCount,
    semanticPhase,
    semanticResponse,
    semanticSummaryStatus?.ready_source_count,
    semanticSummaryStatus?.source_count,
  ]);
  const semanticHasPendingWork =
    semanticPhase === "summary_ingest" || semanticPhase === "source_expansion";
  const showSemanticProgressBar =
    effectiveSearchMode === "all" &&
    hasTypedQuery &&
    canRunSemanticSearch &&
    semanticProgressValue !== null &&
    (isLoading || semanticHasPendingWork || semanticPhase === "completed");
  const shouldShowBlockingLoader =
    isLoading &&
    (effectiveSearchMode !== "all" || (!semanticResponse && semanticResults.length === 0));

  useEffect(() => {
    if (mentionMatch) {
      setActiveResultIndex(-1);
      return;
    }
    if (resultsCount === 0) {
      setActiveResultIndex(-1);
      return;
    }
    setActiveResultIndex((previous) => (previous < 0 || previous >= resultsCount ? 0 : previous));
  }, [mentionMatch, resultsCount]);

  useEffect(() => {
    if (activeResultIndex < 0) return;
    const target = resultRefs.current.get(activeResultIndex);
    target?.scrollIntoView({ block: "start", behavior: "smooth" });
  }, [activeResultIndex]);

  useEffect(() => {
    if (effectiveSearchMode !== "all") {
      setSemanticResponse(null);
      setSemanticRequestStartedAt(null);
      return;
    }
  }, [effectiveSearchMode]);

  useEffect(() => {
    if (!(isLoading && !semanticResponse && effectiveSearchMode === "all")) {
      return;
    }
    const intervalId = window.setInterval(() => {
      setSemanticRequestNow(Date.now());
    }, 200);
    return () => window.clearInterval(intervalId);
  }, [effectiveSearchMode, isLoading, semanticResponse]);

  useEffect(() => {
    if (effectiveSearchMode !== "highlights") {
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
    const delayMs = immediateSearchRef.current ? 0 : 250;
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
          setError(err instanceof Error ? err.message : "No se pudo cargar la búsqueda.");
          setGroups([]);
        })
        .finally(() => setIsLoading(false));
    }, delayMs);

    return () => {
      window.clearTimeout(handle);
      controller.abort();
    };
  }, [
    effectiveSearchMode,
    hasSearchSignal,
    highlightsCacheKey,
    mentionMatch,
    normalizedBase,
    query,
    searchRequestVersion,
    selectedColors,
    selectedScopes,
    selectedSources,
  ]);

  useEffect(() => {
    if (effectiveSearchMode !== "all") {
      setSemanticResults([]);
      setSemanticResponse(null);
      setSemanticRequestStartedAt(null);
      return;
    }
    if (mentionMatch) {
      setSemanticResults([]);
      setSemanticResponse(null);
      setSemanticRequestStartedAt(null);
      return;
    }
    if (!hasTypedQuery) {
      setIsLoading(false);
      setError(null);
      setSemanticResults([]);
      setSemanticResponse(null);
      setSemanticRequestStartedAt(null);
      return;
    }
    if (!canRunSemanticSearch) {
      setIsLoading(false);
      setError(null);
      setSemanticResults([]);
      setSemanticResponse(null);
      setSemanticRequestStartedAt(null);
      return;
    }
    const cached = readFreshCache(semanticResultsCache, unifiedCacheKey);
    if (cached?.response) {
      setError(null);
      setSemanticResponse(cached.response);
      setSemanticResults(Array.isArray(cached.response.results) ? cached.response.results : []);
      if (cached.response.phase === "completed" || cached.response.phase === "no_matches") {
        setIsLoading(false);
        return;
      }
    }

    const controller = new AbortController();
    const delayMs = immediateSearchRef.current ? 0 : 250;
    immediateSearchRef.current = false;

    const handle = window.setTimeout(async () => {
      try {
        setSemanticRequestStartedAt(Date.now());
        setSemanticRequestNow(Date.now());
        setIsLoading(true);
        setError(null);
        const response = await searchSemanticV2({
          query: query.trim(),
          topK: 20,
          scopeKeys: selectedScopes,
          sourceTopK: 5,
          apiBase: normalizedBase,
          signal: controller.signal,
        });
        const nextResults = Array.isArray(response?.results) ? response.results : [];
        setSemanticResponse(response);
        setSemanticResults(nextResults);
        writeCache(semanticResultsCache, unifiedCacheKey, {
          response,
        });
      } catch (err) {
        if ((err as { name?: string })?.name === "AbortError") return;
        setError(err instanceof Error ? err.message : "No se pudo cargar la búsqueda.");
        setSemanticResults([]);
        setSemanticResponse(null);
      } finally {
        setSemanticRequestStartedAt(null);
        setIsLoading(false);
      }
    }, delayMs);

    return () => {
      window.clearTimeout(handle);
      controller.abort();
    };
  }, [
    effectiveSearchMode,
    canRunSemanticSearch,
    hasTypedQuery,
    mentionMatch,
    normalizedBase,
    query,
    searchRequestVersion,
    selectedScopes,
    unifiedCacheKey,
  ]);

  useEffect(() => {
    if (effectiveSearchMode !== "all") return;
    if (!(semanticPhase === "summary_ingest" || semanticPhase === "source_expansion")) return;
    const delayMs = semanticPhase === "source_expansion" ? 1000 : 1500;
    const timeoutId = window.setTimeout(() => {
      triggerSearch(true);
    }, delayMs);
    return () => window.clearTimeout(timeoutId);
  }, [effectiveSearchMode, semanticPhase, triggerSearch]);

  useEffect(() => {
    if (!autoFocus) return;
    inputRef.current?.focus();
    setIsInputFocused(true);
  }, [autoFocus]);

  const handleSelectSuggestion = (suggestion: Suggestion) => {
    if (suggestion.type === "scope") {
      updateSelectedScopes((previous) =>
        previous.some((item) => item.trim().toLowerCase() === suggestion.value.trim().toLowerCase())
          ? previous
          : [...previous, suggestion.value]
      );
    } else if (suggestion.type === "source") {
      updateSelectedSources((previous) =>
        previous.some((item) => normalizeText(item) === normalizeText(suggestion.value))
          ? previous
          : [...previous, suggestion.value]
      );
    } else {
      updateSelectedColors((previous) =>
        previous.some((item) => normalizeText(item) === normalizeText(suggestion.value))
          ? previous
          : [...previous, suggestion.value]
      );
    }
    setQueryValue(query.replace(/(?:^|\s)@[\w\-.]*$/, "").trim());
    setActiveSuggestionIndex(-1);
    inputRef.current?.focus();
  };

  const removeLastBadge = () => {
    if (selectedColors.length > 0) {
      updateSelectedColors((previous) => previous.slice(0, -1));
      return;
    }
    if (selectedScopes.length > 0) {
      updateSelectedScopes((previous) => previous.slice(0, -1));
      return;
    }
    if (selectedSources.length > 0) {
      updateSelectedSources((previous) => previous.slice(0, -1));
    }
  };

  const handleSelectSemanticResult = useCallback(
    (item: SemanticSearchResult) => {
      onSelectSemanticResult?.(item);
    },
    [onSelectSemanticResult]
  );

  const handleSubmit = () => {
    if (!hasTypedQuery) return;
    triggerSearch(true);
  };

  const handleInputKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (mentionMatch) {
      if (suggestions.length === 0) return;
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setActiveSuggestionIndex((previous) =>
          previous < 0 ? 0 : (previous + 1) % suggestions.length
        );
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        setActiveSuggestionIndex((previous) =>
          previous <= 0 ? suggestions.length - 1 : previous - 1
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
      if (hasActiveFilters) {
        event.preventDefault();
        removeLastBadge();
      }
      return;
    }

    if (event.key === "Enter") {
      event.preventDefault();
      if (resultsCount > 0 && activeResultIndex >= 0) {
        if (effectiveSearchMode === "highlights") {
          const current = currentResults[activeResultIndex] as { id?: string } | undefined;
          if (current?.id && onSelectResult) {
            onSelectResult(current.id);
            return;
          }
        }
        if (effectiveSearchMode === "all") {
          const current = semanticResults[activeResultIndex];
          if (current) {
            handleSelectSemanticResult(current);
            return;
          }
          return;
        }
      }
      handleSubmit();
      return;
    }

    if (resultsCount === 0) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveResultIndex((previous) => (previous < 0 ? 0 : (previous + 1) % resultsCount));
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveResultIndex((previous) =>
        previous <= 0 ? resultsCount - 1 : previous - 1
      );
    }
  };

  const removeSource = (value: string) => {
    updateSelectedSources((previous) =>
      previous.filter((item) => normalizeText(item) !== normalizeText(value))
    );
  };

  const removeColor = (value: string) => {
    updateSelectedColors((previous) =>
      previous.filter((item) => normalizeText(item) !== normalizeText(value))
    );
  };

  const removeScope = (value: string) => {
    updateSelectedScopes((previous) =>
      previous.filter((item) => item.trim().toLowerCase() !== value.trim().toLowerCase())
    );
  };

  const displayedError = error ?? scopeError;
  const showPane = mentionMatch !== null || hasTypedQuery || hasActiveFilters;
  const isExpanded = showPane || isInputFocused;
  const semanticItems = semanticResults;

  useEffect(() => {
    onExpandedChange?.(isExpanded);
  }, [isExpanded, onExpandedChange]);

  const renderPaneContent = () => {
    if (mentionMatch) {
      return (
        <div className="flex flex-col gap-1">
          {suggestions.length === 0 ? (
            <p className="px-3 py-2 text-sm text-[#737373]">Sin resultados.</p>
          ) : (
            suggestions.map((suggestion, index) => (
              <SearchSuggestionRow
                key={`${suggestion.type}-${suggestion.value}`}
                suggestion={suggestion}
                active={index === activeSuggestionIndex}
                onSelect={() => handleSelectSuggestion(suggestion)}
              />
            ))
          )}
        </div>
      );
    }

    if (shouldShowBlockingLoader) {
      return (
        effectiveSearchMode === "all" ? (
          <SemanticProgressState
            message={semanticProgressMessage ?? "Esperando la primera respuesta del backend."}
            details={semanticProgressDetails}
          />
        ) : (
          <p className="px-1 py-1 text-sm text-[#737373]">Buscando highlights...</p>
        )
      );
    }

    if (displayedError) {
      return <p className="px-1 py-1 text-sm text-red-500">{displayedError}</p>;
    }

    if (!hasSearchSignal) {
      return <p className="px-1 py-1 text-sm text-[#737373]">Empieza a escribir para buscar.</p>;
    }

    if (effectiveSearchMode === "all") {
      if (!canRunSemanticSearch) {
        return (
          <div className="flex flex-col gap-3 px-2 py-3">
            {semanticGuidance ? <p className="text-sm text-[#737373]">{semanticGuidance}</p> : null}
          </div>
        );
      }
      if (semanticPhase === "no_matches") {
        return (
          <div className="flex flex-col gap-3 px-2 py-3">
            {semanticGuidance ? (
              <p className="text-sm text-[#737373]">{semanticGuidance}</p>
            ) : null}
            <p className="text-sm text-[#737373]">No matches found.</p>
          </div>
        );
      }
      if (semanticItems.length === 0 && semanticHasPendingWork && semanticProgressMessage) {
        return (
          <div className="flex flex-col gap-3">
            {semanticGuidance ? (
              <p className="px-2 pt-3 text-sm text-[#737373]">{semanticGuidance}</p>
            ) : null}
            <SemanticProgressState
              message={semanticProgressMessage}
              details={semanticProgressDetails}
            />
            {semanticMatchedSources.length > 0 ? (
              <div className="flex flex-col">
                {semanticMatchCountLabel ? (
                  <p className="px-2 pb-1 text-sm text-[#171717]">{semanticMatchCountLabel}</p>
                ) : null}
                {semanticMatchedSources.map((source) => (
                  <SemanticSourcePlaceholderCard
                    key={source.source_hash}
                    sourceTitle={source.source_title}
                  />
                ))}
              </div>
            ) : null}
          </div>
        );
      }
      if (semanticItems.length === 0) {
        return (
          <div className="flex flex-col gap-3 px-2 py-3">
            {semanticGuidance ? (
              <p className="text-sm text-[#737373]">{semanticGuidance}</p>
            ) : null}
            <p className="text-sm text-[#737373]">Sin resultados.</p>
          </div>
        );
      }
      return (
        <div className="flex flex-col">
          {semanticGuidance ? (
            <p className="px-2 pb-1 pt-3 text-sm text-[#737373]">{semanticGuidance}</p>
          ) : null}
          {semanticMatchCountLabel ? (
            <p className="px-2 pb-1 text-sm text-[#171717]">{semanticMatchCountLabel}</p>
          ) : null}
          {semanticProgressMessage ? (
            <SemanticProgressState
              message={semanticProgressMessage}
              details={semanticProgressDetails}
            />
          ) : null}
          {semanticItems.map((item, index) => (
            <SemanticMatchCard
              key={item.result_id}
              item={item}
              query={query}
              active={index === activeResultIndex}
              onSelect={() => handleSelectSemanticResult(item)}
              registerResultRef={(node) => registerResultRef(index, node)}
            />
          ))}
        </div>
      );
    }

    if (groups.length === 0) {
      return <p className="px-1 py-1 text-sm text-[#737373]">Sin resultados.</p>;
    }

    return (
      <SearchResultsList
        groups={groups}
        activeIndex={activeResultIndex}
        query={query}
        onSelectResult={onSelectResult}
        onRegisterItem={registerResultRef}
      />
    );
  };

  return (
    <section
      className={cn(
        "flex flex-col items-center gap-1",
        floatingPane && "relative w-[568px]",
        className
      )}
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          inputRef.current?.focus();
        }
      }}
    >
      <div
        className={cn(
          "flex h-9 items-center gap-[10px] overflow-hidden rounded-md border border-[#e5e5e5] bg-white px-3 py-1 shadow-[0px_1px_2px_0px_rgba(0,0,0,0.10)] transition-[width] duration-[180ms] ease-in-out",
          isExpanded ? "w-[568px]" : "w-[328px]"
        )}
      >
        <div className="flex min-w-0 flex-1 items-center gap-[10px]">
          {selectedSources.map((source) => (
            <SearchTag
              key={`source-${source}`}
              label={source}
              onRemove={() => removeSource(source)}
              variant="dark"
            />
          ))}
          {selectedScopes.map((scopeKey) => {
            const scope = scopeLookup.get(scopeKey);
            return (
              <SearchTag
                key={`scope-${scopeKey}`}
                label={scope?.label ?? scopeKey}
                onRemove={() => removeScope(scopeKey)}
                variant={scope?.type === "file" ? "dark" : "light"}
              />
            );
          })}
          {selectedColors.map((color) => (
            <SearchTag
              key={`color-${color}`}
              label={color}
              onRemove={() => removeColor(color)}
              variant="color"
              colorHex={mapColorToHex(color)}
            />
          ))}
          <Input
            ref={inputRef}
            type="text"
            value={query}
            placeholder="Find"
            onChange={(event) => setQueryValue(event.target.value)}
            onFocus={() => setIsInputFocused(true)}
            onBlur={() => setIsInputFocused(false)}
            onKeyDown={handleInputKeyDown}
            className="h-auto min-w-[120px] flex-1 border-0 bg-transparent px-0 py-0 text-base leading-6 text-[#0a0a0a] shadow-none placeholder:text-[#737373] focus-visible:ring-0"
          />
        </div>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-4 w-4 shrink-0 rounded-none p-0 text-[#171717] hover:bg-transparent"
          onClick={handleSubmit}
          aria-label="Search"
        >
          <Search className="h-4 w-4" />
        </Button>
      </div>

      {showPane ? (
        <Card
          className={cn(
            "w-[568px] rounded-md border-[#e5e5e5] bg-white shadow-[0px_1px_2px_0px_rgba(0,0,0,0.10)]",
            floatingPane && "absolute left-0 top-10 z-40"
          )}
        >
          {showSemanticProgressBar ? (
            <div className="overflow-hidden rounded-t-md">
              <SemanticProgressBar value={semanticProgressValue ?? 0} />
            </div>
          ) : null}
          <CardContent className="h-[528px] overflow-y-auto p-3">
            {renderPaneContent()}
          </CardContent>
        </Card>
      ) : null}
    </section>
  );
};

export default GlobalSearchPanel;

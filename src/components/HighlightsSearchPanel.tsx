import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { FileText, X } from "lucide-react";
import { cn } from "../lib/utils";
import { mapColorToHex } from "../lib/colorMap";
import {
  SearchGroup,
  SearchHighlight,
  SearchResultsList
} from "./HighlightsSearchResults";

type HighlightsSearchPanelProps = {
  apiBase: string;
  sourceOptions: string[];
  colorOptions: string[];
  className?: string;
  autoFocus?: boolean;
  query?: string;
  selectedSources?: string[];
  selectedColors?: string[];
  onQueryChange?: (value: string) => void;
  onSelectedSourcesChange?: (values: string[]) => void;
  onSelectedColorsChange?: (values: string[]) => void;
  onSelectResult?: (highlightId: string) => void;
};

type Suggestion = {
  type: "source" | "color";
  label: string;
  value: string;
  colorHex?: string;
};

const normalizeText = (value: string) => value.trim().toLowerCase();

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
  showIcon = true,
  prefix
}: {
  label: string;
  active?: boolean;
  showIcon?: boolean;
  prefix?: React.ReactNode;
}) => (
  <div
    className={cn(
      "flex min-h-[40px] items-center gap-2 rounded-sm px-2 py-2 text-[16px] text-black transition-colors hover:bg-neutral-200",
      active && "bg-neutral-200"
    )}
  >
    {showIcon && (
      <FileText className="h-6 w-6 text-black" aria-hidden="true" />
    )}
    {prefix}
    <span className="flex-1 truncate">{label}</span>
  </div>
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
  onQueryChange,
  onSelectedSourcesChange,
  onSelectedColorsChange,
  onSelectResult
}) => {
  const [groups, setGroups] = useState<SearchGroup[]>([]);
  const [localQuery, setLocalQuery] = useState(queryProp ?? "");
  const [localSelectedSources, setLocalSelectedSources] = useState<string[]>(
    selectedSourcesProp ?? []
  );
  const [localSelectedColors, setLocalSelectedColors] = useState<string[]>(
    selectedColorsProp ?? []
  );
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeSuggestionIndex, setActiveSuggestionIndex] = useState(-1);
  const [activeResultIndex, setActiveResultIndex] = useState(-1);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const resultRefs = useRef<Map<number, HTMLDivElement>>(new Map());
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

  const query = isQueryControlled ? (queryProp ?? "") : localQuery;
  const selectedSources = isSourcesControlled ? (selectedSourcesProp ?? []) : localSelectedSources;
  const selectedColors = isColorsControlled ? (selectedColorsProp ?? []) : localSelectedColors;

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

  const colorSuggestions = useMemo(() => {
    const deduped = new Map<string, string>();
    colorOptions.forEach((color) => {
      // Guard: skip si color no es string válido
      if (!color || typeof color !== 'string') return;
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
      (source) => source && typeof source === 'string' && !selectedSourceKeys.has(normalizeText(source))
    );
    if (!normalizedMention) return list;
    return list.filter((source) => normalizeText(source).includes(normalizedMention));
  }, [normalizedMention, selectedSourceKeys, sourceOptions]);

  const suggestions: Suggestion[] = useMemo(() => {
    if (!mentionMatch) return [];
    const items: Suggestion[] = [];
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
  }, [colorSuggestions, mentionMatch, sourceSuggestions]);

  useEffect(() => {
    if (!mentionMatch || suggestions.length === 0) {
      setActiveSuggestionIndex(-1);
      return;
    }
    setActiveSuggestionIndex((prev) =>
      prev < 0 || prev >= suggestions.length ? 0 : prev
    );
  }, [mentionMatch, suggestions]);

  const flatResults = useMemo(
    () =>
      groups.reduce<SearchHighlight[]>((acc, group) => {
        if (Array.isArray(group.highlights)) {
          acc.push(...group.highlights);
        }
        return acc;
      }, []),
    [groups]
  );
  const resultsCount = flatResults.length;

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
    if (mentionMatch) {
      setIsLoading(false);
      return;
    }
    const controller = new AbortController();
    const handle = window.setTimeout(() => {
      const params = new URLSearchParams();
      const trimmedQuery = query.trim();
      if (trimmedQuery) params.set("q", trimmedQuery);
      if (selectedSources.length) params.set("sources", selectedSources.join(","));
      if (selectedColors.length) params.set("colors", selectedColors.join(","));
      params.set("group_by", "upload_date");
      params.set("limit", "100");
      const url = `${normalizedBase}/api/highlights/search?${params.toString()}`;
      setIsLoading(true);
      setError(null);
      fetch(url, { signal: controller.signal })
        .then(async (res) => {
          if (!res.ok) {
            throw new Error(`Request failed (${res.status})`);
          }
          return res.json();
        })
        .then((data) => {
          const grouped = Array.isArray(data?.grouped_results) ? data.grouped_results : [];
          setGroups(grouped);
        })
        .catch((err) => {
          if (err?.name === "AbortError") return;
          setError("No se pudo cargar la busqueda.");
          setGroups([]);
        })
        .finally(() => setIsLoading(false));
    }, 300);

    return () => {
      window.clearTimeout(handle);
      controller.abort();
    };
  }, [mentionMatch, normalizedBase, query, selectedColors, selectedSources]);

  useEffect(() => {
    if (!autoFocus) return;
    inputRef.current?.focus();
  }, [autoFocus]);

  const handleSelectSuggestion = (suggestion: Suggestion) => {
    if (suggestion.type === "source") {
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
      if (selectedSources.length > 0 || selectedColors.length > 0) {
        event.preventDefault();
        removeLastBadge();
      }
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
    if (event.key === "Enter") {
      if (!onSelectResult) return;
      event.preventDefault();
      const target = flatResults[activeResultIndex >= 0 ? activeResultIndex : 0];
      if (target?.id) {
        onSelectResult(target.id);
      }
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
                  style={{ backgroundColor: colorHex } as React.CSSProperties}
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
                selectedSources.length || selectedColors.length ? "" : "Search highlights"
              }
              className="min-w-[140px] flex-1 border-none bg-transparent text-[16px] text-black placeholder:text-neutral-500 focus:outline-none focus:placeholder:text-neutral-500/40"
            />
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
                        showIcon={suggestion.type === "source"}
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
                <p className="text-sm text-neutral-500">Buscando highlights...</p>
              )}
              {error && <p className="text-sm text-red-500">{error}</p>}
              {!isLoading && !error && groups.length === 0 && (
                <p className="text-sm text-neutral-500">Sin resultados.</p>
              )}
              <SearchResultsList
                groups={Array.isArray(groups) ? groups : []}
                activeIndex={activeResultIndex}
                query={query}
                onSelectResult={onSelectResult}
                onRegisterItem={registerResultRef}
              />
            </div>
          )}
        </div>
      </div>
    </section>
  );
};

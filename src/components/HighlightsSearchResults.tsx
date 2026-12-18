import React from "react";
import { cn } from "../lib/utils";
import { mapColorToHex } from "../lib/colorMap";
import { FileText } from "lucide-react";

const escapeRegExp = (value: string) =>
  value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

const normalizeSearchQuery = (query: string) =>
  query.replace(/(?:^|\s)@[\w\-.]+/g, " ").replace(/\s+/g, " ").trim();

const darkenHex = (hex: string, amount = 0.2) => {
  const cleaned = hex.replace("#", "");
  if (cleaned.length !== 6) return hex;
  const factor = 1 - amount;
  const toHex = (value: number) => value.toString(16).padStart(2, "0");
  const clamp = (value: number) => Math.max(0, Math.min(255, value));
  const r = clamp(Math.round(parseInt(cleaned.slice(0, 2), 16) * factor));
  const g = clamp(Math.round(parseInt(cleaned.slice(2, 4), 16) * factor));
  const b = clamp(Math.round(parseInt(cleaned.slice(4, 6), 16) * factor));
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`;
};

// Renderizar texto con bloques de highlight completos para los matches.
const renderWithUnderline = (
  text: string,
  query: string,
  _underlineColor: string,
  backgroundColor?: string
) => {
  const normalizedQuery = normalizeSearchQuery(query);
  if (!normalizedQuery) {
    return (
      <span
        style={{
          backgroundColor,
          boxDecorationBreak: backgroundColor ? "clone" : undefined,
          WebkitBoxDecorationBreak: backgroundColor ? "clone" : undefined
        }}
      >
        {text}
      </span>
    );
  }

  const pattern = escapeRegExp(normalizedQuery);
  if (!pattern) {
    return (
      <span
        style={{
          backgroundColor,
          boxDecorationBreak: backgroundColor ? "clone" : undefined,
          WebkitBoxDecorationBreak: backgroundColor ? "clone" : undefined
        }}
      >
        {text}
      </span>
    );
  }

  const matcher = new RegExp(pattern, "gi");
  const segments: Array<{ text: string; isMatch: boolean }> = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = matcher.exec(text)) !== null) {
    const start = match.index;
    const end = start + match[0].length;

    if (start > lastIndex) {
      segments.push({ text: text.slice(lastIndex, start), isMatch: false });
    }
    segments.push({ text: text.slice(start, end), isMatch: true });
    lastIndex = end;
  }

  if (lastIndex < text.length) {
    segments.push({ text: text.slice(lastIndex), isMatch: false });
  }

  if (segments.length === 0) {
    return (
      <span
        style={{
          backgroundColor,
          boxDecorationBreak: backgroundColor ? "clone" : undefined,
          WebkitBoxDecorationBreak: backgroundColor ? "clone" : undefined
        }}
      >
        {text}
      </span>
    );
  }

  const matchBackgroundColor = backgroundColor
    ? darkenHex(backgroundColor, 0.12)
    : "rgba(0, 0, 0, 0.12)";

  return segments.map((segment, index) => {
    return (
      <span
        key={`seg-${index}`}
        style={{
          backgroundColor: segment.isMatch ? matchBackgroundColor : backgroundColor,
          boxDecorationBreak: segment.isMatch || backgroundColor ? "clone" : undefined,
          WebkitBoxDecorationBreak: segment.isMatch || backgroundColor ? "clone" : undefined,
          borderRadius: segment.isMatch ? "2px" : undefined
        }}
      >
        {segment.text}
      </span>
    );
  });
};

export type SearchHighlight = {
  id: string;
  match?: string;
  context?: string;
  highlighted_text?: string;
  embedded_text?: string;
  source?: string;
  pdf_hash?: string;
  color?: string;
  color_hex?: string;
  page?: number | null;
  relevance_score?: number;
  upload_date?: string | null;
};

export type SearchGroup = {
  date_label: string;
  upload_date?: string | null;
  count: number;
  highlights: SearchHighlight[];
};

// Unified Search types (blocks + highlights)
export type UnifiedSearchResult = {
  id: string;
  text: string;
  source_type: "highlight" | "block";
  is_highlighted: boolean;
  page: number;
  source: string;
  similarity_score: number;
  color?: string | null;
  color_hex?: string | null;
  pdf_hash: string;
  block_type?: string;
};

export type UnifiedSearchGroup = {
  section: "highlights" | "blocks";
  label: string;
  count: number;
  items: UnifiedSearchResult[];
};

type SearchResultItemProps = {
  item: SearchHighlight;
  index: number;
  active: boolean;
  query: string;
  onSelect?: (highlightId: string) => void;
  onRegisterItem?: (index: number, node: HTMLDivElement | null) => void;
};

export const SearchResultItem = ({
  item,
  index,
  active,
  query,
  onSelect,
  onRegisterItem
}: SearchResultItemProps) => {
  const highlightedText = item.highlighted_text || "";
  const embeddedText = item.embedded_text || "";
  const sourceLabel = item.source || "Sin fuente";
  const colorHex = item.color_hex || (item.color ? mapColorToHex(item.color) : "#FFEB3B");
  const colorHexDark = darkenHex(colorHex);
  const pageValue = typeof item.page === "number" ? item.page : null;
  const pageLabel = pageValue !== null ? `p. ${pageValue}` : "";
  const isSelectable = !!onSelect;

  // Dividir embedded_text en [before, highlight, after]
  const [before, highlight, after] = React.useMemo(() => {
    if (!highlightedText || !embeddedText) {
      return ["", embeddedText, ""];
    }
    
    const lowerEmbedded = embeddedText.toLowerCase();
    const lowerHighlight = highlightedText.toLowerCase();
    const idx = lowerEmbedded.indexOf(lowerHighlight);
    
    if (idx !== -1) {
      return [
        embeddedText.slice(0, idx),
        embeddedText.slice(idx, idx + highlightedText.length),
        embeddedText.slice(idx + highlightedText.length)
      ];
    }
    
    return ["", embeddedText, ""];
  }, [embeddedText, highlightedText]);

  const handleSelect = () => {
    if (!onSelect) return;
    onSelect(item.id);
  };

  return (
    <div
      ref={(node) => {
        if (onRegisterItem) {
          onRegisterItem(index, node);
        }
      }}
      className={cn(
        "group relative isolate flex w-full flex-col items-start gap-6 rounded-sm px-2 py-2 transition-transform duration-200 ease-out",
        isSelectable && "cursor-pointer",
        active && "translate-x-8 pl-4"
      )}
      role={isSelectable ? "button" : undefined}
      tabIndex={isSelectable ? 0 : undefined}
      onKeyDown={(event) => {
        if (!isSelectable) return;
        if (event.key === "Enter") {
          event.preventDefault();
          handleSelect();
        }
      }}
      onClick={isSelectable ? handleSelect : undefined}
    >
      <div
        className="flex items-center justify-between text-[12px] font-medium leading-[16px] text-black"
        style={{ fontFamily: "IBM Plex Sans" }}
      >
        <div className="flex min-w-0 items-center gap-6">
          <span className="min-w-0 truncate">{sourceLabel}</span>
          {pageValue !== null && <span className="shrink-0">{pageLabel}</span>}
        </div>
      </div>
      <div className="relative">
        <p
          className="font-normal text-[16px] leading-[21px] text-black"
          style={{ fontFamily: "\"Playfair Display\", serif" }}
        >
          {/* BEFORE - gris, sin highlight */}
          {before && (
            <span
              className={cn(
                "text-[#919191] transition-opacity duration-150",
                active ? "opacity-25" : "opacity-100 group-hover:opacity-25"
              )}
            >
              {renderWithUnderline(before, query, colorHexDark)}
            </span>
          )}
          
          {/* HIGHLIGHT - con color de fondo, 10% más oscuro en matches */}
          {highlight && (
            <span className="relative inline px-0.5 text-black">
              {renderWithUnderline(highlight, query, colorHexDark, colorHex)}
            </span>
          )}
          
          {/* AFTER - gris, sin highlight */}
          {after && (
            <span
              className={cn(
                "text-[#919191] transition-opacity duration-150",
                active ? "opacity-25" : "opacity-100 group-hover:opacity-25"
              )}
            >
              {renderWithUnderline(after, query, colorHexDark)}
            </span>
          )}
        </p>
      </div>
    </div>
  );
};

type SearchResultsListProps = {
  groups: SearchGroup[];
  activeIndex: number;
  query: string;
  onSelectResult?: (highlightId: string) => void;
  onRegisterItem?: (index: number, node: HTMLDivElement | null) => void;
};

export const SearchResultsList = ({
  groups,
  activeIndex,
  query,
  onSelectResult,
  onRegisterItem
}: SearchResultsListProps) => {
  let runningIndex = 0;

  return (
    <>
      {groups.map((group, groupIndex) => {
        const safeHighlights = Array.isArray(group.highlights) ? group.highlights : [];
        return (
          <div key={`${group.date_label}-${groupIndex}`} className="flex flex-col gap-2">
            <p className="text-[12px] font-medium text-neutral-700">{group.date_label}</p>
            <div className="flex flex-col gap-1">
              {safeHighlights.map((item) => {
                const currentIndex = runningIndex;
                runningIndex += 1;
                return (
                  <SearchResultItem
                    key={item.id}
                    item={item}
                    index={currentIndex}
                    active={currentIndex === activeIndex}
                    query={query}
                    onSelect={onSelectResult}
                    onRegisterItem={onRegisterItem}
                  />
                );
              })}
            </div>
          </div>
        );
      })}
    </>
  );
};

// ============================================================================
// UNIFIED SEARCH RESULTS (blocks + highlights)
// ============================================================================

type UnifiedSearchResultItemProps = {
  item: UnifiedSearchResult;
  index: number;
  active: boolean;
  query: string;
  onSelect?: (highlightId: string) => void;
  onRegisterItem?: (index: number, node: HTMLDivElement | null) => void;
};

export const UnifiedSearchResultItem = ({
  item,
  index,
  active,
  query,
  onSelect,
  onRegisterItem
}: UnifiedSearchResultItemProps) => {
  const text = item.text || "";
  const sourceLabel = item.source || "Sin fuente";
  const colorHex = item.color_hex || (item.color ? mapColorToHex(item.color) : "#FFEB3B");
  const colorHexDark = darkenHex(colorHex);
  const pageValue = typeof item.page === "number" ? item.page : null;
  const pageLabel = pageValue !== null ? `p. ${pageValue}` : "";
  const isHighlight = item.is_highlighted;
  const isSelectable = !!onSelect && isHighlight;

  const handleSelect = () => {
    if (!onSelect) return;
    onSelect(item.id);
  };

  return (
    <div
      ref={(node) => {
        if (onRegisterItem) {
          onRegisterItem(index, node);
        }
      }}
      className={cn(
        "group relative isolate flex w-full flex-col items-start gap-6 rounded-sm px-2 py-2 transition-transform duration-200 ease-out",
        isSelectable && "cursor-pointer",
        active && "translate-x-8 pl-4"
      )}
      role={isSelectable ? "button" : undefined}
      tabIndex={isSelectable ? 0 : undefined}
      onKeyDown={(event) => {
        if (!isSelectable) return;
        if (event.key === "Enter") {
          event.preventDefault();
          handleSelect();
        }
      }}
      onClick={isSelectable ? handleSelect : undefined}
    >
      <div
        className="flex items-center justify-between text-[12px] font-medium leading-[16px] text-black"
        style={{ fontFamily: "IBM Plex Sans" }}
      >
        <div className="flex min-w-0 items-center gap-6">
          <span className="min-w-0 truncate">{sourceLabel}</span>
          {pageValue !== null && <span className="shrink-0">{pageLabel}</span>}
          {isHighlight ? (
            <span
              className="shrink-0 rounded-sm px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide"
              style={{ backgroundColor: colorHex, color: colorHexDark.length > 4 ? "#000" : "#fff" }}
            >
              Highlight
            </span>
          ) : (
            <span className="flex shrink-0 items-center gap-1 rounded-sm bg-neutral-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-neutral-600">
              <FileText className="h-3 w-3" />
              Texto
            </span>
          )}
        </div>
      </div>
      <div className="relative">
        <p
          className="font-normal text-[16px] leading-[21px] text-black"
          style={{ fontFamily: "\"Playfair Display\", serif" }}
        >
          {renderWithUnderline(text, query, colorHexDark, isHighlight ? colorHex : undefined)}
        </p>
      </div>
    </div>
  );
};

type UnifiedSearchResultsListProps = {
  groups: UnifiedSearchGroup[];
  activeIndex: number;
  query: string;
  onSelectResult?: (highlightId: string) => void;
  onRegisterItem?: (index: number, node: HTMLDivElement | null) => void;
};

export const UnifiedSearchResultsList = ({
  groups,
  activeIndex,
  query,
  onSelectResult,
  onRegisterItem
}: UnifiedSearchResultsListProps) => {
  let runningIndex = 0;

  return (
    <>
      {groups.map((group, groupIndex) => {
        const safeItems = Array.isArray(group.items) ? group.items : [];
        if (safeItems.length === 0) return null;

        return (
          <div key={`${group.section}-${groupIndex}`} className="flex flex-col gap-2">
            <div className="flex items-center justify-between border-b border-neutral-200 pb-2">
              <p className="text-[12px] font-medium text-neutral-700">{group.label}</p>
              <span className="text-[12px] font-medium text-neutral-500">{group.count}</span>
            </div>
            <div className="flex flex-col gap-1">
              {safeItems.map((item) => {
                const currentIndex = runningIndex;
                runningIndex += 1;
                return (
                  <UnifiedSearchResultItem
                    key={item.id}
                    item={item}
                    index={currentIndex}
                    active={currentIndex === activeIndex}
                    query={query}
                    onSelect={onSelectResult}
                    onRegisterItem={onRegisterItem}
                  />
                );
              })}
            </div>
          </div>
        );
      })}
    </>
  );
};

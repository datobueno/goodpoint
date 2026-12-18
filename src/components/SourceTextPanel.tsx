import React, { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { mapColorToHex } from "../lib/colorMap";
import {
  buildUnderlineHighlightStyle,
  buildNormalizedIndexMap,
  findAllMatchesInText,
  findMatchInNormalized,
  normalizeForMatch
} from "../lib/highlightSegments";
import { CreateHighlightPayload, Slide } from "../types";
import { ColorPickerPalette } from "./HighlightMatchesCard";

type SourceTextPanelProps = {
  fullText: string;
  highlights?: Slide[];
  activeHighlightId?: string | null;
  searchQuery?: string;
  activeMatchIndex?: number;
  onMatchCountChange?: (count: number) => void;
  documentColors?: string[];
  systemColors?: string[];
  onHighlightColorChange?: (highlightId: string, colorHex: string) => void;
  onRemoveHighlight?: (highlightId: string) => void;
  onCreateHighlight?: (payload: CreateHighlightPayload) => Promise<void> | void;
  sourceLabel?: string;
  pdfHash?: string;
  isLoading?: boolean;
  error?: string | null;
  className?: string;
  outlineAnchorText?: string;
  outlineAnchorToken?: number;
};

type SourceSegment =
  | { type: "text"; content: string }
  | {
      type: "highlight";
      content: string;
      color: string;
      colorHex: string;
      isActive: boolean;
      id: string;
    }
  | {
      type: "search";
      content: string;
      isActive: boolean;
      matchIndex: number;
    }
  | {
      type: "anchor";
      content: string;
      isActive: boolean;
    };

type HighlightRange = {
  start: number;
  end: number;
  color: string;
  colorHex: string;
  isActive: boolean;
  id: string;
  normEnd: number;
};

const resolveHighlightParts = (highlight?: Slide) => {
  const parts = highlight?.highlight_parts;
  if (parts && parts.length > 1) return parts;
  const text = highlight?.title || "";
  if (!text.includes("[...]")) return null;
  const split = text.split("[...]").map((part) => part.trim()).filter(Boolean);
  return split.length > 1 ? split : null;
};

const hasOverlap = (ranges: Array<{ start: number; end: number }>, start: number, end: number) =>
  ranges.some((range) => start <= range.end && end >= range.start);

const UNDERLINE_THICKNESS = 20;
const UNDERLINE_THICKNESS_ACTIVE = 20;

const buildActiveUnderlineStyle = (color: string) => ({
  ...buildUnderlineHighlightStyle(color, UNDERLINE_THICKNESS_ACTIVE),
  boxShadow: "inset 0 -2px 0 rgba(0,0,0,0.18)"
});

export const SourceTextPanel: React.FC<SourceTextPanelProps> = ({
  fullText,
  highlights = [],
  activeHighlightId,
  searchQuery = "",
  activeMatchIndex = 0,
  onMatchCountChange,
  documentColors = [],
  systemColors = [],
  onHighlightColorChange,
  onRemoveHighlight,
  onCreateHighlight,
  sourceLabel,
  pdfHash,
  isLoading = false,
  error,
  className,
  outlineAnchorText,
  outlineAnchorToken
}) => {
  const textContainerRef = useRef<HTMLParagraphElement | null>(null);
  const highlightRef = useRef<HTMLSpanElement | null>(null);
  const searchMatchRef = useRef<HTMLSpanElement | null>(null);
  const outlineAnchorRef = useRef<HTMLSpanElement | null>(null);
  const pickerRef = useRef<HTMLDivElement | null>(null);
  const pickerAnchorRef = useRef<HTMLSpanElement | null>(null);
  const selectionPickerRef = useRef<HTMLDivElement | null>(null);
  const pickerPointerRef = useRef<{ x: number; y: number } | null>(null);
  const shouldAutoScrollRef = useRef(false);
  const [openPickerIndex, setOpenPickerIndex] = useState<number | null>(null);
  const [openPickerHighlightId, setOpenPickerHighlightId] = useState<string | null>(null);
  const [pickerPosition, setPickerPosition] = useState<{ top: number; left: number } | null>(null);
  const [selectionMeta, setSelectionMeta] = useState<{
    text: string;
    start: number;
    end: number;
    line: number;
    embeddedText: string;
  } | null>(null);
  const [selectionPickerPosition, setSelectionPickerPosition] = useState<{
    top: number;
    left: number;
  } | null>(null);
  const canPickColor = Boolean(onHighlightColorChange && (documentColors.length || systemColors.length));
  const canCreateHighlight = Boolean(onCreateHighlight && (documentColors.length || systemColors.length));
  const canRemoveHighlight = Boolean(onRemoveHighlight);

  const closePicker = () => {
    setOpenPickerIndex(null);
    setOpenPickerHighlightId(null);
    setPickerPosition(null);
  };

  const closeSelectionPicker = () => {
    setSelectionMeta(null);
    setSelectionPickerPosition(null);
  };

  const findScrollParent = (node: HTMLElement | null): HTMLElement | null => {
    let current = node?.parentElement ?? null;
    while (current && current !== document.body) {
      const styles = window.getComputedStyle(current);
      const overflowY = styles.overflowY;
      const canScroll = overflowY === "auto" || overflowY === "scroll";
      if (canScroll && current.scrollHeight > current.clientHeight) {
        return current;
      }
      current = current.parentElement;
    }
    return null;
  };

  const updatePickerPosition = (
    anchor: HTMLSpanElement | null,
    pointer?: { x: number; y: number } | null
  ) => {
    if (pointer) {
      const left = Math.max(12, Math.min(pointer.x, window.innerWidth - 220));
      setPickerPosition({
        top: pointer.y + 32,
        left
      });
      return;
    }
    if (!anchor) return;
    const rect = anchor.getBoundingClientRect();
    const left = Math.max(12, Math.min(rect.left, window.innerWidth - 220));
    setPickerPosition({
      top: rect.bottom,
      left
    });
  };

  const normalizeSelectionText = (value: string) => value.replace(/\s+/g, " ").trim();

  const getPointerPosition = (event: React.MouseEvent<HTMLSpanElement>) => ({
    x: event.clientX,
    y: event.clientY
  });

  const getSelectionOffsets = (container: HTMLElement, range: Range) => {
    const startRange = document.createRange();
    startRange.selectNodeContents(container);
    startRange.setEnd(range.startContainer, range.startOffset);
    const start = startRange.toString().length;

    const endRange = document.createRange();
    endRange.selectNodeContents(container);
    endRange.setEnd(range.endContainer, range.endOffset);
    const end = endRange.toString().length;

    return { start, end };
  };

  const buildEmbeddedText = (text: string, start: number, end: number) => {
    const windowSize = 240;
    const safeStart = Math.max(0, start - windowSize);
    const safeEnd = Math.min(text.length, end + windowSize);
    return normalizeSelectionText(text.slice(safeStart, safeEnd));
  };

  const outlineAnchorMatch = useMemo(() => {
    const query = normalizeSelectionText(outlineAnchorText || "");
    if (!query || !fullText) return null;
    const { normalized, indexMap } = buildNormalizedIndexMap(fullText);
    const match = findMatchInNormalized(normalized, indexMap, normalizeForMatch(query), 0);
    return match ? { start: match.start, end: match.end } : null;
  }, [fullText, outlineAnchorText]);

  const resolveLineNumber = (text: string, start: number) => {
    if (!text) return 0;
    return text.slice(0, start).split("\n").length;
  };

  const handleTextSelection = () => {
    if (!canCreateHighlight) return;
    const container = textContainerRef.current;
    const selection = typeof window !== "undefined" ? window.getSelection() : null;
    if (!container || !selection || selection.isCollapsed || selection.rangeCount === 0) {
      closeSelectionPicker();
      return;
    }
    const range = selection.getRangeAt(0);
    if (!container.contains(range.commonAncestorContainer)) return;
    const selectedTextRaw = selection.toString();
    const normalizedText = normalizeSelectionText(selectedTextRaw);
    if (!normalizedText) {
      closeSelectionPicker();
      return;
    }

    const { start, end } = getSelectionOffsets(container, range);
    if (end <= start) return;
    const line = resolveLineNumber(fullText, start);
    const embeddedText = buildEmbeddedText(fullText, start, end);
    const rect = range.getBoundingClientRect();
    const left = Math.max(12, Math.min(rect.left, window.innerWidth - 220));

    closePicker();
    setSelectionMeta({
      text: normalizedText,
      start,
      end,
      line,
      embeddedText
    });
    setSelectionPickerPosition({ top: rect.bottom, left });
  };

  const highlightRanges = useMemo(() => {
    if (!fullText || highlights.length === 0) return [];
    const { normalized, indexMap } = buildNormalizedIndexMap(fullText);
    const usedRanges: Array<{ start: number; end: number }> = [];
    const ranges: HighlightRange[] = [];

    const addRange = (match: { start: number; end: number; normEnd: number }, range: HighlightRange) => {
      if (hasOverlap(usedRanges, match.start, match.end)) return false;
      usedRanges.push({ start: match.start, end: match.end });
      ranges.push(range);
      return true;
    };

    highlights.forEach((highlight) => {
      const highlightText = highlight.title || "";
      if (!highlightText) return;
      const colorHex = highlight.color_hex || mapColorToHex(highlight.sourceTerm || "");
      const highlightColor = colorHex;
      const isActive = highlight.id === activeHighlightId;

      const parts = resolveHighlightParts(highlight);
      if (parts) {
        let searchFrom = 0;
        parts.forEach((part) => {
          const query = normalizeForMatch(part);
          if (!query) return;
          const match = findMatchInNormalized(normalized, indexMap, query, searchFrom);
          if (!match) return;
          addRange(match, {
            start: match.start,
            end: match.end,
            normEnd: match.normEnd,
            color: highlightColor,
            colorHex,
            isActive,
            id: highlight.id
          });
          searchFrom = match.normEnd + 1;
        });
        return;
      }

      let searchFrom = 0;
      const query = normalizeForMatch(highlightText);
      if (!query) return;
      while (searchFrom <= normalized.length) {
        const match = findMatchInNormalized(normalized, indexMap, query, searchFrom);
        if (!match) break;
        if (
          addRange(match, {
            start: match.start,
            end: match.end,
            normEnd: match.normEnd,
            color: highlightColor,
            colorHex,
            isActive,
            id: highlight.id
          })
        ) {
          break;
        }
        searchFrom = match.normEnd + 1;
      }
    });

    return ranges.sort((a, b) => a.start - b.start);
  }, [activeHighlightId, fullText, highlights]);

  const rawSearchMatches = useMemo(() => {
    if (!searchQuery.trim()) return [];
    return findAllMatchesInText(fullText, searchQuery);
  }, [fullText, searchQuery]);

  const outlineAnchorMatches = useMemo(() => {
    if (!outlineAnchorMatch) return [];
    if (hasOverlap(highlightRanges, outlineAnchorMatch.start, outlineAnchorMatch.end)) {
      return [];
    }
    if (hasOverlap(rawSearchMatches, outlineAnchorMatch.start, outlineAnchorMatch.end)) {
      return [];
    }
    return [{ ...outlineAnchorMatch, index: 0 }];
  }, [highlightRanges, outlineAnchorMatch, rawSearchMatches]);

  const searchMatches = useMemo(() => {
    if (!rawSearchMatches.length) return [];
    const filtered: Array<{ start: number; end: number; index: number }> = [];
    rawSearchMatches.forEach((match) => {
      if (hasOverlap(highlightRanges, match.start, match.end)) return;
      filtered.push({ start: match.start, end: match.end, index: filtered.length });
    });
    return filtered;
  }, [highlightRanges, rawSearchMatches]);

  useEffect(() => {
    onMatchCountChange?.(searchMatches.length);
  }, [onMatchCountChange, searchMatches.length]);

  const segments = useMemo<SourceSegment[]>(() => {
    if (!fullText) return [];
    const combinedRanges = [
      ...outlineAnchorMatches.map((range) => ({ ...range, type: "anchor" as const })),
      ...highlightRanges.map((range) => ({ ...range, type: "highlight" as const })),
      ...searchMatches.map((range) => ({ ...range, type: "search" as const }))
    ].sort((a, b) => a.start - b.start);

    if (!combinedRanges.length) return [{ type: "text", content: fullText }];

    const nextSegments: SourceSegment[] = [];
    let cursor = 0;

    combinedRanges.forEach((range) => {
      if (range.start > cursor) {
        nextSegments.push({
          type: "text",
          content: fullText.slice(cursor, range.start)
        });
      }
      if (range.end + 1 > cursor) {
        if (range.type === "highlight") {
          nextSegments.push({
            type: "highlight",
            content: fullText.slice(range.start, range.end + 1),
            color: range.color,
            colorHex: range.colorHex,
            isActive: range.isActive,
            id: range.id
          });
        } else if (range.type === "anchor") {
          nextSegments.push({
            type: "anchor",
            content: fullText.slice(range.start, range.end + 1),
            isActive: true
          });
        } else {
          nextSegments.push({
            type: "search",
            content: fullText.slice(range.start, range.end + 1),
            isActive: range.index === activeMatchIndex,
            matchIndex: range.index
          });
        }
        cursor = range.end + 1;
      }
    });

    if (cursor < fullText.length) {
      nextSegments.push({ type: "text", content: fullText.slice(cursor) });
    }

    return nextSegments;
  }, [activeMatchIndex, fullText, highlightRanges, outlineAnchorMatches, searchMatches]);

  const firstHighlightIndex = useMemo(() => {
    if (!segments.length) return -1;
    return segments.findIndex(
      (segment) => segment.type === "highlight" && segment.isActive
    );
  }, [segments]);

  useEffect(() => {
    shouldAutoScrollRef.current = true;
  }, [activeHighlightId]);

  useEffect(() => {
    if (!shouldAutoScrollRef.current) return;
    if (!highlightRef.current) {
      shouldAutoScrollRef.current = false;
      return;
    }
    highlightRef.current.scrollIntoView({
      behavior: "smooth",
      block: "center",
      inline: "nearest"
    });
    shouldAutoScrollRef.current = false;
  }, [activeHighlightId, fullText, highlightRanges.length]);

  useEffect(() => {
    if (!searchQuery.trim() || !searchMatches.length) return;
    if (!searchMatchRef.current) return;
    searchMatchRef.current.scrollIntoView({
      behavior: "smooth",
      block: "center",
      inline: "nearest"
    });
  }, [activeMatchIndex, searchMatches.length, searchQuery]);

  useEffect(() => {
    if (!outlineAnchorText?.trim() || !outlineAnchorToken) return;
    if (!outlineAnchorMatches.length) return;
    if (!outlineAnchorRef.current) return;
    outlineAnchorRef.current.scrollIntoView({
      behavior: "smooth",
      block: "center",
      inline: "nearest"
    });
  }, [outlineAnchorMatches.length, outlineAnchorText, outlineAnchorToken]);

  useEffect(() => {
    if (openPickerIndex === null && !selectionPickerPosition) return;
    const handleClickOutside = (event: MouseEvent) => {
      const target = event.target as Node;
      if (pickerRef.current && pickerRef.current.contains(target)) return;
      if (selectionPickerRef.current && selectionPickerRef.current.contains(target)) return;
      closePicker();
      closeSelectionPicker();
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [openPickerIndex, selectionPickerPosition]);

  useEffect(() => {
    closePicker();
    closeSelectionPicker();
  }, [activeHighlightId, highlights]);

  useEffect(() => {
    if (!openPickerHighlightId || !pickerAnchorRef.current) return;
    const anchor = pickerAnchorRef.current;
    const scrollParent = findScrollParent(anchor);
    const handleScroll = () => updatePickerPosition(null, pickerPointerRef.current);
    if (pickerPointerRef.current) {
      updatePickerPosition(null, pickerPointerRef.current);
    } else {
      updatePickerPosition(anchor);
    }
    window.addEventListener("resize", handleScroll);
    scrollParent?.addEventListener("scroll", handleScroll);
    return () => {
      window.removeEventListener("resize", handleScroll);
      scrollParent?.removeEventListener("scroll", handleScroll);
    };
  }, [openPickerHighlightId]);

  if (isLoading) {
    return (
      <div className={className}>
        <p className="text-sm text-neutral-600">Cargando documento...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className={className}>
        <p className="text-sm text-neutral-600">{error}</p>
      </div>
    );
  }

  if (!fullText) {
    return (
      <div className={className}>
        <p className="text-sm text-neutral-600">
          No se pudo cargar el documento.
        </p>
      </div>
    );
  }

  return (
    <div className={className}>
      <p
        ref={textContainerRef}
        className="whitespace-pre-wrap font-serif text-[21px] font-normal leading-[30px] text-black"
        onMouseUp={handleTextSelection}
        onKeyUp={handleTextSelection}
      >
        {segments.map((segment, idx) => {
          if (segment.type === "highlight") {
            return (
              <span
                key={`hl-${idx}`}
                ref={idx === firstHighlightIndex ? highlightRef : null}
                className={canPickColor ? "relative inline px-0.5 text-black cursor-pointer" : "relative inline px-0.5 text-black"}
                style={
                  segment.isActive
                    ? buildActiveUnderlineStyle(segment.colorHex)
                    : buildUnderlineHighlightStyle(segment.colorHex, UNDERLINE_THICKNESS)
                }
                onClick={(event) => {
                  event.stopPropagation();
                  pickerAnchorRef.current = event.currentTarget;
                  pickerPointerRef.current = getPointerPosition(event);
                  if (!canPickColor) return;
                  if (openPickerIndex === idx && openPickerHighlightId === segment.id) {
                    closePicker();
                    return;
                  }
                  setOpenPickerIndex(idx);
                  setOpenPickerHighlightId(segment.id);
                  updatePickerPosition(null, pickerPointerRef.current);
                }}
              >
                {segment.content}
              </span>
            );
          }

          if (segment.type === "search") {
            return (
              <span
                key={`search-${segment.matchIndex}-${idx}`}
                ref={segment.isActive ? searchMatchRef : null}
                className="inline px-0.5"
                style={{
                  backgroundColor: segment.isActive ? "#d4d4d4" : "#e5e5e5",
                  boxDecorationBreak: "clone",
                  WebkitBoxDecorationBreak: "clone"
                }}
              >
                {segment.content}
              </span>
            );
          }

          if (segment.type === "anchor") {
            return (
              <span
                key={`anchor-${idx}`}
                ref={outlineAnchorRef}
                className="inline rounded-[2px] bg-[#f4f1d2] px-0.5 text-black"
              >
                {segment.content}
              </span>
            );
          }

          return <span key={`txt-${idx}`}>{segment.content}</span>;
        })}
      </p>
      {canPickColor &&
        openPickerHighlightId &&
        pickerPosition &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            className="fixed z-[99999] h-0 w-0"
            style={{
              top: `${pickerPosition.top}px`,
              left: `${pickerPosition.left}px`
            }}
          >
            <div ref={pickerRef} className="relative flex flex-col items-start">
              <ColorPickerPalette
                documentColors={documentColors}
                systemColors={systemColors}
                selectedHex={
                  segments.find(
                    (
                      segment
                    ): segment is Extract<SourceSegment, { type: "highlight" }> =>
                      segment.type === "highlight" && segment.id === openPickerHighlightId
                  )?.colorHex
                }
                onSelectHex={(hex) => {
                  onHighlightColorChange?.(openPickerHighlightId, hex);
                  closePicker();
                }}
                onClose={closePicker}
              />
              {canRemoveHighlight && (
                <button
                  type="button"
                  className="mt-12 rounded-md border border-neutral-200 bg-white px-3 py-1 text-xs text-neutral-700 shadow-sm transition hover:bg-neutral-50"
                  onClick={() => {
                    if (!openPickerHighlightId) return;
                    onRemoveHighlight?.(openPickerHighlightId);
                    closePicker();
                  }}
                >
                  Eliminar highlight
                </button>
              )}
            </div>
          </div>,
          document.body
        )}
      {canCreateHighlight &&
        selectionMeta &&
        selectionPickerPosition &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            className="fixed z-[99999] h-0 w-0"
            style={{
              top: `${selectionPickerPosition.top}px`,
              left: `${selectionPickerPosition.left}px`
            }}
          >
            <ColorPickerPalette
              ref={selectionPickerRef}
              documentColors={documentColors}
              systemColors={systemColors}
              onSelectHex={() => {}}
              onSelectColorName={async (colorName) => {
                if (!selectionMeta || !onCreateHighlight) return;
                const safeSource = (sourceLabel || "").trim() || "Sin fuente";
                try {
                  await onCreateHighlight({
                    highlightedText: selectionMeta.text,
                    embeddedText: selectionMeta.embeddedText,
                    line: selectionMeta.line,
                    source: safeSource,
                    color: colorName,
                    pdfHash,
                  });
                  closeSelectionPicker();
                } catch {
                  // Error toast handled upstream.
                }
              }}
              onClose={closeSelectionPicker}
            />
          </div>,
          document.body
        )}
    </div>
  );
};

export default SourceTextPanel;

import type { CSSProperties } from "react";

export type HighlightSegment = { type: "text" | "highlight"; content: string };
export type MatchRange = { start: number; end: number; normStart: number; normEnd: number };

const isWhitespace = (value: string) => /\s/.test(value);
const isHyphenationChar = (value: string) =>
  value === "-" || value === "‐" || value === "‑";
const isSkippableChar = (value: string) =>
  value === "\u00ad" || value === "\u200b" || value === "\ufeff";

const normalizeChar = (value: string) => {
  let normalized = value;
  if (normalized === "–") normalized = "—";
  if (normalized === "’" || normalized === "‘" || normalized === "`") {
    normalized = "'";
  }
  return normalized.toLowerCase();
};

const shouldInsertSpace = (
  prevChar: string,
  nextChar: string,
  hasOutput: boolean
) => {
  if (!hasOutput) return false;
  if (prevChar === "(") return false;
  if (prevChar === "—") return false;
  if (nextChar === "—") return false;
  if (nextChar === ")" || nextChar === "." || nextChar === "," || nextChar === ";" || nextChar === ":" || nextChar === "!" || nextChar === "?") {
    return false;
  }
  return true;
};

function normalizeWithIndexMap(
  value: string,
  withIndexMap: true
): { normalized: string; indexMap: number[] };
function normalizeWithIndexMap(value: string, withIndexMap: false): { normalized: string };
function normalizeWithIndexMap(value: string, withIndexMap: boolean) {
  let normalized = "";
  const indexMap: number[] = [];
  let pendingSpace = false;
  let pendingSpaceIndex = -1;
  let prevOutputChar = "";

  let i = 0;
  while (i < value.length) {
    const ch = value[i];

    if (isHyphenationChar(ch)) {
      let j = i + 1;
      let sawNewline = false;
      while (j < value.length && isWhitespace(value[j])) {
        if (value[j] === "\n" || value[j] === "\r") {
          sawNewline = true;
        }
        j += 1;
      }
      if (sawNewline) {
        pendingSpace = false;
        pendingSpaceIndex = -1;
        i = j;
        continue;
      }
    }

    if (isSkippableChar(ch)) {
      i += 1;
      continue;
    }

    if (isWhitespace(ch)) {
      if (!pendingSpace) {
        pendingSpace = true;
        pendingSpaceIndex = i;
      }
      i += 1;
      continue;
    }

    const normalizedChar = normalizeChar(ch);
    const nextChar = normalizedChar[0] ?? "";

    if (pendingSpace && shouldInsertSpace(prevOutputChar, nextChar, normalized.length > 0)) {
      normalized += " ";
      if (withIndexMap) indexMap.push(pendingSpaceIndex);
    }

    for (let j = 0; j < normalizedChar.length; j += 1) {
      const outChar = normalizedChar[j];
      normalized += outChar;
      if (withIndexMap) indexMap.push(i);
      prevOutputChar = outChar;
    }

    pendingSpace = false;
    pendingSpaceIndex = -1;
    i += 1;
  }

  return withIndexMap ? { normalized, indexMap } : { normalized };
};

export const normalizeForMatch = (value: string) =>
  normalizeWithIndexMap(value, false).normalized;

export const buildNormalizedIndexMap = (value: string) =>
  normalizeWithIndexMap(value, true);

export const findMatchInNormalized = (
  normalizedText: string,
  indexMap: number[],
  normalizedQuery: string,
  startAt: number
) => {
  if (!normalizedQuery) return null;
  const normIndex = normalizedText.indexOf(normalizedQuery, startAt);
  if (normIndex === -1) return null;
  const normEnd = normIndex + normalizedQuery.length - 1;
  const start = indexMap[normIndex];
  const end = indexMap[normEnd];
  if (start === undefined || end === undefined) return null;
  return { start, end, normStart: normIndex, normEnd };
};

export const findAllMatchesInText = (text: string, query: string): MatchRange[] => {
  if (!text || !query) return [];
  const normalizedQuery = normalizeForMatch(query);
  if (!normalizedQuery) return [];
  const { normalized, indexMap } = buildNormalizedIndexMap(text);
  const matches: MatchRange[] = [];
  let searchFrom = 0;
  while (searchFrom <= normalized.length) {
    const match = findMatchInNormalized(normalized, indexMap, normalizedQuery, searchFrom);
    if (!match) break;
    matches.push(match);
    searchFrom = match.normEnd + 1;
  }
  return matches;
};

const resolveHighlightParts = (highlightText?: string, highlightParts?: string[]) => {
  if (highlightParts && highlightParts.length > 1) return highlightParts;
  if (highlightText && highlightText.includes("[...]")) {
    const parts = highlightText
      .split("[...]")
      .map((part) => part.trim())
      .filter(Boolean);
    return parts.length > 1 ? parts : null;
  }
  return null;
};

export const buildHighlightStyle = (color: string): CSSProperties => ({
  backgroundImage: `linear-gradient(${color}, ${color})`,
  backgroundRepeat: "no-repeat",
  backgroundSize: "100% calc(1em + 4px)",
  backgroundPosition: "0 calc(50% + 0.2em - 2px)",
  boxDecorationBreak: "clone",
  WebkitBoxDecorationBreak: "clone"
});

export const buildUnderlineHighlightStyle = (
  color: string,
  thickness = 16
): CSSProperties => ({
  backgroundImage: `linear-gradient(transparent calc(100% - ${thickness}px), ${color} 0)`,
  backgroundRepeat: "no-repeat",
  backgroundSize: "100% 100%",
  WebkitBoxDecorationBreak: "clone",
  boxDecorationBreak: "clone"
});

export const buildHighlightSegments = (
  excerpt: string,
  highlightText?: string,
  highlightParts?: string[]
): HighlightSegment[] => {
  if (!excerpt) return [];

  const parts = resolveHighlightParts(highlightText, highlightParts);
  if (parts && parts.length > 1) {
    const { normalized, indexMap } = buildNormalizedIndexMap(excerpt);
    const segments: HighlightSegment[] = [];
    let currentOrigPos = 0;
    let currentNormPos = 0;

    parts.forEach((part, idx) => {
      const searchPart = normalizeForMatch(part);
      const match = findMatchInNormalized(normalized, indexMap, searchPart, currentNormPos);
      if (!match) return;

      if (match.start > currentOrigPos) {
        segments.push({
          type: "text",
          content: excerpt.slice(currentOrigPos, match.start)
        });
      }

      segments.push({
        type: "highlight",
        content: excerpt.slice(match.start, match.end + 1)
      });

      currentOrigPos = match.end + 1;
      currentNormPos = match.normEnd + 1;

      if (idx < parts.length - 1) {
        const nextPart = normalizeForMatch(parts[idx + 1]);
        const nextMatch = findMatchInNormalized(normalized, indexMap, nextPart, currentNormPos);
        if (nextMatch && nextMatch.start > currentOrigPos) {
          segments.push({
            type: "text",
            content: excerpt.slice(currentOrigPos, nextMatch.start)
          });
          currentOrigPos = nextMatch.start;
          currentNormPos = nextMatch.normStart;
        }
      }
    });

    if (currentOrigPos < excerpt.length) {
      segments.push({
        type: "text",
        content: excerpt.slice(currentOrigPos)
      });
    }

    if (segments.length > 0) return segments;
  }

  if (!highlightText) {
    return [{ type: "text", content: excerpt }];
  }

  const { normalized, indexMap } = buildNormalizedIndexMap(excerpt);
  const highlightNorm = normalizeForMatch(highlightText);
  const match = findMatchInNormalized(normalized, indexMap, highlightNorm, 0);

  if (!match) {
    return [{ type: "text", content: excerpt }];
  }

  return [
    { type: "text", content: excerpt.slice(0, match.start) },
    { type: "highlight", content: excerpt.slice(match.start, match.end + 1) },
    { type: "text", content: excerpt.slice(match.end + 1) }
  ];
};

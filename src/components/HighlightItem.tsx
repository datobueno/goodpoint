import React, { useEffect, useMemo, useRef, useState } from "react";
import { Check, Copy, Feather } from "lucide-react";
import * as api from "../lib/api";
import { Slide } from "../types";
import { cn } from "../lib/utils";
import { mapColorToHex } from "../lib/colorMap";
import {
  buildHighlightSegments,
  buildUnderlineHighlightStyle,
  findAllMatchesInText
} from "../lib/highlightSegments";

const CHECK_ICON_SRC =
  "https://www.figma.com/api/mcp/asset/ccfed63a-1fc2-441a-a019-f985decbbdf0";

const sourceMetadataCache = new Map<string, api.SourceMetadataResponse>();
const sourceMetadataRequests = new Map<string, Promise<api.SourceMetadataResponse | null>>();
const zoteroItemMetadataCache = new Map<string, api.ZoteroItemMetadataResponse>();
const zoteroItemMetadataRequests = new Map<string, Promise<api.ZoteroItemMetadataResponse | null>>();

const warmSourceMetadata = (pdfHash: string) => {
  const normalizedHash = pdfHash.trim();
  if (!normalizedHash) {
    throw new Error("Missing pdf_hash for source metadata lookup.");
  }

  const cached = sourceMetadataCache.get(normalizedHash);
  if (cached) {
    return Promise.resolve(cached);
  }

  const pending = sourceMetadataRequests.get(normalizedHash);
  if (pending) {
    return pending;
  }

  const request = api.fetchSourceMetadata(normalizedHash).then((response) => {
    sourceMetadataRequests.delete(normalizedHash);
    if (response.metadata) {
      sourceMetadataCache.set(normalizedHash, response);
      return response;
    }
    return null;
  }).catch((error) => {
    sourceMetadataRequests.delete(normalizedHash);
    throw error;
  });

  sourceMetadataRequests.set(normalizedHash, request);
  return request;
};

const warmZoteroItemMetadata = (itemKey: string) => {
  const normalizedKey = itemKey.trim();
  if (!normalizedKey) {
    throw new Error("Missing zotero_item_key for metadata lookup.");
  }

  const cached = zoteroItemMetadataCache.get(normalizedKey);
  if (cached) {
    return Promise.resolve(cached);
  }

  const pending = zoteroItemMetadataRequests.get(normalizedKey);
  if (pending) {
    return pending;
  }

  const request = api.fetchZoteroItemMetadata(normalizedKey).then((response) => {
    zoteroItemMetadataRequests.delete(normalizedKey);
    if (response.metadata) {
      zoteroItemMetadataCache.set(normalizedKey, response);
      return response;
    }
    return null;
  }).catch((error) => {
    zoteroItemMetadataRequests.delete(normalizedKey);
    throw error;
  });

  zoteroItemMetadataRequests.set(normalizedKey, request);
  return request;
};

const warmCitationMetadata = (pdfHash?: string, zoteroItemKey?: string) => {
  const normalizedHash = (pdfHash || "").trim();
  if (normalizedHash) {
    return warmSourceMetadata(normalizedHash);
  }
  const normalizedItemKey = (zoteroItemKey || "").trim();
  if (normalizedItemKey) {
    return warmZoteroItemMetadata(normalizedItemKey);
  }
  return Promise.resolve(null);
};

const getCreatorFamilyName = (creator: api.SourceMetadataCreator) => {
  const family = (creator.family || "").trim();
  if (family) {
    return family;
  }

  const literal = (creator.literal || "").trim();
  if (!literal) {
    return null;
  }

  const parts = literal.split(/\s+/).filter(Boolean);
  return parts.length ? parts[parts.length - 1] : null;
};

type CitationMetadata = {
  creators?: api.SourceMetadataCreator[] | null;
  year?: number | null;
};

const formatAuthorYearCitation = (metadata?: CitationMetadata | null) => {
  if (!metadata) {
    return null;
  }

  const familyNames = (metadata.creators || [])
    .map(getCreatorFamilyName)
    .filter((value): value is string => Boolean(value));

  if (!familyNames.length) {
    return null;
  }

  const yearText = typeof metadata.year === "number" ? String(metadata.year) : "n.d.";
  if (familyNames.length === 1) {
    return `(${familyNames[0]}, ${yearText})`;
  }
  if (familyNames.length === 2) {
    return `(${familyNames[0]} & ${familyNames[1]}, ${yearText})`;
  }
  return `(${familyNames[0]} et al., ${yearText})`;
};

export type HighlightItemProps = {
  highlight: Slide;
  variant?: "default" | "list" | "sidebar";
  isActive?: boolean;
  isSelected?: boolean;
  forceHover?: boolean;
  showSource?: boolean;
  searchQuery?: string;
  className?: string;
  onSelect?: () => void;
  onOpenSource?: () => void;
  onToggleSelect?: () => void;
  onHoverChange?: (isHovered: boolean) => void;
  onRegisterRef?: (node: HTMLDivElement | null) => void;
};

export const HighlightItem: React.FC<HighlightItemProps> = ({
  highlight,
  variant = "default",
  isActive = false,
  isSelected: isSelectedProp,
  forceHover = false,
  showSource = true,
  searchQuery = "",
  className,
  onSelect,
  onOpenSource,
  onToggleSelect,
  onHoverChange,
  onRegisterRef
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [isHovered, setIsHovered] = useState(false);
  const [isFocused, setIsFocused] = useState(false);
  const [copiedAction, setCopiedAction] = useState<"highlight" | "citation" | null>(null);
  const copyResetTimeoutRef = useRef<number | null>(null);

  const isSelected = Boolean(isSelectedProp);
  const isHovering = forceHover || isHovered || isFocused;
  const isHighlighted = isActive || isSelected;
  const isTextMuted = isHovering || isActive;
  const mutedTextClass = isTextMuted ? "text-black/25" : "text-black";
  const copyText = (highlight.title || "").trim();
  const canCopy = Boolean(copyText);
  const canCopyWithCitation = canCopy && Boolean((highlight.pdf_hash || "").trim() || (highlight.zotero_item_key || "").trim());

  const highlightColor = useMemo(() => {
    return highlight.color_hex || mapColorToHex(highlight.sourceTerm);
  }, [highlight.color_hex, highlight.sourceTerm]);

  const excerpt = highlight.embedding_text || highlight.title || "";
  const highlightText = highlight.title || "";
  const segments = useMemo(
    () => buildHighlightSegments(excerpt, highlightText, highlight.highlight_parts),
    [excerpt, highlightText, highlight.highlight_parts]
  );
  const searchValue = searchQuery.trim();

  const renderTextWithSearch = (content: string, keyPrefix: string) => {
    if (!searchValue) {
      return <span key={`${keyPrefix}-text`}>{content}</span>;
    }
    const matches = findAllMatchesInText(content, searchValue);
    if (!matches.length) {
      return <span key={`${keyPrefix}-text`}>{content}</span>;
    }
    const parts: React.ReactNode[] = [];
    let cursor = 0;
    matches.forEach((match, index) => {
      if (match.start > cursor) {
        parts.push(
          <span key={`${keyPrefix}-plain-${index}`}>
            {content.slice(cursor, match.start)}
          </span>
        );
      }
      parts.push(
        <span
          key={`${keyPrefix}-match-${index}`}
          className="inline px-0.5 text-black"
          style={{
            backgroundColor: "#e5e5e5",
            boxDecorationBreak: "clone",
            WebkitBoxDecorationBreak: "clone"
          }}
        >
          {content.slice(match.start, match.end + 1)}
        </span>
      );
      cursor = match.end + 1;
    });
    if (cursor < content.length) {
      parts.push(
        <span key={`${keyPrefix}-tail`}>{content.slice(cursor)}</span>
      );
    }
    return parts;
  };

  useEffect(() => {
    if (!onRegisterRef) return;
    onRegisterRef(containerRef.current);
    return () => onRegisterRef(null);
  }, [highlight.id, onRegisterRef]);

  useEffect(() => {
    const pdfHash = (highlight.pdf_hash || "").trim();
    const itemKey = (highlight.zotero_item_key || "").trim();
    if (!pdfHash && !itemKey) return;
    void warmCitationMetadata(pdfHash, itemKey).catch(() => undefined);
  }, [highlight.pdf_hash, highlight.zotero_item_key]);

  useEffect(() => {
    return () => {
      if (copyResetTimeoutRef.current !== null) {
        window.clearTimeout(copyResetTimeoutRef.current);
      }
    };
  }, []);

  const handleMouseEnter = () => {
    if (!forceHover) {
      setIsHovered(true);
    }
    const pdfHash = (highlight.pdf_hash || "").trim();
    const itemKey = (highlight.zotero_item_key || "").trim();
    if (pdfHash || itemKey) {
      void warmCitationMetadata(pdfHash, itemKey).catch(() => undefined);
    }
    onHoverChange?.(true);
  };

  const handleMouseLeave = () => {
    if (!forceHover) {
      setIsHovered(false);
    }
    onHoverChange?.(false);
  };

  const handleFocus = () => {
    if (!forceHover) {
      setIsFocused(true);
    }
    const pdfHash = (highlight.pdf_hash || "").trim();
    const itemKey = (highlight.zotero_item_key || "").trim();
    if (pdfHash || itemKey) {
      void warmCitationMetadata(pdfHash, itemKey).catch(() => undefined);
    }
  };

  const handleBlur = () => {
    if (!forceHover) {
      setIsFocused(false);
    }
  };

  const sourceTitle =
    (highlight.article || highlight.pdf_hash || highlight.sourceTerm || "").trim() || "Sin fuente";

  const isSidebar = variant === "sidebar";
  const isListLike = variant === "list" || isSidebar;
  const checkboxOffset = canCopyWithCitation
    ? isListLike
      ? "right-[64px]"
      : "right-[48px]"
    : canCopy
    ? isListLike
      ? "right-[40px]"
      : "right-[24px]"
    : isListLike
      ? "right-[16px]"
      : "right-0";
  const citationButtonOffset = isListLike ? "right-[40px]" : "right-[24px]";
  const copyButtonOffset = isListLike ? "right-[16px]" : "right-0";
  const actionCount =
    (canCopy ? 1 : 0) + (canCopyWithCitation ? 1 : 0) + (onToggleSelect ? 1 : 0);
  const actionPaddingClass =
    actionCount === 0
      ? ""
      : actionCount === 1
        ? "pr-[32px]"
        : actionCount === 2
          ? "pr-[56px]"
          : "pr-[80px]";
  const isCompact = variant === "list";

  const contentClasses = cn(
    "flex w-full flex-col bg-transparent text-left hover:bg-transparent active:bg-transparent focus:bg-transparent focus-visible:bg-transparent",
    isSidebar ? "gap-4 px-2 py-4" : isCompact ? "gap-3 px-[14px] py-[14px]" : "gap-[16px] py-[16px]",
    onSelect &&
      "touch-manipulation focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/30 focus-visible:ring-offset-2 focus-visible:ring-offset-white",
    actionPaddingClass
  );

  const handleSelect = () => {
    onSelect?.();
  };

  const handleCopy = async (event: React.MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    if (!copyText) return;
    try {
      await navigator.clipboard.writeText(copyText);
      setCopiedAction("highlight");
      if (copyResetTimeoutRef.current !== null) {
        window.clearTimeout(copyResetTimeoutRef.current);
      }
      copyResetTimeoutRef.current = window.setTimeout(() => {
        setCopiedAction(null);
        copyResetTimeoutRef.current = null;
      }, 1200);
    } catch (error) {
      console.error("[HighlightItem] Could not copy highlight text:", error);
    }
  };

  const handleCopyWithCitation = async (event: React.MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    if (!copyText) return;

    let textToCopy = copyText;
    const pdfHash = (highlight.pdf_hash || "").trim();
    const itemKey = (highlight.zotero_item_key || "").trim();
    const cachedMetadata = pdfHash
      ? sourceMetadataCache.get(pdfHash)?.metadata
      : itemKey
        ? zoteroItemMetadataCache.get(itemKey)?.metadata
        : null;

    if (cachedMetadata) {
      const citation = formatAuthorYearCitation(cachedMetadata);
      if (citation) {
        textToCopy = `${copyText} ${citation}`;
      }
    }

    try {
      await navigator.clipboard.writeText(textToCopy);
      setCopiedAction("citation");
      if (copyResetTimeoutRef.current !== null) {
        window.clearTimeout(copyResetTimeoutRef.current);
      }
      copyResetTimeoutRef.current = window.setTimeout(() => {
        setCopiedAction(null);
        copyResetTimeoutRef.current = null;
      }, 1200);
    } catch (error) {
      console.error("[HighlightItem] Could not copy highlight with citation:", error);
    }

    if ((pdfHash || itemKey) && !cachedMetadata) {
      void warmCitationMetadata(pdfHash, itemKey).catch((error) => {
        console.error("[HighlightItem] Could not fetch source metadata for citation:", error);
      });
    }
  };

  const content = (
    <>
      {showSource && (
        <div className="flex items-center">
          <div className="min-w-0 flex-1">
            {onOpenSource ? (
              <button
                type="button"
                onClick={(event) => {
                  event.stopPropagation();
                  onOpenSource();
                }}
                onMouseDown={(event) => event.stopPropagation()}
                className={cn(
                  "min-w-0 truncate text-left text-[12px] font-medium leading-[16px] transition-colors",
                  mutedTextClass,
                  "hover:text-black hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/20 focus-visible:ring-offset-2 focus-visible:ring-offset-white"
                )}
                style={{ fontFamily: "IBM Plex Sans" }}
                title="Abrir fuente"
              >
                {sourceTitle}
              </button>
            ) : (
              <p
                className={cn(
                  "min-w-0 truncate text-[12px] font-medium leading-[16px]",
                  mutedTextClass
                )}
                style={{ fontFamily: "IBM Plex Sans" }}
              >
                {sourceTitle}
              </p>
            )}
          </div>
        </div>
      )}
      <p
        className={cn(
          "whitespace-pre-wrap break-words font-normal not-italic text-black",
          isListLike ? "text-[16px] leading-[24px]" : "text-[18px] leading-[27px]"
        )}
        style={{ fontFamily: "\"Playfair Display\", serif" }}
      >
        {segments.map((segment, index) => {
          if (segment.type === "highlight") {
            return (
              <span
                key={`${segment.type}-${index}`}
                className="text-black"
                style={buildUnderlineHighlightStyle(highlightColor, 20)}
              >
                {segment.content}
              </span>
            );
          }

          return (
            <span key={`${segment.type}-${index}`} className={mutedTextClass}>
              {renderTextWithSearch(segment.content, `segment-${index}`)}
            </span>
          );
        })}
      </p>
    </>
  );

  return (
    <div
      ref={containerRef}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      onFocusCapture={handleFocus}
      onBlurCapture={handleBlur}
      onClick={onSelect ? handleSelect : undefined}
      onKeyDown={(event) => {
        if (!onSelect) return;
        if (event.target !== event.currentTarget) return;
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          handleSelect();
        }
      }}
      className={cn(
        "relative w-full bg-white",
        isSidebar
          ? "rounded-[4px]"
          : isCompact
            ? "rounded-[18px] border border-black/10 shadow-[0_6px_18px_rgba(15,23,42,0.05)]"
            : "rounded-[4px]",
        onSelect && "cursor-pointer hover:bg-white",
        onSelect &&
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/30 focus-visible:ring-offset-2 focus-visible:ring-offset-white",
        isSelected &&
          (isSidebar ? "bg-[#f5f5f5]" : isCompact ? "border-black/30 bg-[#fafafa]" : "bg-[#f3f3f3]"),
        className
      )}
      role={onSelect ? "button" : undefined}
      tabIndex={onSelect ? 0 : undefined}
    >
      <div className={contentClasses}>{content}</div>
      {canCopy && (!isSidebar || isHovering || isHighlighted) && (
        <button
          type="button"
          onClick={handleCopy}
          className={cn(
            "absolute flex items-center justify-center border border-[#e5e5e5] bg-white text-black shadow-[0px_1px_2px_rgba(0,0,0,0.1)] hover:border-black/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/30 focus-visible:ring-offset-2 focus-visible:ring-offset-white",
            isListLike ? "top-[14px] h-[18px] w-[18px] rounded-[5px]" : "top-[16px] h-[16px] w-[16px] rounded-[4px]",
            copyButtonOffset
          )}
          aria-label="Copy highlight text"
          title="Copy highlight text"
        >
          {copiedAction === "highlight" ? (
            <Check className="h-[12px] w-[12px]" strokeWidth={2.25} />
          ) : (
            <Copy className="h-[12px] w-[12px]" strokeWidth={2} />
          )}
        </button>
      )}
      {canCopyWithCitation && (!isSidebar || isHovering || isHighlighted) && (
        <button
          type="button"
          onClick={handleCopyWithCitation}
          className={cn(
            "absolute flex items-center justify-center border border-[#e5e5e5] bg-white text-black shadow-[0px_1px_2px_rgba(0,0,0,0.1)] hover:border-black/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/30 focus-visible:ring-offset-2 focus-visible:ring-offset-white",
            isListLike ? "top-[14px] h-[18px] w-[18px] rounded-[5px]" : "top-[16px] h-[16px] w-[16px] rounded-[4px]",
            citationButtonOffset
          )}
          aria-label="Copy highlight text with citation"
          title="Copy highlight text with citation"
        >
          {copiedAction === "citation" ? (
            <Check className="h-[12px] w-[12px]" strokeWidth={2.25} />
          ) : (
            <Feather className="h-[12px] w-[12px]" strokeWidth={2} />
          )}
        </button>
      )}
      {onToggleSelect && (isSidebar || isHovering || isHighlighted) && (
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation();
            onToggleSelect();
          }}
          className={cn(
            "absolute flex items-center justify-center shadow-[0px_1px_2px_rgba(0,0,0,0.1)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/30 focus-visible:ring-offset-2 focus-visible:ring-offset-white",
            isListLike ? "top-[14px] h-[18px] w-[18px] rounded-[5px]" : "top-[16px] h-[16px] w-[16px] rounded-[4px]",
            checkboxOffset,
            isSelected
              ? "bg-[#171717] p-[2px] hover:bg-black/90"
              : "border border-[#e5e5e5] bg-white hover:border-black/30"
          )}
          aria-label={isSelected ? "Deselect highlight" : "Select highlight"}
          aria-pressed={isSelected}
        >
          {isSelected && (
            <img
              src={CHECK_ICON_SRC}
              alt=""
              width={12}
              height={12}
              aria-hidden="true"
              className="h-[12px] w-[12px]"
            />
          )}
        </button>
      )}
    </div>
  );
};

export default HighlightItem;

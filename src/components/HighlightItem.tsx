import React, { useEffect, useMemo, useRef, useState } from "react";
import { Slide } from "../types";
import { cn } from "../lib/utils";
import { mapColorToHex } from "../lib/colorMap";
import {
  buildHighlightSegments,
  buildUnderlineHighlightStyle
} from "../lib/highlightSegments";

const CHECK_ICON_SRC =
  "https://www.figma.com/api/mcp/asset/ccfed63a-1fc2-441a-a019-f985decbbdf0";

export type HighlightItemProps = {
  highlight: Slide;
  variant?: "default" | "list";
  isActive?: boolean;
  isSelected?: boolean;
  forceHover?: boolean;
  showSource?: boolean;
  className?: string;
  onSelect?: () => void;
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
  className,
  onSelect,
  onToggleSelect,
  onHoverChange,
  onRegisterRef
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [isHovered, setIsHovered] = useState(false);
  const [isFocused, setIsFocused] = useState(false);

  const isSelected = Boolean(isSelectedProp);
  const isHovering = forceHover || isHovered || isFocused;
  const isHighlighted = isActive || isSelected;
  const isTextMuted = isHovering || isActive;
  const mutedTextClass = isTextMuted ? "text-black/25" : "text-black";

  const highlightColor = useMemo(() => {
    return highlight.color_hex || mapColorToHex(highlight.sourceTerm);
  }, [highlight.color_hex, highlight.sourceTerm]);

  const excerpt = highlight.embedding_text || highlight.title || "";
  const highlightText = highlight.title || "";
  const segments = useMemo(
    () => buildHighlightSegments(excerpt, highlightText, highlight.highlight_parts),
    [excerpt, highlightText, highlight.highlight_parts]
  );

  useEffect(() => {
    if (!onRegisterRef) return;
    onRegisterRef(containerRef.current);
    return () => onRegisterRef(null);
  }, [highlight.id, onRegisterRef]);

  const handleMouseEnter = () => {
    if (!forceHover) {
      setIsHovered(true);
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
  };

  const handleBlur = () => {
    if (!forceHover) {
      setIsFocused(false);
    }
  };

  const sourceTitle =
    (highlight.article || highlight.pdf_hash || highlight.sourceTerm || "").trim() || "Sin fuente";

  const checkboxOffset = variant === "list" ? "right-[16px]" : "right-0";

  const contentClasses = cn(
    "flex w-full flex-col gap-[16px] bg-transparent py-[16px] text-left hover:bg-transparent active:bg-transparent focus:bg-transparent focus-visible:bg-transparent",
    onSelect &&
      "touch-manipulation focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/30 focus-visible:ring-offset-2 focus-visible:ring-offset-white",
    onToggleSelect && "pr-[32px]",
    variant === "list" && "px-[16px]"
  );

  const content = (
    <>
      {showSource && (
        <div className="flex items-center">
          <div className="min-w-0 flex-1">
            <p
              className={cn(
                "min-w-0 truncate text-[12px] font-medium leading-[16px]",
                mutedTextClass
              )}
              style={{ fontFamily: "IBM Plex Sans" }}
            >
              {sourceTitle}
            </p>
          </div>
        </div>
      )}
      <p
        className="whitespace-pre-wrap break-words text-[18px] font-normal leading-[27px] not-italic"
        style={{ fontFamily: "\"Playfair Display\", serif" }}
      >
        {segments.map((segment, index) => (
          <span
            key={`${segment.type}-${index}`}
            className={cn(
              segment.type === "highlight" ? "text-black" : mutedTextClass
            )}
            style={
              segment.type === "highlight"
                ? buildUnderlineHighlightStyle(highlightColor, 20)
                : undefined
            }
          >
            {segment.content}
          </span>
        ))}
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
      className={cn(
        "relative w-full rounded-[4px] bg-white",
        onSelect && "hover:bg-white",
        isSelected && "bg-[#f3f3f3]",
        className
      )}
    >
      {onSelect ? (
        <button
          type="button"
          onClick={onSelect}
          onFocus={handleFocus}
          onBlur={handleBlur}
          className={contentClasses}
        >
          {content}
        </button>
      ) : (
        <div className={contentClasses}>{content}</div>
      )}
      {onToggleSelect && (isHovering || isHighlighted) && (
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation();
            onToggleSelect();
          }}
          className={cn(
            "absolute top-[16px] flex h-[16px] w-[16px] items-center justify-center rounded-[4px] shadow-[0px_1px_2px_rgba(0,0,0,0.1)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/30 focus-visible:ring-offset-2 focus-visible:ring-offset-white",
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

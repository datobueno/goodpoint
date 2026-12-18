import React from "react";
import { Slide } from "../types";
import { cn } from "../lib/utils";
import { HighlightItem } from "./HighlightItem";

type SourceHighlightListProps = {
  highlights: Slide[];
  activeHighlightId?: string | null;
  selectedHighlightIds?: string[];
  onSelectHighlight?: (highlightId: string) => void;
  onOpenHighlightSource?: (highlight: Slide) => void;
  onToggleSelectHighlight?: (highlightId: string) => void;
  onHoverHighlight?: (highlightId: string | null) => void;
  onRegisterItemRef?: (highlightId: string, node: HTMLDivElement | null) => void;
  showCount?: boolean;
  className?: string;
};

export const SourceHighlightList: React.FC<SourceHighlightListProps> = ({
  highlights,
  activeHighlightId,
  selectedHighlightIds = [],
  onSelectHighlight,
  onOpenHighlightSource,
  onToggleSelectHighlight,
  onHoverHighlight,
  onRegisterItemRef,
  showCount = true,
  className
}) => (
  <div className={cn("w-full", className)}>
    {showCount && (
      <p
        className="text-[12px] font-medium leading-[16px] text-black"
        style={{ fontFamily: "IBM Plex Sans" }}
      >
        {highlights.length} highlights
      </p>
    )}
    <div className={cn("flex flex-col", showCount ? "mt-4 gap-3" : "gap-0")}>
      {highlights.map((highlight) => (
        <HighlightItem
          key={highlight.id}
          highlight={highlight}
          variant="sidebar"
          isActive={selectedHighlightIds.includes(highlight.id) || highlight.id === activeHighlightId}
          isSelected={selectedHighlightIds.includes(highlight.id)}
          onSelect={onSelectHighlight ? () => onSelectHighlight(highlight.id) : undefined}
          onOpenSource={onOpenHighlightSource ? () => onOpenHighlightSource(highlight) : undefined}
          onToggleSelect={
            onToggleSelectHighlight
              ? () => onToggleSelectHighlight(highlight.id)
              : undefined
          }
          onHoverChange={
            onHoverHighlight
              ? (isHovered) => onHoverHighlight(isHovered ? highlight.id : null)
              : undefined
          }
          onRegisterRef={
            onRegisterItemRef
              ? (node) => onRegisterItemRef(highlight.id, node)
              : undefined
          }
        />
      ))}
    </div>
  </div>
);

export default SourceHighlightList;

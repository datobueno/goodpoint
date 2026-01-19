import React, { useMemo, useState } from "react";
import { cn } from "../lib/utils";
import { HighlightCluster as HighlightClusterType, Slide } from "../types";
import { ClusterHeader } from "./ClusterHeader";
import { ContentList } from "./ContentList";
import { HighlightItem } from "./HighlightItem";

type HighlightClusterProps = {
  cluster: HighlightClusterType;
  highlights: Slide[];
  isExpanded?: boolean;
  isActive?: boolean;
  activeHighlightId?: string | null;
  selectedHighlightIds?: string[];
  draggingHighlightId?: string | null;
  draggingClusterId?: string | null;
  draggingHighlight?: Slide | null;
  dropTargetHighlightId?: string | null;
  onToggle?: () => void;
  onDropHighlight?: () => void;
  onSelectHighlight?: (highlightId: string) => void;
  onToggleSelectHighlight?: (highlightId: string) => void;
  onRegisterHighlightRef?: (highlightId: string, node: HTMLDivElement | null) => void;
  onDragStartHighlight?: (highlight: Slide, event: React.DragEvent<HTMLDivElement>) => void;
  onDragEndHighlight?: () => void;
  onDragOverHighlight?: (highlightId: string) => void;
  onDragLeaveHighlight?: (highlightId: string) => void;
  onDropOnHighlight?: (highlightId: string, clusterId: string) => void;
  className?: string;
  
  // Reordenamiento con ContentList
  enableDragReorder?: boolean;
  onReorderHighlights?: (newHighlights: Slide[]) => void;
};

const MAX_PREVIEW = 6;
const CARD_HEIGHT = 192;

const getStackOffset = (index: number, total: number) => {
  if (total <= 1) return 0;
  if (total <= 2) return index * 16;
  if (total <= 4) return index * 16;
  const denseOffsets = [0, 8, 24, 40, 56, 72];
  return denseOffsets[Math.min(index, denseOffsets.length - 1)];
};

export const HighlightCluster: React.FC<HighlightClusterProps> = ({
  cluster,
  highlights,
  isExpanded = false,
  isActive = false,
  activeHighlightId,
  selectedHighlightIds = [],
  draggingHighlightId,
  draggingClusterId,
  draggingHighlight,
  dropTargetHighlightId,
  onToggle,
  onDropHighlight,
  onSelectHighlight,
  onToggleSelectHighlight,
  onRegisterHighlightRef,
  onDragStartHighlight,
  onDragEndHighlight,
  onDragOverHighlight,
  onDragLeaveHighlight,
  onDropOnHighlight,
  enableDragReorder = false,
  onReorderHighlights,
  className,
}) => {
  const [isDragOver, setIsDragOver] = useState(false);
  const previewHighlights = highlights.slice(0, MAX_PREVIEW);
  const stackHeight =
    previewHighlights.length > 0
      ? getStackOffset(previewHighlights.length - 1, previewHighlights.length) + CARD_HEIGHT
      : CARD_HEIGHT;
  const activeIndex =
    activeHighlightId
      ? highlights.findIndex((highlight) => highlight.id === activeHighlightId)
      : null;
  const isDragOut =
    isExpanded &&
    draggingClusterId === cluster.id &&
    Boolean(draggingHighlightId) &&
    (!dropTargetHighlightId ||
      !highlights.some((highlight) => highlight.id === dropTargetHighlightId));

  const handleDragOver = (event: React.DragEvent<HTMLDivElement>) => {
    if (!draggingHighlightId) return;
    event.preventDefault();
    event.stopPropagation();
    setIsDragOver(true);
  };

  const handleDragLeave = (event: React.DragEvent<HTMLDivElement>) => {
    event.stopPropagation();
    setIsDragOver(false);
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    if (!draggingHighlightId) return;
    event.preventDefault();
    event.stopPropagation();
    setIsDragOver(false);
    onDropHighlight?.();
  };

  return (
    <div
      className={cn(
        "relative flex w-full flex-col transition-shadow",
        isExpanded
          ? "gap-[8px] border-l border-black pl-[8px]"
          : "px-[16px] py-[16px]",
        !isExpanded && isDragOver && "shadow-[0_12px_24px_rgba(0,0,0,0.12)]",
        isExpanded && (isDragOut || isDragOver) && "border-l-2 border-black shadow-[0_12px_24px_rgba(0,0,0,0.12)]",
        className
      )}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      <ClusterHeader
        name={cluster.name}
        count={highlights.length}
        color={cluster.color || "#D1D1D1"}
        isActive={isActive}
        isExpanded={isExpanded}
        onToggle={onToggle}
      />
      <div
        className={cn(
          "grid transition-[grid-template-rows,opacity,margin] duration-[300ms] ease-in-out",
          isExpanded
            ? "mt-0 grid-rows-[0fr] opacity-0 pointer-events-none"
            : "mt-[16px] grid-rows-[1fr] opacity-100"
        )}
      >
        <div className="min-h-0 overflow-hidden">
          <div className="relative" style={{ height: stackHeight }}>
            {previewHighlights.length === 0 ? (
              <div className="flex h-[192px] items-center justify-center rounded-[4px] border border-dashed border-[#d9d9d9] bg-white text-[12px] text-[#919191]">
                No highlights yet
              </div>
            ) : (
              <div className="absolute inset-0">
                {previewHighlights.map((highlight, index) => {
                  const offset = getStackOffset(index, previewHighlights.length);
                  const isDropTarget =
                    dropTargetHighlightId === highlight.id &&
                    draggingHighlightId !== highlight.id;
                  return (
                    <div
                      key={highlight.id}
                      className="absolute left-0 right-0"
                      style={{ top: offset, zIndex: previewHighlights.length - index }}
                    >
                      <HighlightItem
                        highlight={highlight}
                        variant="card"
                        isPreview
                        isDragging={draggingHighlightId === highlight.id}
                        isDropTarget={isDropTarget}
                        dragPreviewHighlight={draggingHighlight ?? null}
                        onDragOverHighlight={() => onDragOverHighlight?.(highlight.id)}
                        onDragLeaveHighlight={() => onDragLeaveHighlight?.(highlight.id)}
                        onDropOnHighlight={() => onDropOnHighlight?.(highlight.id, cluster.id)}
                      />
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      </div>
      <div
        className={cn(
          "grid transition-[grid-template-rows,opacity,margin] duration-[300ms] ease-in-out",
          isExpanded
            ? "mt-[8px] grid-rows-[1fr] opacity-100"
            : "mt-0 grid-rows-[0fr] opacity-0 pointer-events-none"
        )}
      >
        <div className="min-h-0 overflow-hidden">
          {highlights.length === 0 ? (
            <div className="flex h-[192px] items-center justify-center rounded-[4px] border border-dashed border-[#d9d9d9] bg-white text-[12px] text-[#919191]">
              No highlights yet
            </div>
          ) : (
            <ContentList
              variant="default"
              className="w-full min-w-0 max-w-none rounded-none bg-transparent gap-[8px]"
              enableDragReorder={enableDragReorder}
              onReorder={onReorderHighlights ? (newOrder) => {
                const newHighlights = newOrder.map((item: any) => item.props.highlight);
                onReorderHighlights(newHighlights);
              } : undefined}
            >
              {highlights.map((highlight) => {
                const isDropTarget =
                  dropTargetHighlightId === highlight.id &&
                  draggingHighlightId !== highlight.id;
                const isMuted = isDragOut && draggingHighlightId !== highlight.id;
                const isSelected = selectedHighlightIds.includes(highlight.id);
                const isHighlightActive = isSelected || highlight.id === activeHighlightId;
                
                return (
                  <HighlightItem
                    key={highlight.id}
                    highlight={highlight}
                    variant="list"
                    isActive={isHighlightActive}
                    isDragging={draggingHighlightId === highlight.id}
                    isDropTarget={isDropTarget}
                    dragPreviewHighlight={draggingHighlight ?? null}
                    className={isMuted ? "opacity-25" : undefined}
                    onSelect={() => onSelectHighlight?.(highlight.id)}
                    onToggleSelect={
                      onToggleSelectHighlight
                        ? () => onToggleSelectHighlight(highlight.id)
                        : undefined
                    }
                    onRegisterRef={
                      onRegisterHighlightRef
                        ? (node) => onRegisterHighlightRef(highlight.id, node)
                        : undefined
                    }
                    onDragStart={(event) => onDragStartHighlight?.(highlight, event)}
                    onDragEnd={onDragEndHighlight}
                    onDragOverHighlight={() => onDragOverHighlight?.(highlight.id)}
                    onDragLeaveHighlight={() => onDragLeaveHighlight?.(highlight.id)}
                    onDropOnHighlight={() => onDropOnHighlight?.(highlight.id, cluster.id)}
                  />
                );
              })}
            </ContentList>
          )}
        </div>
      </div>
    </div>
  );
};

export default HighlightCluster;

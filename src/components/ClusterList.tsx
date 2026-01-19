import React from "react";
import { cn } from "../lib/utils";
import { HighlightCluster, Slide } from "../types";
import { HighlightCluster as HighlightClusterComponent } from "./HighlightCluster";
import { HighlightItem } from "./HighlightItem";
import { ContentList } from "./ContentList";

type ClusterListItem =
  | { type: "cluster"; cluster: HighlightCluster; highlights: Slide[] }
  | { type: "highlight"; highlight: Slide };

type ClusterListProps = {
  items: ClusterListItem[];
  activeClusterId?: string | null;
  activeHighlightId?: string | null;
  expandedClusterIds?: Set<string>;
  draggingHighlightId?: string | null;
  draggingClusterId?: string | null;
  draggingHighlight?: Slide | null;
  dropTargetHighlightId?: string | null;
  onToggleCluster?: (clusterId: string) => void;
  onSelectCluster?: (clusterId: string | null) => void;
  onSelectHighlight?: (highlightId: string, clusterId?: string | null) => void;
  onRegisterHighlightRef?: (highlightId: string, node: HTMLDivElement | null) => void;
  onDragStartHighlight?: (highlight: Slide, clusterId?: string | null, event?: React.DragEvent<HTMLDivElement>) => void;
  onDragEndHighlight?: () => void;
  onDropOnCluster?: (clusterId: string) => void;
  onDropUnclustered?: () => void;
  onHighlightDragOver?: (highlightId: string) => void;
  onHighlightDragLeave?: (highlightId: string) => void;
  onDropOnHighlight?: (highlightId: string, clusterId: string | null) => void;
  className?: string;
};

export const ClusterList: React.FC<ClusterListProps> = ({
  items,
  activeClusterId,
  activeHighlightId,
  expandedClusterIds,
  draggingHighlightId,
  draggingClusterId,
  draggingHighlight,
  dropTargetHighlightId,
  onToggleCluster,
  onSelectCluster,
  onSelectHighlight,
  onRegisterHighlightRef,
  onDragStartHighlight,
  onDragEndHighlight,
  onDropOnCluster,
  onDropUnclustered,
  onHighlightDragOver,
  onHighlightDragLeave,
  onDropOnHighlight,
  className
}) => {
  const canDropUnclustered = Boolean(draggingHighlightId && draggingClusterId);
  const activeIndex = items.findIndex((item) =>
    item.type === "cluster"
      ? item.cluster.id === activeClusterId
      : item.highlight.id === activeHighlightId
  );
  const resolvedActiveIndex = activeIndex === -1 ? null : activeIndex;

  const handleListDragOver = (event: React.DragEvent<HTMLDivElement>) => {
    if (!canDropUnclustered) return;
    event.preventDefault();
  };

  const handleListDrop = (event: React.DragEvent<HTMLDivElement>) => {
    if (!canDropUnclustered) return;
    event.preventDefault();
    onDropUnclustered?.();
  };

  return (
    <ContentList
      variant="default"
      activeIndex={resolvedActiveIndex}
      className={cn("w-full min-w-0 max-w-none rounded-none bg-transparent gap-[24px]", className)}
      onDragOver={handleListDragOver}
      onDrop={handleListDrop}
    >
      {items.map((item) =>
        item.type === "cluster" ? (
          <HighlightClusterComponent
            key={`cluster-${item.cluster.id}`}
            cluster={item.cluster}
            highlights={item.highlights}
            isExpanded={expandedClusterIds?.has(item.cluster.id) ?? false}
            isActive={activeClusterId === item.cluster.id}
            activeHighlightId={activeHighlightId}
            draggingHighlightId={draggingHighlightId}
            draggingClusterId={draggingClusterId}
            draggingHighlight={draggingHighlight}
            dropTargetHighlightId={dropTargetHighlightId}
            onToggle={() => {
              onToggleCluster?.(item.cluster.id);
              onSelectCluster?.(item.cluster.id);
            }}
            onDropHighlight={() => onDropOnCluster?.(item.cluster.id)}
            onSelectHighlight={(highlightId) => onSelectHighlight?.(highlightId, item.cluster.id)}
            onRegisterHighlightRef={onRegisterHighlightRef}
            onDragStartHighlight={(highlight, event) => onDragStartHighlight?.(highlight, item.cluster.id, event)}
            onDragEndHighlight={onDragEndHighlight}
            onDragOverHighlight={(highlightId) => onHighlightDragOver?.(highlightId)}
            onDragLeaveHighlight={(highlightId) => onHighlightDragLeave?.(highlightId)}
            onDropOnHighlight={(highlightId) => onDropOnHighlight?.(highlightId, item.cluster.id)}
          />
        ) : (
          <HighlightItem
            key={`highlight-${item.highlight.id}`}
            highlight={item.highlight}
            variant="list"
            isActive={item.highlight.id === activeHighlightId}
            isDragging={draggingHighlightId === item.highlight.id}
            isDropTarget={
              dropTargetHighlightId === item.highlight.id &&
              draggingHighlightId !== item.highlight.id
            }
            dragPreviewHighlight={draggingHighlight ?? undefined}
            onSelect={() => onSelectHighlight?.(item.highlight.id, null)}
            onRegisterRef={
              onRegisterHighlightRef
                ? (node) => onRegisterHighlightRef(item.highlight.id, node)
                : undefined
            }
            onDragStart={(event) => onDragStartHighlight?.(item.highlight, null, event)}
            onDragEnd={onDragEndHighlight}
            onDragOverHighlight={() => onHighlightDragOver?.(item.highlight.id)}
            onDragLeaveHighlight={() => onHighlightDragLeave?.(item.highlight.id)}
            onDropOnHighlight={() => onDropOnHighlight?.(item.highlight.id, null)}
          />
        )
      )}
    </ContentList>
  );
};

export default ClusterList;

import React, { useEffect, useMemo, useState } from "react";
import {
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { cn } from "../lib/utils";
import type { HighlightCluster as HighlightClusterType, Slide } from "../types";
import { ClusterHeader } from "./ClusterHeader";
import { HighlightItem } from "./HighlightItem";
import { FindRelatedArticlesButton } from "./FindRelatedArticlesButton";
import { ArxivResponse } from "../lib/api";

const STACK_SMALL_SRC =
  "https://www.figma.com/api/mcp/asset/2893aaf1-c0a1-4847-8ad8-dba1e49b9729";
const STACK_LARGE_SRC =
  "https://www.figma.com/api/mcp/asset/6968e329-247e-4817-993f-e3fef306f397";
const STACK_HOVER_SRC =
  "https://www.figma.com/api/mcp/asset/b58ea439-2b90-44c9-98b5-694432881bb4";

type HighlightClusterProps = {
  cluster: HighlightClusterType;
  highlights: Slide[];
  isExpanded?: boolean;
  activeHighlightId?: string | null;
  selectedHighlightIds?: string[];
  enableDragReorder?: boolean;
  className?: string;
  searchQuery?: string;
  onToggle?: () => void;
  onSelectHighlight?: (highlightId: string) => void;
  onOpenHighlightSource?: (highlight: Slide) => void;
  onToggleSelectHighlight?: (highlightId: string) => void;
  onRemoveHighlight?: (clusterId: string, highlightIds: string[]) => void;
  onReorderHighlights?: (nextHighlights: Slide[]) => void;
  onRegisterHighlightRef?: (highlightId: string, node: HTMLDivElement | null) => void;
  /** Callback when arXiv results are fetched for this cluster */
  onArxivResults?: (results: ArxivResponse) => void;
  /** Callback when arXiv search fails */
  onArxivError?: (error: string) => void;
};

type SortableItemProps = {
  id: string;
  className?: string;
  children: React.ReactNode;
};

const SortableItem: React.FC<SortableItemProps> = ({ id, className, children }) => {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id });

  const style = isDragging
    ? {
        transform: CSS.Transform.toString(transform),
        transition
      }
    : undefined;

  const inertProps = isDragging
    ? ({ inert: "" } as React.HTMLAttributes<HTMLDivElement>)
    : {};

  return (
    <div
      ref={setNodeRef}
      style={style}
      className={cn(
        "touch-manipulation hover:bg-black/[0.02] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/20 focus-visible:ring-offset-2 focus-visible:ring-offset-white",
        isDragging && "opacity-60 select-none",
        className
      )}
      {...inertProps}
      {...attributes}
      {...listeners}
    >
      {children}
    </div>
  );
};

export const HighlightCluster: React.FC<HighlightClusterProps> = ({
  cluster,
  highlights,
  isExpanded = false,
  activeHighlightId,
  selectedHighlightIds = [],
  enableDragReorder = false,
  className,
  searchQuery = "",
  onToggle,
  onSelectHighlight,
  onOpenHighlightSource,
  onToggleSelectHighlight,
  onRemoveHighlight,
  onReorderHighlights,
  onRegisterHighlightRef,
  onArxivResults,
  onArxivError
}) => {
  const [isHovered, setIsHovered] = useState(false);

  const highlightIds = useMemo(() => highlights.map((item) => item.id), [highlights]);
  const [orderedIds, setOrderedIds] = useState<string[]>(highlightIds);
  const prevHighlightIdsRef = React.useRef<string[]>(highlightIds);

  useEffect(() => {
    const prevHighlightIds = prevHighlightIdsRef.current;
    const orderChanged =
      prevHighlightIds.length !== highlightIds.length ||
      prevHighlightIds.some((id, index) => id !== highlightIds[index]);
    prevHighlightIdsRef.current = highlightIds;
    setOrderedIds((prev) => {
      if (orderChanged) {
        return highlightIds;
      }
      const kept = prev.filter((id) => highlightIds.includes(id));
      const additions = highlightIds.filter((id) => !kept.includes(id));
      return [...kept, ...additions];
    });
  }, [highlightIds]);

  const highlightById = useMemo(() => {
    return new Map(highlights.map((item) => [item.id, item]));
  }, [highlights]);

  const orderedHighlights = useMemo(() => {
    return orderedIds
      .map((id) => highlightById.get(id))
      .filter(Boolean) as Slide[];
  }, [orderedIds, highlightById]);

  const displayHighlights = enableDragReorder ? orderedHighlights : highlights;
  const previewHighlight = displayHighlights[0];
  const count = cluster.count ?? highlights.length;
  const hasMany = count >= 5;

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );

  const droppableId = `cluster-list:${cluster.id}`;

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over) {
      onRemoveHighlight?.(cluster.id, [String(active.id)]);
      return;
    }
    const overId = String(over.id);
    const isOverClusterList = overId === droppableId || orderedIds.includes(overId);
    if (!isOverClusterList) {
      onRemoveHighlight?.(cluster.id, [String(active.id)]);
      return;
    }
    if (overId === droppableId) return;
    if (active.id === over.id) return;
    const oldIndex = orderedIds.indexOf(String(active.id));
    const newIndex = orderedIds.indexOf(String(over.id));
    if (oldIndex === -1 || newIndex === -1) return;
    const nextIds = arrayMove(orderedIds, oldIndex, newIndex);
    setOrderedIds(nextIds);
    if (onReorderHighlights) {
      const nextHighlights = nextIds
        .map((id) => highlightById.get(id))
        .filter(Boolean) as Slide[];
      onReorderHighlights(nextHighlights);
    }
  };

  const headerPadding = isExpanded ? "pl-[16px]" : hasMany ? "pr-[40px]" : "pr-[48px]";
  const stackImage = isHovered && !isExpanded ? STACK_HOVER_SRC : hasMany ? STACK_LARGE_SRC : STACK_SMALL_SRC;
  const stackImageHeight = hasMany || (isHovered && !isExpanded) ? 24 : 8;
  const stackContainerClass = "h-[24px]";
  const stackImageClass = stackImageHeight === 24 ? "h-[24px]" : "h-[8px]";

  // arXiv: collect highlight texts for cluster search (PRD-0905)
  const clusterHighlightTexts = useMemo(() => {
    return highlights
      .map((h) => h.title || "")
      .filter(Boolean);
  }, [highlights]);

  const renderHighlight = (highlight: Slide, classNameOverride?: string, forceHover?: boolean) => {
    const isSelected = selectedHighlightIds.includes(highlight.id);
    return (
    <HighlightItem
      key={highlight.id}
      highlight={highlight}
      variant="list"
      isActive={isSelected || highlight.id === activeHighlightId}
      isSelected={isSelected}
      forceHover={forceHover}
      searchQuery={searchQuery}
      onSelect={onSelectHighlight ? () => onSelectHighlight(highlight.id) : undefined}
      onOpenSource={onOpenHighlightSource ? () => onOpenHighlightSource(highlight) : undefined}
      onToggleSelect={
        onToggleSelectHighlight ? () => onToggleSelectHighlight(highlight.id) : undefined
      }
      onRegisterRef={
        onRegisterHighlightRef ? (node) => onRegisterHighlightRef(highlight.id, node) : undefined
      }
      className={classNameOverride}
    />
    );
  };

  const renderHighlightsList = () => {
    if (!enableDragReorder) {
      return displayHighlights.map((item) =>
        renderHighlight(item, "w-full pl-[16px] pr-[32px]")
      );
    }

    const ClusterDroppableList: React.FC<{ children: React.ReactNode }> = ({ children }) => {
      const { setNodeRef } = useDroppable({ id: droppableId });
      return (
        <div ref={setNodeRef} className="flex flex-col gap-[8px]">
          {children}
        </div>
      );
    };

    return (
      <DndContext sensors={sensors} onDragEnd={handleDragEnd}>
        <SortableContext items={orderedIds} strategy={verticalListSortingStrategy}>
          <ClusterDroppableList>
            {orderedHighlights.map((item) => (
              <SortableItem key={item.id} id={item.id}>
                {renderHighlight(item, "w-full pl-[16px] pr-[32px]")}
              </SortableItem>
            ))}
          </ClusterDroppableList>
        </SortableContext>
      </DndContext>
    );
  };

  return (
    <div
      className={cn(
        "flex w-full flex-col gap-[8px]",
        isExpanded ? "items-start border-l border-black" : "items-end",
        className
      )}
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
    >
      <ClusterHeader
        name={cluster.name}
        count={count}
        isExpanded={isExpanded}
        onToggle={onToggle}
        className={headerPadding}
      />
      {isExpanded ? (
        <div className="flex w-full flex-col gap-[8px]">
          {renderHighlightsList()}
          {onArxivResults && (
            <div className="pl-[16px] pt-[8px]">
              <FindRelatedArticlesButton
                highlightTexts={clusterHighlightTexts}
                onResults={onArxivResults}
                onError={onArxivError}
                variant="outline"
                size="sm"
              />
            </div>
          )}
        </div>
      ) : (
        previewHighlight && (
          <div className="flex w-full flex-col items-end">
            {renderHighlight(
              previewHighlight,
              cn("w-full", hasMany ? "pr-[40px]" : "pr-[48px]"),
              isHovered
            )}
            <div className={cn("relative w-full", stackContainerClass)}>
              <div className="absolute inset-x-0 top-0">
                <img
                  className={cn("block w-full", stackImageClass)}
                  alt=""
                  aria-hidden="true"
                  src={stackImage}
                  width={448}
                  height={stackImageHeight}
                />
              </div>
            </div>
          </div>
        )
      )}
    </div>
  );
};

export default HighlightCluster;

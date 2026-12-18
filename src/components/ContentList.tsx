import React, { useEffect, useMemo, useState } from "react";
import {
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { ChevronRight } from "lucide-react";
import { cn } from "../lib/utils";
import type { HighlightCluster as HighlightClusterType, Slide } from "../types";
import type { DocumentOutlineNode } from "../lib/api";
import { HighlightItem } from "./HighlightItem";
import { HighlightCluster } from "./HighlightCluster";
import type { ArxivResponse } from "../lib/api";
import { Badge } from "./ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./ui/card";
import { Button } from "./ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "./ui/collapsible";

type ContentListVariant = "default" | "drag" | "clusterActive";

type ContentItem =
  | { id: string; type: "highlight"; highlight: Slide }
  | { id: string; type: "cluster"; cluster: HighlightClusterType; highlights: Slide[] };

type SourceGroup<T> = {
  key: string;
  label: string;
  items: T[];
};

type ContentListProps = {
  variant?: ContentListVariant;
  className?: string;
  children?: React.ReactNode;
  fullWidth?: boolean;
  slotCount?: number;
  showDragPreview?: boolean;
  slotLabel?: string;
  activeIndex?: number;
  enableClustering?: boolean;
  enableDragReorder?: boolean;
  enableKeyboardNavigation?: boolean;
  scrollOffset?: number;
  dragDropGapHeight?: number;
  dragGapAnimationDuration?: number;
  clusters?: HighlightClusterType[];
  highlights?: Slide[];
  searchQuery?: string;
  activeHighlightId?: string | null;
  selectedHighlightIds?: string[];
  onSelectHighlight?: (highlightId: string) => void;
  onOpenHighlightSource?: (highlight: Slide) => void;
  onToggleSelectHighlight?: (highlightId: string) => void;
  onAssignHighlight?: (clusterId: string, highlightIds: string[]) => void;
  onRemoveHighlight?: (clusterId: string, highlightIds: string[]) => void;
  onCreateClusterWithHighlights?: (highlightIds: string[], anchorHighlightId?: string) => void;
  onReorder?: (newOrder: React.ReactNode[]) => void;
  onRegisterHighlightRef?: (highlightId: string, node: HTMLDivElement | null) => void;
  /** Callback when arXiv results are fetched from a cluster */
  onArxivResults?: (results: ArxivResponse) => void;
  /** Callback when arXiv search fails from a cluster */
  onArxivError?: (error: string) => void;
  outlineMode?: boolean;
  outlineItems?: DocumentOutlineNode[];
  outlineScopeLabel?: string;
  outlineLoading?: boolean;
  outlineError?: string | null;
  outlineApproximate?: boolean;
  outlineSourceDocumentCount?: number | null;
  outlineEmptyMessage?: string;
  onOpenOutlineItem?: (item: DocumentOutlineNode) => void;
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

const getContentItemSource = (item: ContentItem) => {
  if (item.type === "highlight") {
    const label = (item.highlight.article || "").trim();
    return {
      key: label || item.highlight.pdf_hash || "unknown",
      label: label || item.highlight.pdf_hash || "Sin fuente"
    };
  }

  const labels = Array.from(
    new Set(item.highlights.map((highlight) => (highlight.article || "").trim()).filter(Boolean))
  );
  if (labels.length === 1) {
    return {
      key: labels[0],
      label: labels[0]
    };
  }
  if (labels.length > 1) {
    return {
      key: `mixed:${item.cluster.id}`,
      label: "Varias fuentes"
    };
  }
  const fallbackHash = item.highlights[0]?.pdf_hash || item.cluster.id;
  return {
    key: fallbackHash,
    label: fallbackHash || "Sin fuente"
  };
};

const groupSequentialItems = <T,>(
  items: T[],
  getGroup: (item: T) => { key: string; label: string }
): SourceGroup<T>[] =>
  items.reduce<SourceGroup<T>[]>((acc, item) => {
    const group = getGroup(item);
    const existing = acc.find((entry) => entry.key === group.key);
    if (existing) {
      existing.items.push(item);
      return acc;
    }
    acc.push({
      key: group.key,
      label: group.label,
      items: [item]
    });
    return acc;
  }, []);

export const ContentList: React.FC<ContentListProps> = ({
  variant = "default",
  className,
  children,
  fullWidth = false,
  slotCount = 3,
  showDragPreview = false,
  slotLabel = "SLOT",
  enableClustering = false,
  enableDragReorder = false,
  dragDropGapHeight = 10,
  dragGapAnimationDuration = 180,
  clusters = [],
  highlights = [],
  searchQuery = "",
  activeHighlightId,
  selectedHighlightIds = [],
  onSelectHighlight,
  onOpenHighlightSource,
  onToggleSelectHighlight,
  onAssignHighlight,
  onRemoveHighlight,
  onCreateClusterWithHighlights,
  onReorder,
  onRegisterHighlightRef,
  onArxivResults,
  onArxivError,
  outlineMode = false,
  outlineItems = [],
  outlineScopeLabel,
  outlineLoading = false,
  outlineError = null,
  outlineApproximate = false,
  outlineSourceDocumentCount = null,
  outlineEmptyMessage,
  onOpenOutlineItem
}) => {
  const clusterById = useMemo(
    () => new Map(clusters.map((cluster) => [cluster.id, cluster])),
    [clusters]
  );

  const items = useMemo<ContentItem[]>(() => {
    if (!highlights.length) return [];
    if (!enableClustering) {
      return highlights.map((highlight) => ({
        id: `highlight:${highlight.id}`,
        type: "highlight",
        highlight
      }));
    }

    const clusterHighlights = new Map<string, Slide[]>();
    highlights.forEach((highlight) => {
      if (!highlight.clusterId) return;
      const list = clusterHighlights.get(highlight.clusterId) ?? [];
      list.push(highlight);
      clusterHighlights.set(highlight.clusterId, list);
    });

    const seenClusters = new Set<string>();
    const ordered: ContentItem[] = [];

    highlights.forEach((highlight) => {
      if (highlight.clusterId) {
        if (seenClusters.has(highlight.clusterId)) return;
        const cluster =
          clusterById.get(highlight.clusterId) || ({
            id: highlight.clusterId,
            name: highlight.clusterName || "Add name",
            color: highlight.clusterColor || "#D1D1D1"
          } as HighlightClusterType);
        ordered.push({
          id: `cluster:${cluster.id}`,
          type: "cluster",
          cluster,
          highlights: clusterHighlights.get(highlight.clusterId) ?? []
        });
        seenClusters.add(highlight.clusterId);
        return;
      }
      ordered.push({
        id: `highlight:${highlight.id}`,
        type: "highlight",
        highlight
      });
    });

    return ordered;
  }, [highlights, enableClustering, clusterById]);

  const [expandedClusters, setExpandedClusters] = useState<Set<string>>(new Set());
  const [openContentGroups, setOpenContentGroups] = useState<Set<string>>(new Set());
  const [openOutlineGroups, setOpenOutlineGroups] = useState<Set<string>>(new Set());
  const prevContentGroupKeysRef = React.useRef<string[]>([]);
  const prevOutlineGroupKeysRef = React.useRef<string[]>([]);

  useEffect(() => {
    if (!activeHighlightId) return;
    const activeHighlight = highlights.find((item) => item.id === activeHighlightId);
    if (!activeHighlight?.clusterId) return;
    setExpandedClusters((prev) => {
      if (prev.has(activeHighlight.clusterId!)) return prev;
      const next = new Set(prev);
      next.add(activeHighlight.clusterId!);
      return next;
    });
  }, [activeHighlightId, highlights]);

  useEffect(() => {
    setExpandedClusters((prev) => {
      if (!prev.size) return prev;
      const next = new Set<string>();
      prev.forEach((id) => {
        if (clusterById.has(id)) {
          next.add(id);
        }
      });
      return next;
    });
  }, [clusterById]);

  const itemIds = useMemo(() => items.map((item) => item.id), [items]);
  const [orderedIds, setOrderedIds] = useState(itemIds);
  const prevItemIdsRef = React.useRef<string[]>(itemIds);

  useEffect(() => {
    const prevItemIds = prevItemIdsRef.current;
    const orderChanged =
      prevItemIds.length !== itemIds.length ||
      prevItemIds.some((id, index) => id !== itemIds[index]);
    prevItemIdsRef.current = itemIds;
    setOrderedIds((prev) => {
      if (orderChanged) {
        return itemIds;
      }
      const kept = prev.filter((id) => itemIds.includes(id));
      const additions = itemIds.filter((id) => !kept.includes(id));
      return [...kept, ...additions];
    });
  }, [itemIds]);

  const itemsById = useMemo(() => {
    return new Map(items.map((item) => [item.id, item]));
  }, [items]);

  const draggableHighlightIds = useMemo(() => {
    return new Set(
      items
        .filter((item) => item.type === "highlight")
        .map((item) => (item.type === "highlight" ? item.highlight.id : ""))
        .filter(Boolean)
    );
  }, [items]);

  const parseToken = (token: string) => {
    if (token.startsWith("highlight:")) {
      return { type: "highlight" as const, id: token.replace("highlight:", "") };
    }
    if (token.startsWith("cluster:")) {
      return { type: "cluster" as const, id: token.replace("cluster:", "") };
    }
    return null;
  };

  const dragStartPointRef = React.useRef<{ x: number; y: number } | null>(null);
  const dragOffsetRef = React.useRef<{ x: number; y: number } | null>(null);
  const dragStartRectRef = React.useRef<{ left: number; top: number } | null>(null);
  const [dropIndicatorIndex, setDropIndicatorIndex] = useState<number | null>(null);
  const [clusterTargetId, setClusterTargetId] = useState<string | null>(null);
  const clusterTargetIdRef = React.useRef<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [dragGapSize, setDragGapSize] = useState<number | null>(null);

  const getClientPoint = (event: Event | null) => {
    if (!event) return null;
    if ("touches" in event) {
      const touchEvent = event as TouchEvent;
      const firstTouch = touchEvent.touches.item(0);
      if (firstTouch) {
        return { x: firstTouch.clientX, y: firstTouch.clientY };
      }
    }
    if ("changedTouches" in event) {
      const touchEvent = event as TouchEvent;
      const firstChangedTouch = touchEvent.changedTouches.item(0);
      if (firstChangedTouch) {
        return { x: firstChangedTouch.clientX, y: firstChangedTouch.clientY };
      }
    }
    if ("clientX" in event && "clientY" in event) {
      const pointer = event as MouseEvent;
      return { x: pointer.clientX, y: pointer.clientY };
    }
    return null;
  };

  const handleDragStart = (event: DragStartEvent) => {
    const startPoint = getClientPoint(event.activatorEvent);
    const startRect = event.active.rect.current.initial;
    if (startPoint) {
      dragStartPointRef.current = startPoint;
      if (startRect) {
        dragOffsetRef.current = {
          x: startPoint.x - startRect.left,
          y: startPoint.y - startRect.top
        };
        dragStartRectRef.current = { left: startRect.left, top: startRect.top };
        setDragGapSize(startRect.height);
      }
    }
    setIsDragging(true);
  };

  const updateDragGapSize = (event: DragStartEvent | DragOverEvent | DragEndEvent) => {
    const rect =
      event.active.rect.current.translated ?? event.active.rect.current.initial;
    if (!rect?.height) return;
    setDragGapSize((prev) => {
      if (prev && Math.abs(prev - rect.height) < 1) return prev;
      return rect.height;
    });
  };

  const resetDragPointer = () => {
    dragStartPointRef.current = null;
    dragOffsetRef.current = null;
    dragStartRectRef.current = null;
    setDropIndicatorIndex(null);
    clusterTargetIdRef.current = null;
    setClusterTargetId(null);
    setDragGapSize(null);
    setIsDragging(false);
  };

  const getDragPoint = (delta: { x: number; y: number }) => {
    const startPoint = dragStartPointRef.current;
    if (startPoint) {
      return { x: startPoint.x + delta.x, y: startPoint.y + delta.y };
    }
    const startRect = dragStartRectRef.current;
    const offset = dragOffsetRef.current;
    if (!startRect || !offset) return null;
    return {
      x: startRect.left + delta.x + offset.x,
      y: startRect.top + delta.y + offset.y
    };
  };

  const isDropOnItem = (event: DragEndEvent | DragOverEvent) => {
    const overRect = event.over?.rect;
    const point = getDragPoint(event.delta);
    if (!overRect || !point) return false;
    if (point.x < overRect.left || point.x > overRect.right) return false;
    const band = Math.max(overRect.height * 0.25, 10);
    const top = overRect.top + band;
    const bottom = overRect.bottom - band;
    return point.y >= top && point.y <= bottom;
  };

  const handleDragOver = (event: DragOverEvent) => {
    updateDragGapSize(event);
    if (!event.over) {
      setDropIndicatorIndex(null);
      clusterTargetIdRef.current = null;
      setClusterTargetId(null);
      return;
    }
    const activeToken = parseToken(String(event.active.id));
    const overToken = parseToken(String(event.over.id));
    if (!activeToken || !overToken) {
      setDropIndicatorIndex(null);
      clusterTargetIdRef.current = null;
      setClusterTargetId(null);
      return;
    }
    const canCreateCluster =
      enableClustering &&
      activeToken.type === "highlight" &&
      overToken.type === "highlight" &&
      Boolean(onCreateClusterWithHighlights);
    const canAssignToCluster =
      enableClustering &&
      activeToken.type === "highlight" &&
      overToken.type === "cluster" &&
      Boolean(onAssignHighlight);
    if (canAssignToCluster) {
      setDropIndicatorIndex(null);
      clusterTargetIdRef.current = null;
      setClusterTargetId(null);
      return;
    }
    if (canCreateCluster && isDropOnItem(event)) {
      setDropIndicatorIndex(null);
      clusterTargetIdRef.current = overToken.id;
      setClusterTargetId(overToken.id);
      return;
    }
    clusterTargetIdRef.current = null;
    setClusterTargetId(null);
    const overRect = event.over.rect;
    const point = getDragPoint(event.delta);
    const overIndex = orderedIds.indexOf(String(event.over.id));
    const oldIndex = orderedIds.indexOf(String(event.active.id));
    if (!point || overIndex === -1) {
      setDropIndicatorIndex(null);
      return;
    }
    if (overIndex === oldIndex) {
      setDropIndicatorIndex(null);
      return;
    }
    const midpoint = overRect.top + overRect.height / 2;
    const isAfter = point.y > midpoint;
    const indicatorIndex = overIndex + (isAfter ? 1 : 0);
    setDropIndicatorIndex(indicatorIndex === oldIndex ? null : indicatorIndex);
  };

  const getDragHighlightIds = (activeId: string) => {
    const base = selectedHighlightIds.includes(activeId) ? selectedHighlightIds : [activeId];
    const unique = Array.from(new Set(base)).filter((id) => draggableHighlightIds.has(id));
    return unique.length ? unique : [activeId];
  };

  const orderedItems = orderedIds
    .map((id) => itemsById.get(id))
    .filter(Boolean) as ContentItem[];

  const contentGroups = useMemo(
    () => groupSequentialItems(enableDragReorder ? orderedItems : items, getContentItemSource),
    [enableDragReorder, items, orderedItems]
  );

  const outlineGroups = useMemo(
    () =>
      groupSequentialItems(outlineItems, (item) => ({
        key: item.document_pdf_hash || "unknown",
        label: (item.source_label || outlineScopeLabel || "Documento").trim()
      })),
    [outlineItems, outlineScopeLabel]
  );

  useEffect(() => {
    setOpenContentGroups((prev) => {
      const nextKeys = contentGroups.map((group) => group.key);
      const prevKeys = prevContentGroupKeysRef.current;
      prevContentGroupKeysRef.current = nextKeys;
      if (!nextKeys.length) {
        return prev.size ? new Set() : prev;
      }
      if (!prev.size && !prevKeys.length) {
        return new Set(nextKeys);
      }
      const next = new Set(Array.from(prev).filter((key) => nextKeys.includes(key)));
      nextKeys.forEach((key) => {
        if (!prevKeys.includes(key)) {
          next.add(key);
        }
      });
      return next;
    });
  }, [contentGroups]);

  useEffect(() => {
    setOpenOutlineGroups((prev) => {
      const nextKeys = outlineGroups.map((group) => group.key);
      const prevKeys = prevOutlineGroupKeysRef.current;
      prevOutlineGroupKeysRef.current = nextKeys;
      if (!nextKeys.length) {
        return prev.size ? new Set() : prev;
      }
      if (!prev.size && !prevKeys.length) {
        return new Set(nextKeys);
      }
      const next = new Set(Array.from(prev).filter((key) => nextKeys.includes(key)));
      nextKeys.forEach((key) => {
        if (!prevKeys.includes(key)) {
          next.add(key);
        }
      });
      return next;
    });
  }, [outlineGroups]);

  useEffect(() => {
    if (!activeHighlightId) return;
    const activeGroup = contentGroups.find((group) =>
      group.items.some((item) =>
        item.type === "highlight"
          ? item.highlight.id === activeHighlightId
          : item.highlights.some((highlight) => highlight.id === activeHighlightId)
      )
    );
    if (!activeGroup) return;
    setOpenContentGroups((prev) => {
      if (prev.has(activeGroup.key)) return prev;
      const next = new Set(prev);
      next.add(activeGroup.key);
      return next;
    });
  }, [activeHighlightId, contentGroups]);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );

  const handleDragEnd = (event: DragEndEvent) => {
    updateDragGapSize(event);
    const { active, over } = event;
    if (!over) {
      resetDragPointer();
      return;
    }
    const activeToken = parseToken(String(active.id));
    const overToken = parseToken(String(over.id));
    if (!activeToken || !overToken) {
      resetDragPointer();
      return;
    }

    if (enableClustering && activeToken.type === "highlight") {
      const dragHighlightIds = getDragHighlightIds(activeToken.id);
      if (overToken.type === "cluster" && onAssignHighlight) {
        onAssignHighlight(overToken.id, dragHighlightIds);
        resetDragPointer();
        return;
      }
      if (
        overToken.type === "highlight" &&
        onCreateClusterWithHighlights &&
        (clusterTargetIdRef.current === overToken.id || isDropOnItem(event))
      ) {
        // Drop in between items should reorder, not create a cluster.
        const selectedForCluster = selectedHighlightIds.filter((id) =>
          draggableHighlightIds.has(id)
        );
        const hasMultiSelect =
          selectedForCluster.length >= 2 && selectedForCluster.includes(activeToken.id);
        const baseIds = hasMultiSelect ? selectedForCluster : [activeToken.id, overToken.id];
        const nextIds = new Set(baseIds);
        if (nextIds.size >= 2) {
          onCreateClusterWithHighlights(Array.from(nextIds), overToken.id);
          resetDragPointer();
          return;
        }
      }
    }

    if (active.id === over.id) {
      resetDragPointer();
      return;
    }
    const oldIndex = orderedIds.indexOf(String(active.id));
    const newIndex = orderedIds.indexOf(String(over.id));
    if (oldIndex === -1 || newIndex === -1) {
      resetDragPointer();
      return;
    }
    const overRect = over.rect;
    const point = getDragPoint(event.delta);
    const midpoint = overRect.top + overRect.height / 2;
    const isAfter = point ? point.y > midpoint : false;
    let insertIndex = newIndex + (isAfter ? 1 : 0);
    if (oldIndex < insertIndex) insertIndex -= 1;
    const nextIds = arrayMove(orderedIds, oldIndex, insertIndex);
    setOrderedIds(nextIds);
    if (onReorder) {
      const nodes = nextIds
        .map((id) => itemsById.get(id))
        .filter((item): item is ContentItem => Boolean(item))
        .map((item) => renderItem(item, false));
      onReorder(nodes);
    }
    resetDragPointer();
  };

  const renderItem = (item: ContentItem, withKey: boolean) => {
    if (item.type === "highlight") {
      const isSelected = selectedHighlightIds.includes(item.highlight.id);
      return (
        <HighlightItem
          key={withKey ? item.id : undefined}
          highlight={item.highlight}
          variant="list"
          isActive={isSelected || item.highlight.id === activeHighlightId}
          isSelected={isSelected}
          forceHover={clusterTargetId === item.highlight.id}
          searchQuery={searchQuery}
          onSelect={onSelectHighlight ? () => onSelectHighlight(item.highlight.id) : undefined}
          onOpenSource={onOpenHighlightSource ? () => onOpenHighlightSource(item.highlight) : undefined}
          onToggleSelect={
            onToggleSelectHighlight
              ? () => onToggleSelectHighlight(item.highlight.id)
              : undefined
          }
          onRegisterRef={
            onRegisterHighlightRef
              ? (node) => onRegisterHighlightRef(item.highlight.id, node)
              : undefined
          }
        />
      );
    }

    const clusterId = item.cluster.id;
    return (
      <HighlightCluster
        key={withKey ? item.id : undefined}
        cluster={item.cluster}
        highlights={item.highlights}
        isExpanded={expandedClusters.has(clusterId)}
        activeHighlightId={activeHighlightId}
        selectedHighlightIds={selectedHighlightIds}
        enableDragReorder={enableDragReorder}
        searchQuery={searchQuery}
        onToggle={() => {
          setExpandedClusters((prev) => {
            const next = new Set(prev);
            if (next.has(clusterId)) {
              next.delete(clusterId);
            } else {
              next.add(clusterId);
            }
            return next;
          });
        }}
        onSelectHighlight={onSelectHighlight}
        onOpenHighlightSource={onOpenHighlightSource}
        onToggleSelectHighlight={onToggleSelectHighlight}
        onRemoveHighlight={onRemoveHighlight}
        onRegisterHighlightRef={onRegisterHighlightRef}
        onArxivResults={onArxivResults}
        onArxivError={onArxivError}
      />
    );
  };

  if (variant === "drag") {
    return (
      <div className={cn("flex w-full flex-col gap-[12px]", className)}>
        {Array.from({ length: slotCount }).map((_, index) => (
          <div
            key={`slot-${index}`}
            className={cn(
              "flex h-[64px] items-center justify-center rounded-[4px] border border-dashed border-black/10 text-[11px] font-medium uppercase tracking-[0.2em] text-black/50",
              showDragPreview && index === 1 && "bg-[#f3f3f3]"
            )}
            style={{ fontFamily: "IBM Plex Sans" }}
          >
            {slotLabel}
          </div>
        ))}
      </div>
    );
  }

  if (children) {
    return (
      <div className={cn("flex w-full flex-col gap-[16px]", className)}>
        {children}
      </div>
    );
  }

  if (outlineMode) {
    return (
      <div className={cn("flex w-full flex-col gap-[16px]", className)}>
        <Card className="border-black/10 bg-white shadow-none">
          <CardHeader className="flex-row items-start justify-between gap-3 space-y-0 p-4 pb-2">
            <div className="min-w-0">
              <CardTitle className="text-[18px] font-semibold leading-[24px] text-black">
                {outlineScopeLabel || "Esquema del documento"}
              </CardTitle>
              <CardDescription className="mt-1 text-[12px] leading-[16px] text-black/45">
                {outlineSourceDocumentCount !== null
                  ? `${outlineSourceDocumentCount} documento${outlineSourceDocumentCount === 1 ? "" : "s"}`
                  : "Fuente entregada por backend"}
              </CardDescription>
            </div>
            {outlineApproximate ? (
              <Badge
                variant="outline"
                className="rounded-full border-black/10 px-2 py-1 text-[11px] font-medium uppercase tracking-[0.16em] text-black/55"
              >
                aproximado
              </Badge>
            ) : null}
          </CardHeader>
          <CardContent className="flex flex-col gap-4 p-4 pt-2">
            {outlineLoading ? (
              <Card className="border-black/10 bg-white shadow-none">
                <CardContent className="px-4 py-6 text-[13px] text-black/45">
                  Cargando esquema...
                </CardContent>
              </Card>
            ) : outlineError ? (
              <Card className="border-black/10 bg-white shadow-none">
                <CardContent className="px-4 py-6 text-[13px] text-black/60">
                  {outlineError}
                </CardContent>
              </Card>
            ) : outlineGroups.length ? (
              <div className="flex flex-col gap-4">
                {outlineGroups.map((group) => (
                  <Collapsible
                    key={group.key}
                    open={openOutlineGroups.has(group.key)}
                    onOpenChange={(open) => {
                      setOpenOutlineGroups((prev) => {
                        const next = new Set(prev);
                        if (open) {
                          next.add(group.key);
                        } else {
                          next.delete(group.key);
                        }
                        return next;
                      });
                    }}
                  >
                    <Card className="border-black/10 bg-white shadow-none">
                      <CardHeader className="p-0">
                        <CollapsibleTrigger asChild>
                          <Button
                            type="button"
                            variant="ghost"
                            className="h-auto w-full justify-start rounded-lg px-4 py-3 shadow-none hover:bg-black/[0.02]"
                          >
                            <div className="flex w-full items-center justify-between gap-3 text-left">
                              <div className="flex min-w-0 items-center gap-2">
                                <ChevronRight
                                  className={cn(
                                    "h-4 w-4 shrink-0 text-black/45 transition-transform",
                                    openOutlineGroups.has(group.key) && "rotate-90"
                                  )}
                                />
                                <div className="min-w-0">
                                  <div className="truncate text-[13px] font-medium uppercase tracking-[0.16em] text-black/60">
                                    {group.label}
                                  </div>
                                </div>
                              </div>
                              <Badge
                                variant="outline"
                                className="rounded-full border-black/10 px-2 py-0.5 text-[10px] font-medium text-black/55"
                              >
                                {group.items.length}
                              </Badge>
                            </div>
                          </Button>
                        </CollapsibleTrigger>
                      </CardHeader>
                      <CollapsibleContent>
                        <CardContent className="flex flex-col gap-2 p-4 pt-0">
                          {group.items.map((item, index) => {
                            const confidenceValue =
                              typeof item.confidence === "number"
                                ? item.confidence
                                : Number.parseFloat(String(item.confidence || 0));
                            const isSubtle = item.approximate || confidenceValue < 0.75;
                            const indent = Math.max(0, (item.level || 1) - 1) * 16;
                            return (
                              <Card
                                key={`${group.key}-${item.page_number}-${index}-${item.label}`}
                                className={cn(
                                  "border-black/8 shadow-none",
                                  isSubtle && "bg-black/[0.015]"
                                )}
                                style={{ marginLeft: indent }}
                              >
                                <CardContent className="p-0">
                                  <Button
                                    type="button"
                                    variant="ghost"
                                    className="h-auto w-full justify-start rounded-lg p-3 text-left shadow-none hover:bg-black/[0.02]"
                                    onClick={() => onOpenOutlineItem?.(item)}
                                  >
                                    <div className="flex w-full items-start justify-between gap-3">
                                      <div className="min-w-0 flex-1">
                                        <div
                                          className={cn(
                                            "text-[14px] leading-[20px] text-black",
                                            item.level && item.level > 1 && "font-medium"
                                          )}
                                        >
                                          {item.label}
                                        </div>
                                        {item.source_label && group.label !== item.source_label ? (
                                          <div className="mt-1 text-[11px] leading-[14px] text-black/45">
                                            {item.source_label}
                                          </div>
                                        ) : null}
                                      </div>
                                      <div className="flex shrink-0 items-center gap-2 text-[11px] leading-[14px] text-black/50">
                                        <span>p. {item.page_number}</span>
                                        {item.approximate ? (
                                          <Badge
                                            variant="outline"
                                            className="rounded-full border-black/10 px-2 py-0.5 text-[10px] font-medium text-black/55"
                                          >
                                            aprox.
                                          </Badge>
                                        ) : null}
                                      </div>
                                    </div>
                                  </Button>
                                </CardContent>
                              </Card>
                            );
                          })}
                        </CardContent>
                      </CollapsibleContent>
                    </Card>
                  </Collapsible>
                ))}
              </div>
            ) : (
              <Card className="border-black/10 bg-white shadow-none">
                <CardContent className="px-4 py-6 text-[13px] text-black/45">
                  {outlineEmptyMessage || "No se detectaron secciones fiables en este documento."}
                </CardContent>
              </Card>
            )}
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div
      className={cn(
        "flex w-full min-w-0 flex-col gap-[16px]",
        fullWidth && "max-w-none",
        className
      )}
    >
      {enableDragReorder ? (
        <DndContext
          sensors={sensors}
          onDragStart={handleDragStart}
          onDragOver={handleDragOver}
          onDragCancel={resetDragPointer}
          onDragEnd={handleDragEnd}
        >
          <SortableContext items={orderedIds} strategy={verticalListSortingStrategy}>
            <div
              className="relative flex flex-col gap-[16px]"
              style={{
                paddingBottom:
                  isDragging && dropIndicatorIndex === orderedItems.length
                    ? dragGapSize ?? dragDropGapHeight
                    : 0,
                transition: `padding ${dragGapAnimationDuration}ms ease`
              }}
            >
              {orderedItems.map((item, index) => {
                const gapActive = isDragging && dropIndicatorIndex === index;
                const gapSize = dragGapSize ?? dragDropGapHeight;
                return (
                  <div
                    key={item.id}
                    className="relative"
                    style={{
                      paddingTop: gapActive ? gapSize : 0,
                      transition: `padding ${dragGapAnimationDuration}ms ease`
                    }}
                  >
                    <div
                      className="absolute left-0 right-0 h-[2px] rounded-full bg-black"
                      style={{
                        top: gapActive ? gapSize / 2 : 0,
                        opacity: gapActive ? 1 : 0,
                        transition: `opacity ${dragGapAnimationDuration}ms ease, top ${dragGapAnimationDuration}ms ease`
                      }}
                    />
                    <SortableItem id={item.id}>{renderItem(item, false)}</SortableItem>
                  </div>
                );
              })}
              <div
                className="pointer-events-none absolute left-0 right-0 h-[2px] rounded-full bg-black"
                style={{
                  bottom:
                    isDragging && dropIndicatorIndex === orderedItems.length
                      ? (dragGapSize ?? dragDropGapHeight) / 2
                      : 0,
                  opacity:
                    isDragging && dropIndicatorIndex === orderedItems.length ? 1 : 0,
                  transition: `opacity ${dragGapAnimationDuration}ms ease, bottom ${dragGapAnimationDuration}ms ease`
                }}
              />
            </div>
          </SortableContext>
        </DndContext>
      ) : (
        contentGroups.map((group) => (
          <Collapsible
            key={group.key}
            open={openContentGroups.has(group.key)}
            onOpenChange={(open) => {
              setOpenContentGroups((prev) => {
                const next = new Set(prev);
                if (open) {
                  next.add(group.key);
                } else {
                  next.delete(group.key);
                }
                return next;
              });
            }}
          >
            <Card className="border-black/10 bg-white shadow-none">
              <CardHeader className="p-0">
                <CollapsibleTrigger asChild>
                  <Button
                    type="button"
                    variant="ghost"
                    className="h-auto w-full justify-start rounded-lg px-4 py-3 shadow-none hover:bg-black/[0.02]"
                  >
                    <div className="flex w-full items-center justify-between gap-3 text-left">
                      <div className="flex min-w-0 items-center gap-2">
                        <ChevronRight
                          className={cn(
                            "h-4 w-4 shrink-0 text-black/45 transition-transform",
                            openContentGroups.has(group.key) && "rotate-90"
                          )}
                        />
                        <div className="truncate text-[13px] font-medium uppercase tracking-[0.16em] text-black/60">
                          {group.label}
                        </div>
                      </div>
                      <Badge
                        variant="outline"
                        className="rounded-full border-black/10 px-2 py-0.5 text-[10px] font-medium text-black/55"
                      >
                        {group.items.length}
                      </Badge>
                    </div>
                  </Button>
                </CollapsibleTrigger>
              </CardHeader>
              <CollapsibleContent>
                <CardContent className="flex flex-col gap-[16px] p-4 pt-0">
                  {group.items.map((item) => renderItem(item, true))}
                </CardContent>
              </CollapsibleContent>
            </Card>
          </Collapsible>
        ))
      )}
    </div>
  );
};

export default ContentList;

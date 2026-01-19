import React, { useCallback, useEffect, useMemo, useState } from "react";
import { HighlightCluster, Slide } from "../types";
import { ClusterList } from "./ClusterList";

type ClusterContentViewProps = {
  clusters: HighlightCluster[];
  highlights: Slide[];
  activeHighlightId?: string | null;
  onSelectHighlight?: (highlightId: string) => void;
  onAssignHighlight?: (clusterId: string, highlightIds: string[]) => void;
  onRemoveHighlight?: (clusterId: string, highlightIds: string[]) => void;
  onCreateClusterWithHighlights?: (highlightIds: string[]) => void;
  onRegisterHighlightRef?: (highlightId: string, node: HTMLDivElement | null) => void;
  className?: string;
};

export const ClusterContentView: React.FC<ClusterContentViewProps> = ({
  clusters,
  highlights,
  activeHighlightId,
  onSelectHighlight,
  onAssignHighlight,
  onRemoveHighlight,
  onCreateClusterWithHighlights,
  onRegisterHighlightRef,
  className
}) => {
  const [expandedClusterIds, setExpandedClusterIds] = useState<Set<string>>(new Set());
  const [activeClusterId, setActiveClusterId] = useState<string | null>(null);
  const [draggingHighlight, setDraggingHighlight] = useState<{
    id: string;
    clusterId: string | null;
  } | null>(null);
  const [dropTargetHighlightId, setDropTargetHighlightId] = useState<string | null>(null);

  const draggingHighlightData = useMemo(() => {
    if (!draggingHighlight?.id) return null;
    return highlights.find((highlight) => highlight.id === draggingHighlight.id) ?? null;
  }, [draggingHighlight?.id, highlights]);

  const clusterData = useMemo(() => {
    const groupMap = new Map<string, { cluster: HighlightCluster; highlights: Slide[] }>();
    const groups = clusters.map((cluster) => ({
      cluster,
      highlights: [] as Slide[]
    }));
    groups.forEach((group) => groupMap.set(group.cluster.id, group));
    highlights.forEach((highlight) => {
      const clusterId = highlight.clusterId;
      if (clusterId && groupMap.has(clusterId)) {
        groupMap.get(clusterId)?.highlights.push(highlight);
      }
    });

    const items: Array<{ type: "cluster"; cluster: HighlightCluster; highlights: Slide[] } | { type: "highlight"; highlight: Slide }> = [];
    const seenClusters = new Set<string>();

    highlights.forEach((highlight) => {
      const clusterId = highlight.clusterId;
      if (clusterId && groupMap.has(clusterId)) {
        if (!seenClusters.has(clusterId)) {
          const group = groupMap.get(clusterId);
          if (group) {
            items.push({
              type: "cluster",
              cluster: group.cluster,
              highlights: group.highlights
            });
            seenClusters.add(clusterId);
          }
        }
        return;
      }
      items.push({ type: "highlight", highlight });
    });

    groups.forEach((group) => {
      if (!seenClusters.has(group.cluster.id)) {
        items.push({
          type: "cluster",
          cluster: group.cluster,
          highlights: group.highlights
        });
      }
    });

    return { groups, items };
  }, [clusters, highlights]);

  useEffect(() => {
    if (!activeHighlightId) return;
    const highlight = highlights.find((item) => item.id === activeHighlightId);
    if (!highlight) return;
    const clusterId = highlight.clusterId ?? null;
    setActiveClusterId(clusterId);
    if (clusterId && !expandedClusterIds.has(clusterId)) {
      setExpandedClusterIds((prev) => new Set(prev).add(clusterId));
    }
  }, [activeHighlightId, expandedClusterIds, highlights]);

  useEffect(() => {
    if (activeClusterId && !clusters.some((cluster) => cluster.id === activeClusterId)) {
      setActiveClusterId(null);
    }
  }, [activeClusterId, clusters]);

  const handleToggleCluster = useCallback((clusterId: string) => {
    setExpandedClusterIds((prev) => {
      const next = new Set(prev);
      if (next.has(clusterId)) {
        next.delete(clusterId);
      } else {
        next.add(clusterId);
      }
      return next;
    });
  }, []);

  const handleSelectCluster = useCallback(
    (clusterId: string | null) => {
      setActiveClusterId(clusterId);
      if (!clusterId) return;
    const group = clusterData.groups.find((item) => item.cluster.id === clusterId);
    const firstHighlight = group?.highlights[0];
    if (firstHighlight && firstHighlight.id !== activeHighlightId) {
      onSelectHighlight?.(firstHighlight.id);
    }
  },
    [activeHighlightId, clusterData.groups, onSelectHighlight]
  );

  const handleSelectHighlight = useCallback(
    (highlightId: string) => {
      onSelectHighlight?.(highlightId);
    },
    [onSelectHighlight]
  );

  const handleDragStart = useCallback(
    (highlight: Slide, clusterId: string | null, event?: React.DragEvent<HTMLDivElement>) => {
      if (event?.dataTransfer) {
        event.dataTransfer.setData("text/plain", highlight.id);
        event.dataTransfer.effectAllowed = "move";
      }
      setDraggingHighlight({ id: highlight.id, clusterId });
      setDropTargetHighlightId(null);
    },
    []
  );

  const handleDragEnd = useCallback(() => {
    setDraggingHighlight(null);
    setDropTargetHighlightId(null);
  }, []);

  const handleDropOnCluster = useCallback(
    (clusterId: string) => {
      if (!draggingHighlight) return;
      if (draggingHighlight.clusterId === clusterId) {
        setDraggingHighlight(null);
        setDropTargetHighlightId(null);
        return;
      }
      onAssignHighlight?.(clusterId, [draggingHighlight.id]);
      setActiveClusterId(clusterId);
      setExpandedClusterIds((prev) => new Set(prev).add(clusterId));
      setDraggingHighlight(null);
      setDropTargetHighlightId(null);
    },
    [draggingHighlight, onAssignHighlight]
  );

  const handleDropUnclustered = useCallback(() => {
    if (!draggingHighlight?.clusterId) return;
    onRemoveHighlight?.(draggingHighlight.clusterId, [draggingHighlight.id]);
    setActiveClusterId(null);
    setDraggingHighlight(null);
    setDropTargetHighlightId(null);
  }, [draggingHighlight, onRemoveHighlight]);

  const handleHighlightDragOver = useCallback(
    (highlightId: string) => {
      if (draggingHighlight?.id === highlightId) return;
      setDropTargetHighlightId(highlightId);
    },
    [draggingHighlight]
  );

  const handleHighlightDragLeave = useCallback((highlightId: string) => {
    setDropTargetHighlightId((prev) => (prev === highlightId ? null : prev));
  }, []);

  const handleDropOnHighlight = useCallback(
    (targetHighlightId: string, targetClusterId: string | null) => {
      if (!draggingHighlight) return;
      if (draggingHighlight.id === targetHighlightId) {
        setDropTargetHighlightId(null);
        setDraggingHighlight(null);
        return;
      }
      if (targetClusterId) {
        if (draggingHighlight.clusterId !== targetClusterId) {
          onAssignHighlight?.(targetClusterId, [draggingHighlight.id]);
        }
      } else {
        onCreateClusterWithHighlights?.([draggingHighlight.id, targetHighlightId]);
      }
      setDropTargetHighlightId(null);
      setDraggingHighlight(null);
    },
    [draggingHighlight, onAssignHighlight, onCreateClusterWithHighlights]
  );

  return (
    <ClusterList
      className={className}
      items={clusterData.items}
      activeClusterId={activeClusterId}
      activeHighlightId={activeHighlightId}
      expandedClusterIds={expandedClusterIds}
      draggingHighlightId={draggingHighlight?.id ?? null}
      draggingClusterId={draggingHighlight?.clusterId ?? null}
      draggingHighlight={draggingHighlightData}
      dropTargetHighlightId={dropTargetHighlightId}
      onToggleCluster={handleToggleCluster}
      onSelectCluster={handleSelectCluster}
      onSelectHighlight={handleSelectHighlight}
      onRegisterHighlightRef={onRegisterHighlightRef}
      onDragStartHighlight={handleDragStart}
      onDragEndHighlight={handleDragEnd}
      onDropOnCluster={handleDropOnCluster}
      onDropUnclustered={handleDropUnclustered}
      onHighlightDragOver={handleHighlightDragOver}
      onHighlightDragLeave={handleHighlightDragLeave}
      onDropOnHighlight={handleDropOnHighlight}
    />
  );
};

export default ClusterContentView;

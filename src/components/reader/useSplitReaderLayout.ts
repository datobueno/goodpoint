import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { arrayMove } from "@dnd-kit/sortable";
import type { DragEndEvent, DragOverEvent, DragStartEvent } from "@dnd-kit/core";
import { cloneSplitPanes, type SplitPaneState } from "./split-reader-types";

const NEW_PANE_PENDING = "__new_pane__";

type UseSplitReaderLayoutOptions = {
  externalHashes: string[];
  activeHash?: string | null;
};

type UseSplitReaderLayoutResult = {
  isSplitView: boolean;
  panes: SplitPaneState[];
  focusedPaneId: string | null;
  draggedTabHash: string | null;
  showSplitView: boolean;
  addPane: (baseHashes: string[], activeHash?: string | null) => void;
  queueInsertIntoPane: (paneId: string) => void;
  clearPendingInsert: () => void;
  selectTab: (paneId: string, pdfHash: string) => void;
  closeTabLocally: (pdfHash: string) => string | null;
  handleDragStart: (event: DragStartEvent) => void;
  handleDragOver: (event: DragOverEvent) => void;
  handleDragCancel: () => void;
  handleDragEnd: (event: DragEndEvent) => string[] | null;
};

const normalizeHashes = (hashes: string[]) => hashes.map((hash) => hash.trim()).filter(Boolean);

const resolveActiveHash = (hashes: string[], preferred?: string | null) => {
  if (!hashes.length) return null;
  if (preferred && hashes.includes(preferred)) return preferred;
  return hashes[hashes.length - 1] ?? null;
};

const findPaneIndexByHash = (panes: SplitPaneState[], hash: string) => {
  const normalizedHash = hash.trim();
  return panes.findIndex((pane) => pane.hashes.includes(normalizedHash));
};

const findPaneIndexById = (panes: SplitPaneState[], paneId: string | null | undefined) => {
  if (!paneId) return -1;
  return panes.findIndex((pane) => pane.id === paneId);
};

const flattenSplitPaneHashes = (panes: SplitPaneState[]) => panes.flatMap((pane) => pane.hashes);

const moveTabAcrossPanes = (
  panes: SplitPaneState[],
  activeHash: string,
  targetPaneIndex: number,
  overHash?: string | null
) => {
  const next = cloneSplitPanes(panes);
  const sourcePaneIndex = findPaneIndexByHash(next, activeHash);
  if (sourcePaneIndex === -1 || targetPaneIndex < 0 || targetPaneIndex >= next.length) {
    return panes;
  }

  const sourcePane = next[sourcePaneIndex];
  const sourceHashes = sourcePane.hashes.filter((hash) => hash !== activeHash);
  sourcePane.hashes = sourceHashes;
  sourcePane.activeHash = resolveActiveHash(
    sourceHashes,
    sourcePane.activeHash === activeHash ? null : sourcePane.activeHash
  );

  const targetPane = next[targetPaneIndex];
  const targetHashes = targetPane.hashes.filter((hash) => hash !== activeHash);
  const insertIndex =
    overHash && targetHashes.includes(overHash)
      ? targetHashes.indexOf(overHash)
      : targetHashes.length;
  targetHashes.splice(insertIndex, 0, activeHash);
  targetPane.hashes = targetHashes;
  targetPane.activeHash = activeHash;

  return next.filter((pane) => pane.hashes.length > 0);
};

const applyDragMove = (panes: SplitPaneState[], event: DragOverEvent | DragEndEvent) => {
  if (!event.over) return panes;

  const activeHash = String(event.active.id);
  const overType = event.over.data.current?.type;
  const overHash = overType === "tab" ? String(event.over.id) : null;
  const overPaneIndex =
    overType === "pane" && typeof event.over.data.current?.paneId === "string"
      ? findPaneIndexById(panes, event.over.data.current.paneId)
      : findPaneIndexByHash(panes, String(event.over.id));

  if (overPaneIndex < 0) return panes;

  const sourcePaneIndex = findPaneIndexByHash(panes, activeHash);
  if (sourcePaneIndex === -1) return panes;

  if (sourcePaneIndex === overPaneIndex) {
    const pane = panes[sourcePaneIndex];
    const oldIndex = pane.hashes.indexOf(activeHash);
    const newIndex = overHash ? pane.hashes.indexOf(overHash) : pane.hashes.length - 1;
    if (oldIndex === -1 || newIndex === -1 || oldIndex === newIndex) {
      return panes;
    }
    const next = cloneSplitPanes(panes);
    next[sourcePaneIndex].hashes = arrayMove(next[sourcePaneIndex].hashes, oldIndex, newIndex);
    return next;
  }

  return moveTabAcrossPanes(panes, activeHash, overPaneIndex, overHash);
};

export const useSplitReaderLayout = ({
  externalHashes,
  activeHash = null,
}: UseSplitReaderLayoutOptions): UseSplitReaderLayoutResult => {
  const paneIdRef = useRef(0);
  const dragSnapshotRef = useRef<SplitPaneState[] | null>(null);
  const panesRef = useRef<SplitPaneState[]>([]);
  const focusedPaneIdRef = useRef<string | null>(null);
  const pendingInsertPaneIdRef = useRef<string | null>(null);
  const [isSplitView, setIsSplitView] = useState(false);
  const [panes, setPanes] = useState<SplitPaneState[]>([]);
  const [focusedPaneId, setFocusedPaneId] = useState<string | null>(null);
  const [pendingInsertPaneId, setPendingInsertPaneId] = useState<string | null>(null);
  const [draggedTabHash, setDraggedTabHash] = useState<string | null>(null);

  const createSplitPane = useCallback((hashes: string[], nextActiveHash?: string | null): SplitPaneState => {
    paneIdRef.current += 1;
    return {
      id: `split-pane-${paneIdRef.current}`,
      hashes,
      activeHash: nextActiveHash ?? hashes[hashes.length - 1] ?? null,
    };
  }, []);

  useEffect(() => {
    panesRef.current = panes;
  }, [panes]);

  useEffect(() => {
    focusedPaneIdRef.current = focusedPaneId;
  }, [focusedPaneId]);

  useEffect(() => {
    pendingInsertPaneIdRef.current = pendingInsertPaneId;
  }, [pendingInsertPaneId]);

  useEffect(() => {
    if (!isSplitView) return;

    const normalizedExternalHashes = normalizeHashes(externalHashes);
    const availableHashes = new Set(normalizedExternalHashes);
    let next = cloneSplitPanes(panesRef.current)
      .map((pane) => {
        const hashes = pane.hashes.filter((hash) => availableHashes.has(hash));
        return {
          id: pane.id,
          hashes,
          activeHash: resolveActiveHash(hashes, pane.activeHash),
        };
      })
      .filter((pane) => pane.hashes.length > 0);
    let shouldClearPending = false;
    let nextFocusedPaneId = focusedPaneIdRef.current;
    const knownHashes = new Set(flattenSplitPaneHashes(next));
    const newHashes = normalizedExternalHashes.filter((hash) => !knownHashes.has(hash));

    if (newHashes.length) {
      if (pendingInsertPaneIdRef.current === NEW_PANE_PENDING) {
        const newPane = createSplitPane(newHashes, newHashes[newHashes.length - 1] ?? null);
        next.push(newPane);
        nextFocusedPaneId = newPane.id;
        shouldClearPending = true;
      } else if (pendingInsertPaneIdRef.current) {
        const targetPaneIndex = findPaneIndexById(next, pendingInsertPaneIdRef.current);
        if (targetPaneIndex >= 0) {
          const targetPane = next[targetPaneIndex];
          newHashes.forEach((hash) => {
            if (!targetPane.hashes.includes(hash)) {
              targetPane.hashes.push(hash);
            }
          });
          targetPane.activeHash = newHashes[newHashes.length - 1] ?? targetPane.activeHash;
          nextFocusedPaneId = targetPane.id;
          shouldClearPending = true;
        } else {
          const newPane = createSplitPane(newHashes, newHashes[newHashes.length - 1] ?? null);
          next.push(newPane);
          nextFocusedPaneId = newPane.id;
          shouldClearPending = true;
        }
      } else if (next.length) {
        const focusedPaneIndex = findPaneIndexById(next, focusedPaneIdRef.current);
        const targetPane =
          focusedPaneIndex >= 0 ? next[focusedPaneIndex] : next[next.length - 1];
        newHashes.forEach((hash) => {
          if (!targetPane.hashes.includes(hash)) {
            targetPane.hashes.push(hash);
          }
        });
        targetPane.activeHash = newHashes[newHashes.length - 1] ?? targetPane.activeHash;
        nextFocusedPaneId = targetPane.id;
      } else {
        next = [createSplitPane(newHashes, newHashes[newHashes.length - 1] ?? null)];
        nextFocusedPaneId = next[0]?.id ?? null;
      }
    }

    if (activeHash) {
      const activePaneIndex = findPaneIndexByHash(next, activeHash);
      if (activePaneIndex >= 0) {
        next[activePaneIndex].activeHash = activeHash;
        nextFocusedPaneId = next[activePaneIndex].id;
      }
    }

    if (!next.length) {
      nextFocusedPaneId = null;
    } else if (!next.some((pane) => pane.id === nextFocusedPaneId)) {
      nextFocusedPaneId = next.find((pane) => pane.hashes.length > 0)?.id ?? next[0].id;
    }

    panesRef.current = next;
    setPanes(next);

    if (shouldClearPending) {
      pendingInsertPaneIdRef.current = null;
      setPendingInsertPaneId(null);
    }
    if (nextFocusedPaneId !== focusedPaneIdRef.current) {
      focusedPaneIdRef.current = nextFocusedPaneId;
      setFocusedPaneId(nextFocusedPaneId);
    }
  }, [activeHash, createSplitPane, externalHashes, isSplitView]);

  const addPane = useCallback(
    (baseHashes: string[], nextActiveHash?: string | null) => {
      const normalizedBaseHashes = normalizeHashes(baseHashes);
      const next = panesRef.current.length
        ? cloneSplitPanes(panesRef.current)
        : normalizedBaseHashes.length
          ? [createSplitPane(normalizedBaseHashes, nextActiveHash ?? normalizedBaseHashes[normalizedBaseHashes.length - 1] ?? null)]
          : [];
      panesRef.current = next;
      setPanes(next);
      setIsSplitView(true);
      pendingInsertPaneIdRef.current = NEW_PANE_PENDING;
      setPendingInsertPaneId(NEW_PANE_PENDING);
      if (!next.length) {
        focusedPaneIdRef.current = null;
        setFocusedPaneId(null);
        return;
      }
      const focusPane =
        (nextActiveHash ? next.find((pane) => pane.hashes[0] === nextActiveHash) : null) ??
        next[next.length - 1];
      focusedPaneIdRef.current = focusPane?.id ?? null;
      setFocusedPaneId(focusedPaneIdRef.current);
    },
    [createSplitPane]
  );

  const queueInsertIntoPane = useCallback((paneId: string) => {
    pendingInsertPaneIdRef.current = paneId;
    setPendingInsertPaneId(paneId);
    focusedPaneIdRef.current = paneId;
    setFocusedPaneId(paneId);
  }, []);

  const clearPendingInsert = useCallback(() => {
    pendingInsertPaneIdRef.current = null;
    setPendingInsertPaneId(null);
  }, []);

  const selectTab = useCallback((paneId: string, pdfHash: string) => {
    const next = panesRef.current.map((pane) =>
      pane.id === paneId ? { ...pane, activeHash: pdfHash } : pane
    );
    panesRef.current = next;
    setPanes(next);
    focusedPaneIdRef.current = paneId;
    setFocusedPaneId(paneId);
  }, []);

  const closeTabLocally = useCallback((pdfHash: string) => {
    const currentPanes = panesRef.current;
    const paneIndex = findPaneIndexByHash(currentPanes, pdfHash);
    if (paneIndex === -1) return null;

    const pane = currentPanes[paneIndex];
    const next = currentPanes
      .map((currentPane) => {
        if (currentPane.id !== pane.id) return currentPane;
        const hashes = currentPane.hashes.filter((hash) => hash !== pdfHash);
        return {
          ...currentPane,
          hashes,
          activeHash: resolveActiveHash(
            hashes,
            currentPane.activeHash === pdfHash ? null : currentPane.activeHash
          ),
        };
      })
      .filter((currentPane) => currentPane.hashes.length > 0);
    const currentPaneAfterClose = next.find((currentPane) => currentPane.id === pane.id);
    const fallbackHash =
      currentPaneAfterClose?.activeHash ??
      next[paneIndex]?.activeHash ??
      next[paneIndex - 1]?.activeHash ??
      next[next.length - 1]?.activeHash ??
      null;
    panesRef.current = next;
    setPanes(next);
    const fallbackFocusedPaneId =
      currentPaneAfterClose?.id ??
      next[paneIndex]?.id ??
      next[paneIndex - 1]?.id ??
      next[next.length - 1]?.id ??
      null;
    focusedPaneIdRef.current = fallbackFocusedPaneId;
    setFocusedPaneId(fallbackFocusedPaneId);

    return fallbackHash;
  }, []);

  const handleDragStart = useCallback((event: DragStartEvent) => {
    dragSnapshotRef.current = cloneSplitPanes(panesRef.current);
    setDraggedTabHash(String(event.active.id));
  }, []);

  const handleDragOver = useCallback((event: DragOverEvent) => {
    const next = applyDragMove(panesRef.current, event);
    if (next !== panesRef.current) {
      panesRef.current = next;
      setPanes(next);
    }

    if (!event.over) return;
    const overType = event.over.data.current?.type;
    const nextFocusedIndex =
      overType === "pane" && typeof event.over.data.current?.paneId === "string"
        ? findPaneIndexById(next, event.over.data.current.paneId)
        : findPaneIndexByHash(next, String(event.over.id));
    if (nextFocusedIndex >= 0) {
      focusedPaneIdRef.current = next[nextFocusedIndex].id;
      setFocusedPaneId(next[nextFocusedIndex].id);
    }
  }, []);

  const handleDragCancel = useCallback(() => {
    if (dragSnapshotRef.current) {
      panesRef.current = cloneSplitPanes(dragSnapshotRef.current);
      setPanes(panesRef.current);
    }
    dragSnapshotRef.current = null;
    setDraggedTabHash(null);
  }, []);

  const handleDragEnd = useCallback((event: DragEndEvent) => {
    if (!event.over) {
      handleDragCancel();
      return null;
    }

    const next = applyDragMove(panesRef.current, event);
    panesRef.current = next;
    setPanes(next);
    dragSnapshotRef.current = null;
    setDraggedTabHash(null);
    return flattenSplitPaneHashes(next);
  }, [handleDragCancel]);

  const showSplitView = useMemo(() => isSplitView && panes.length > 1, [isSplitView, panes.length]);

  return {
    isSplitView,
    panes,
    focusedPaneId,
    draggedTabHash,
    showSplitView,
    addPane,
    queueInsertIntoPane,
    clearPendingInsert,
    selectTab,
    closeTabLocally,
    handleDragStart,
    handleDragOver,
    handleDragCancel,
    handleDragEnd,
  };
};

export default useSplitReaderLayout;

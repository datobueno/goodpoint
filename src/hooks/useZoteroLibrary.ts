import { useCallback, useEffect, useRef, useState } from "react";

import * as api from "../lib/api";
import type { ZoteroStatusResponse, ZoteroSyncResponse, ZoteroTreeNode, ZoteroTreeResponse } from "../types";


const POLL_INTERVAL_MS = 2000;
// Zotero bootstrap can be slow on cold start while credentials and snapshot state initialize.
const REQUEST_TIMEOUT_MS = 15000;
const REQUEST_TIMEOUT_LABEL = `${REQUEST_TIMEOUT_MS / 1000}s`;

const treeHasProgressiveNodes = (nodes: ZoteroTreeNode[]): boolean =>
  nodes.some((node) =>
    node.type === "collection"
      ? treeHasProgressiveNodes(node.children)
      : node.processing_status === "annotations_loading" || node.processing_status === "materializing"
  );

const shouldKeepPolling = (
  status: ZoteroStatusResponse | null | undefined,
  tree: ZoteroTreeResponse | null | undefined,
  processingInProgress?: boolean
) =>
  Boolean(
    processingInProgress ||
      status?.status === "syncing" ||
      status?.status === "processing" ||
      (tree && treeHasProgressiveNodes(tree.nodes))
  );

const delay = (ms: number) => new Promise((resolve) => window.setTimeout(resolve, ms));

const runWithTimeout = async <T>(request: (signal: AbortSignal) => Promise<T>) => {
  const controller = new AbortController();
  const timeoutError = new Error(`Zotero backend did not respond within ${REQUEST_TIMEOUT_LABEL}.`);
  const timeoutId = window.setTimeout(() => controller.abort(timeoutError), REQUEST_TIMEOUT_MS);
  try {
    return await request(controller.signal);
  } catch (error) {
    if (controller.signal.aborted) {
      const reason = controller.signal.reason;
      if (reason instanceof Error) {
        throw reason;
      }
      throw timeoutError;
    }
    throw error;
  } finally {
    window.clearTimeout(timeoutId);
  }
};

export const useZoteroLibrary = () => {
  const [status, setStatus] = useState<ZoteroStatusResponse | null>(null);
  const [tree, setTree] = useState<ZoteroTreeResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const lastSuccessfulTreeRef = useRef<ZoteroTreeResponse | null>(null);
  const refreshInFlightRef = useRef<Promise<void> | null>(null);
  const mountedRef = useRef(true);
  const pollSessionRef = useRef(0);

  const applyTree = useCallback((nextTree: ZoteroTreeResponse | null, preservePrevious = false) => {
    if (nextTree) {
      setTree(nextTree);
      if (Array.isArray(nextTree.nodes) && nextTree.nodes.length > 0) {
        lastSuccessfulTreeRef.current = nextTree;
      }
      return;
    }

    if (preservePrevious && lastSuccessfulTreeRef.current) {
      setTree(lastSuccessfulTreeRef.current);
      return;
    }

    setTree(null);
  }, []);

  const hydrateFromServer = useCallback(
    async (preservePreviousTree = false) => {
      const [statusResult, treeResult] = await Promise.allSettled([
        runWithTimeout((signal) => api.fetchZoteroStatus(signal)),
        runWithTimeout((signal) => api.fetchZoteroTree(signal)),
      ]);

      const nextStatus =
        statusResult.status === "fulfilled" ? statusResult.value : null;
      if (mountedRef.current && nextStatus) {
        setStatus(nextStatus);
      }

      let nextTree: ZoteroTreeResponse | null = null;
      if (treeResult.status === "fulfilled") {
        nextTree = treeResult.value;
        if (mountedRef.current) {
          applyTree(nextTree, preservePreviousTree);
        }
      } else if (mountedRef.current) {
        applyTree(null, preservePreviousTree);
      }

      if (!nextStatus && !nextTree) {
        const reasons = [statusResult, treeResult]
          .filter((result): result is PromiseRejectedResult => result.status === "rejected")
          .map((result) => (result.reason instanceof Error ? result.reason.message : "Error loading Zotero data"));
        throw new Error(reasons[0] || "Error loading Zotero data");
      }

      return {
        status: nextStatus,
        tree: nextTree ?? (preservePreviousTree ? lastSuccessfulTreeRef.current : null),
      };
    },
    [applyTree]
  );

  const refreshCollectionsTree = useCallback(async () => {
    const nextTree = await runWithTimeout((signal) => api.refreshZoteroCollectionsTree(signal));
    if (mountedRef.current) {
      applyTree(nextTree, true);
    }
    return nextTree;
  }, [applyTree]);

  const stopPolling = useCallback(() => {
    pollSessionRef.current += 1;
  }, []);

  const pollUntilStable = useCallback(async () => {
    const session = ++pollSessionRef.current;

    while (mountedRef.current && pollSessionRef.current === session) {
      try {
        const next = await hydrateFromServer(true);
        if (!shouldKeepPolling(next.status, next.tree, next.status?.processing_in_progress)) {
          break;
        }
      } catch (err) {
        if (mountedRef.current) {
          setError(err instanceof Error ? err.message : "Error refreshing Zotero state");
        }
        break;
      }

      await delay(POLL_INTERVAL_MS);
    }
  }, [hydrateFromServer]);

  const kickOffSync = useCallback(
    async (_syncResult: ZoteroSyncResponse) => {
      const hydrated = await hydrateFromServer(true);
      if (shouldKeepPolling(hydrated.status, hydrated.tree, hydrated.status?.processing_in_progress)) {
        void pollUntilStable();
      }
    },
    [hydrateFromServer, pollUntilStable]
  );

  const refresh = useCallback(async () => {
    if (refreshInFlightRef.current) {
      return refreshInFlightRef.current;
    }

    stopPolling();
    const refreshPromise = (async () => {
      setLoading(true);
      setError(null);

      try {
        const syncResult = await api.syncZoteroLibrary();
        if (mountedRef.current) {
          setStatus((previous) => ({
            provider: "zotero",
            status: syncResult.status,
            library_id: syncResult.library_id,
            username: previous?.username ?? null,
            permission_scope: "read",
            last_synced_at: syncResult.last_synced_at ?? null,
            last_error: null,
            pdfs_queued: syncResult.pdfs_queued,
            pdfs_processed: syncResult.pdfs_processed,
            pdfs_failed: syncResult.pdfs_failed,
            highlights_extracted: syncResult.highlights_extracted,
            processing_in_progress: syncResult.processing_in_progress,
          }));
        }
        await kickOffSync(syncResult);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Error syncing Zotero library");
        try {
          await hydrateFromServer(true);
        } catch {
          applyTree(null, true);
        }
      } finally {
        if (mountedRef.current) {
          setLoading(false);
        }
        refreshInFlightRef.current = null;
      }
    })();

    refreshInFlightRef.current = refreshPromise;
    return refreshPromise;
  }, [applyTree, hydrateFromServer, kickOffSync, stopPolling]);

  const reload = useCallback(async () => {
    setError(null);
    try {
      await hydrateFromServer(true);
    } catch (err) {
      if (mountedRef.current) {
        setError(err instanceof Error ? err.message : "Error refreshing Zotero state");
      }
      throw err;
    }
  }, [hydrateFromServer]);

  useEffect(() => {
    mountedRef.current = true;

    const bootstrap = async () => {
      setLoading(true);
      setError(null);

      try {
        if (!mountedRef.current) return;
        const hydrated = await hydrateFromServer(true);
        let latestTree = hydrated.tree;
        if (
          mountedRef.current &&
          hydrated.status?.status === "connected" &&
          !hydrated.status.processing_in_progress
        ) {
          try {
            latestTree = await refreshCollectionsTree();
          } catch {
            latestTree = hydrated.tree;
          }
        }
        if (shouldKeepPolling(hydrated.status, latestTree, hydrated.status?.processing_in_progress)) {
          void pollUntilStable();
        }
      } catch (err) {
        if (mountedRef.current) {
          setError(err instanceof Error ? err.message : "Error loading Zotero state");
          applyTree(null, true);
        }
      } finally {
        if (mountedRef.current) {
          setLoading(false);
        }
      }
    };

    void bootstrap();

    return () => {
      mountedRef.current = false;
      stopPolling();
    };
  }, [applyTree, hydrateFromServer, pollUntilStable, refreshCollectionsTree, stopPolling]);

  return {
    status,
    tree,
    loading,
    error,
    refresh,
    reload,
  };
};

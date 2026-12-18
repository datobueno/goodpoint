import { useMemo } from "react";
import { AlertCircle, CheckCircle2, RefreshCw, WifiOff } from "lucide-react";

import { Button } from "./ui/button";
import { Badge } from "./ui/badge";
import type { ZoteroStatusResponse } from "../types";
import { cn } from "../lib/utils";


type ZoteroConnectionCardProps = {
  status: ZoteroStatusResponse | null;
  loading?: boolean;
  error?: string | null;
  onRefresh: () => Promise<void> | void;
};

const statusCopy: Record<string, string> = {
  connected: "Connected",
  degraded: "Reconnect required",
  disconnected: "Disconnected",
  error: "Error",
  processing: "Processing",
  syncing: "Syncing",
};

export function ZoteroConnectionCard({
  status,
  loading = false,
  error,
  onRefresh,
}: ZoteroConnectionCardProps) {
  const effectiveError = error || status?.last_error || null;
  const statusLabel = statusCopy[status?.status || "disconnected"] || "Disconnected";
  const isRefreshAvailable = status?.status === "connected" || status?.status === "degraded";
  const processedPdfCount = status?.pdfs_processed ?? 0;
  const queuedCount = status?.pdfs_queued ?? 0;
  const failedCount = status?.pdfs_failed ?? 0;
  const cachedHighlightCount = status?.highlights_extracted ?? 0;
  const progressBits = [
    processedPdfCount > 0
      ? `${processedPdfCount} ${processedPdfCount === 1 ? "item materializado" : "items materializados"}`
      : null,
    cachedHighlightCount > 0
      ? `${cachedHighlightCount} ${cachedHighlightCount === 1 ? "highlight cacheado" : "highlights cacheados"}`
      : null,
    queuedCount > 0
      ? `${queuedCount} ${queuedCount === 1 ? "carga activa" : "cargas activas"}`
      : null,
    failedCount > 0
      ? `${failedCount} ${failedCount === 1 ? "fallo" : "fallos"}`
      : null,
  ].filter(Boolean);
  const importProgressLabel = progressBits.length ? progressBits.join(" · ") : null;

  const badgeVariant = useMemo(() => {
    if (status?.status === "connected") return "secondary" as const;
    if (status?.status === "syncing" || status?.status === "processing") return "outline" as const;
    if (status?.status === "degraded" || status?.status === "error") return "destructive" as const;
    return "outline" as const;
  }, [status?.status]);

  const lastSyncedLabel = status?.last_synced_at
    ? new Date(status.last_synced_at).toLocaleString()
    : null;

  return (
    <div className="space-y-3 rounded-md border border-border/70 bg-background/80 p-3">
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium">Zotero</span>
            <Badge variant={badgeVariant} className="px-2 py-0 text-[10px] uppercase tracking-wide">
              {statusLabel}
            </Badge>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            API key configured in environment.
          </p>
        </div>
        {status?.status === "connected" ? (
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
        ) : status?.status === "syncing" || status?.status === "processing" ? (
          <RefreshCw className="h-4 w-4 shrink-0 animate-spin text-muted-foreground" />
        ) : status?.status === "degraded" || status?.status === "error" ? (
          <AlertCircle className="h-4 w-4 shrink-0 text-destructive" />
        ) : (
          <WifiOff className="h-4 w-4 shrink-0 text-muted-foreground" />
        )}
      </div>

      {status?.username || status?.library_id ? (
        <div className="space-y-1 text-xs text-muted-foreground">
          {status?.username ? <div className="truncate">User: {status.username}</div> : null}
          {status?.library_id ? <div className="truncate">Library: {status.library_id}</div> : null}
          {lastSyncedLabel ? <div className="truncate">Last sync: {lastSyncedLabel}</div> : null}
        </div>
      ) : null}

      {effectiveError ? (
        <div className="rounded-sm border border-destructive/30 bg-destructive/5 px-2 py-1.5 text-xs text-destructive">
          {effectiveError}
        </div>
      ) : null}

      <div className="flex items-center gap-2">
        <Button
          type="button"
          size="sm"
          variant="outline"
          className={cn("h-8 px-3 text-xs", !isRefreshAvailable && "pointer-events-none opacity-50")}
          disabled={loading || !isRefreshAvailable}
          onClick={() => {
            void onRefresh();
          }}
        >
          <RefreshCw className={cn("h-3.5 w-3.5 mr-2", loading && isRefreshAvailable && "animate-spin")} />
          {loading && isRefreshAvailable ? "Syncing..." : "Sync Library"}
        </Button>
      </div>

      {importProgressLabel ? (
        <p className="text-xs text-muted-foreground">{importProgressLabel}</p>
      ) : null}
    </div>
  );
}

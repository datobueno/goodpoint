import React, { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Badge } from "./ui/badge";
import { Skeleton } from "./ui/skeleton";
import { cn } from "../lib/utils";

export type DetectedColor = {
  hex: string;
  defaultName: string;
  userName?: string;
  count?: number;
};

type ColorPaletteProps = {
  colors: DetectedColor[];
  onRename: (hex: string, name: string) => void;
  isLoading?: boolean;
};

export const ColorPalette: React.FC<ColorPaletteProps> = ({ colors, onRename, isLoading = false }) => {
  const [editingHex, setEditingHex] = useState<string | null>(null);
  const [draft, setDraft] = useState("");

  useEffect(() => {
    if (editingHex) {
      const current = colors.find((c) => c.hex === editingHex);
      setDraft(current?.userName || current?.defaultName || current?.hex || "");
    }
  }, [editingHex, colors]);

  const startEdit = (hex: string) => {
    setEditingHex(hex);
  };

  const stopEdit = () => {
    setEditingHex(null);
    setDraft("");
  };

  const commit = () => {
    if (!editingHex) return;
    const fallback = colors.find((c) => c.hex === editingHex);
    const next = draft.trim() || fallback?.defaultName || fallback?.hex || "";
    onRename(editingHex, next);
    stopEdit();
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      commit();
    }
    if (event.key === "Escape") {
      event.preventDefault();
      stopEdit();
    }
  };

  const hasColors = colors.length > 0;

  return (
    <Card className="border border-border/70 shadow-sm">
      <CardHeader className="flex flex-col gap-2 pb-1">
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="text-lg">
            {isLoading
              ? "Detectando colores..."
              : colors.length === 1
                ? "1 color detectado"
                : `${colors.length} colores detectados`}
          </CardTitle>
          {isLoading && <Loader2 className="h-4 w-4 animate-spin text-primary" />}
        </div>
        {!hasColors && !isLoading && (
          <div className="rounded-lg border border-dashed border-muted bg-muted/40 px-3 py-3 text-sm text-muted-foreground">
            Sin colores detectados.
          </div>
        )}
      </CardHeader>
      {isLoading ? (
        <CardContent className="space-y-3 pt-0">
          {[1, 2, 3].map((idx) => (
            <div
              key={`color-skel-${idx}`}
              className="flex items-center justify-between gap-3 rounded-lg border bg-white/60 px-3 py-2 shadow-sm"
            >
              <div className="flex items-center gap-3 min-w-0">
                <Skeleton className="h-5 w-5 rounded-full" />
                <Skeleton className="h-4 w-32 rounded-md" />
              </div>
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <Skeleton className="h-6 w-14 rounded-md" />
                <Skeleton className="h-6 w-16 rounded-md" />
              </div>
            </div>
          ))}
        </CardContent>
      ) : hasColors ? (
        <CardContent className="space-y-2 pt-0">
          <div className="space-y-2">
            {colors.map((color) => {
              const showing = color.userName || color.defaultName || color.hex;
              const isEditing = editingHex === color.hex;
              return (
                <div
                  key={color.hex}
                  className="flex items-center justify-between gap-3 rounded-lg border bg-white/80 px-3 py-2 shadow-sm"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <span
                      className="inline-block h-5 w-5 rounded-full border"
                      style={{ backgroundColor: color.hex }}
                    />
                    {isEditing ? (
                      <input
                        className="w-full min-w-[140px] rounded-md border px-2 py-1 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                        value={draft}
                        onChange={(e) => setDraft(e.target.value)}
                        onKeyDown={handleKeyDown}
                        onBlur={commit}
                        autoFocus
                      />
                    ) : (
                      <button
                        type="button"
                        className={cn(
                          "truncate text-left text-sm font-semibold text-foreground transition hover:text-primary focus-visible:outline-none",
                          !showing && "text-muted-foreground"
                        )}
                        onClick={() => startEdit(color.hex)}
                        title="Haz clic para renombrar"
                      >
                        {showing}
                      </button>
                    )}
                  </div>
                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                    <Badge variant="outline" className="font-mono">
                      {color.hex}
                    </Badge>
                    {typeof color.count === "number" && (
                      <span className="rounded-md bg-muted px-2 py-1 text-[11px]">count: {color.count}</span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </CardContent>
      ) : null}
    </Card>
  );
};

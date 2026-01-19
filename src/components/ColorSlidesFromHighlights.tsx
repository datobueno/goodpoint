import React, { useMemo } from "react";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { Badge } from "./ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./ui/card";

type ColorSlidesFromHighlightsProps = {
  rows: Record<string, unknown>[];
  isLoading?: boolean;
  title?: string;
  description?: string;
  errorMessage?: string | null;
  emptyMessage?: string;
};

const normalizeHeader = (value: string) => value.trim().toLowerCase();
const normalizeColorKey = (value: string) => value.trim().toLowerCase();

export const ColorSlidesFromHighlights: React.FC<ColorSlidesFromHighlightsProps> = ({
  rows,
  isLoading = false,
  title = "Slides por color",
  description = "Valores unicos de la columna color.",
  errorMessage = null,
  emptyMessage
}) => {
  const { colors, error, isEmpty } = useMemo(() => {
    if (!rows.length) {
      return { colors: [] as string[], error: null as string | null, isEmpty: true };
    }

    let colorKey: string | null = null;
    for (const row of rows) {
      const key = Object.keys(row || {}).find((entry) => normalizeHeader(entry) === "color");
      if (key) {
        colorKey = key;
        break;
      }
    }

    if (!colorKey) {
      return {
        colors: [] as string[],
        error: "Falta la columna 'color' en el dataset de highlights.",
        isEmpty: false
      };
    }

    const seen = new Set<string>();
    const uniqueColors: string[] = [];
    for (const row of rows) {
      const raw = row[colorKey];
      const value = raw === undefined || raw === null ? "" : String(raw).trim();
      if (!value) continue;
      const key = normalizeColorKey(value);
      if (seen.has(key)) continue;
      seen.add(key);
      uniqueColors.push(value);
    }

    if (!uniqueColors.length) {
      return { colors: [] as string[], error: null as string | null, isEmpty: true };
    }

    return { colors: uniqueColors, error: null as string | null, isEmpty: false };
  }, [rows]);
  const effectiveError = errorMessage ?? error;
  const emptyCopy = emptyMessage || "No hay colores para generar slides.";

  return (
    <Card className="border border-border/70 shadow-sm">
      <CardHeader className="flex flex-col gap-1">
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2 text-lg">
              {title}
              {!isLoading && !error && colors.length > 0 && (
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              )}
            </CardTitle>
            <CardDescription>{description}</CardDescription>
          </div>
          <Badge variant="secondary" className="rounded-full px-3 py-1 text-xs font-semibold">
            {colors.length} slides
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-3 pt-0">
        {isLoading ? (
          <div className="flex items-center gap-2 rounded-lg border bg-white/80 px-3 py-2 text-sm text-primary">
            <Loader2 className="h-4 w-4 animate-spin" />
            Generando slides...
          </div>
        ) : effectiveError ? (
          <div className="flex items-start gap-2 rounded-lg border border-destructive/50 bg-destructive/10 px-3 py-2 text-sm text-destructive">
            <AlertCircle className="mt-0.5 h-4 w-4" />
            <p>{effectiveError}</p>
          </div>
        ) : isEmpty ? (
          <div className="rounded-lg border border-dashed border-muted bg-muted/40 px-3 py-3 text-sm text-muted-foreground">
            {emptyCopy}
          </div>
        ) : (
          <div className="grid gap-2">
            {colors.map((color, idx) => (
              <div
                key={`${color}-${idx}`}
                className="flex items-center justify-between rounded-lg border bg-white/80 px-3 py-2 text-sm text-foreground shadow-sm"
              >
                <div className="flex items-center gap-2">
                  <Badge variant="outline" className="text-[11px]">
                    #{idx + 1}
                  </Badge>
                  <span className="font-semibold">{color}</span>
                </div>
                <Badge variant="secondary" className="text-[11px]">
                  Color
                </Badge>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
};

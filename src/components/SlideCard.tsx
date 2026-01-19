import React, { useEffect, useRef, useState } from "react";
import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { GripVertical, Trash2, Sparkles } from "lucide-react";
import { Card, CardContent } from "./ui/card";
import { Button } from "./ui/button";
import { Badge } from "./ui/badge";
import { cn } from "../lib/utils";
import { Slide } from "../types";
import { ExamplesBlock } from "./ExamplesBlock";

const normalizeColorKey = (value: string) => value.trim().toLowerCase();
const stripAccents = (value: string) => value.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
const normalizeHex = (value: string) => {
  const trimmed = value.trim();
  if (!/^#?[0-9a-fA-F]{6}$/.test(trimmed)) return null;
  return `#${trimmed.replace("#", "").toUpperCase()}`;
};
const normalizeText = (value: string) =>
  stripAccents(value || "")
    .replace(/^\s*\[[^\]]+\]\s*/, "") // elimina prefijos tipo [1.6]
    .replace(/[.,;:]+$/, "") // quita puntuación final
    .trim()
    .toLowerCase();

const COLOR_HEX_MAP: Record<string, string> = {
  "interesante": "#FFD400",
  "buscar": "#FF6666",
  "termino clave": "#5FB236",
  "término clave": "#5FB236",
  "ejemplo": "#0000FF",
  "naranja": "#FFA500",
  "purpura": "#800080",
  "púrpura": "#800080",
  "cian": "#00FFFF",
  "rosa": "#FFC0CB",
  "negro": "#000000",
  "blanco": "#FFFFFF",
  "gris": "#808080",
  "verde": "#22C55E",
  "rojo": "#EF4444",
  "amarillo": "#FACC15",
  "azul": "#3B82F6"
};

const mapColorToHex = (value: string) => {
  if (!value) return null;
  const directHex = normalizeHex(value);
  if (directHex) return directHex;
  const normalized = normalizeColorKey(stripAccents(value));
  return COLOR_HEX_MAP[normalized] || null;
};

type SlideCardProps = {
  slide: Slide;
  index: number;
  onDelete: (id: string) => void;
  onUpdateTitle: (id: string, title: string) => void;
  onUpdateColor: (id: string, color: string) => void;
  onMagicClick?: (slide: Slide) => void;
  magicStatus?: {
    state: "idle" | "loading" | "success" | "error" | "abort";
    message?: string;
    description?: string;
    highlights?: { id: string; text: string; color: string; score?: number }[];
    // IMP-UI-0104: Nuevos campos para format=v2
    definitions?: { id: string; text: string; color: string; score?: number }[];
    examples?: { id: string; text: string; color: string; score?: number }[];
    status_definitions?: "assigned" | "empty";
    status_examples?: "assigned" | "empty";
  };
  availableColors: string[];
};

export const SlideCard: React.FC<SlideCardProps> = ({
  slide,
  index,
  onDelete,
  onUpdateTitle,
  onUpdateColor,
  onMagicClick,
  magicStatus,
  availableColors
}) => {
  const { setNodeRef, attributes, listeners, transform, transition, isDragging } = useSortable({ id: slide.id });
  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState(slide.title);
  const [showAllDefinitions, setShowAllDefinitions] = useState(false);
  const [showAllExamples, setShowAllExamples] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const currentColor = (slide.sourceTerm || "Sin color").trim() || "Sin color";
  const colorHex = mapColorToHex(currentColor);
  const colorTooltip = colorHex ? `Hex: ${colorHex}` : "Hex no disponible";

  useEffect(() => setDraft(slide.title), [slide.title]);
  useEffect(() => {
    if (isEditing) {
      inputRef.current?.focus();
      inputRef.current?.select();
    }
  }, [isEditing]);

  const style = {
    transform: CSS.Transform.toString(transform),
    transition
  };

  const commit = () => {
    const next = draft.trim() || "Sin título";
    onUpdateTitle(slide.id, next);
    setIsEditing(false);
  };

  const cancel = () => {
    setDraft(slide.title);
    setIsEditing(false);
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      commit();
    }
    if (event.key === "Escape") {
      event.preventDefault();
      cancel();
    }
  };

  return (
    <Card
      ref={setNodeRef}
      style={style}
      className={cn(
        "group flex items-start gap-4 border border-border/80 transition hover:-translate-y-0.5 hover:shadow-md",
        isDragging && "opacity-60 shadow-glow"
      )}
    >
      <div
        className="mt-4 flex h-10 w-10 shrink-0 cursor-grab items-center justify-center rounded-xl text-sm font-semibold text-primary transition"
        {...attributes}
        {...listeners}
      >
        <GripVertical className="h-4 w-4 text-black" aria-hidden />
      </div>
      <CardContent className="flex-1 space-y-3 pl-0 pr-4 pt-6">
        <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2 w-fit">
              <Badge variant="secondary" className="rounded-lg bg-secondary text-xs text-secondary-foreground">
              #{index + 1}
            </Badge>
            <select
              value={currentColor}
              onChange={(event) => onUpdateColor(slide.id, event.target.value)}
              className="rounded-lg border border-border/70 bg-white/80 px-2 py-1 text-sm font-medium text-foreground shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              aria-label="Color del highlight"
              title={colorTooltip}
            >
              {availableColors.map((color) => (
                <option key={color} value={color}>
                  {color}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-1">
            <Button
              variant="outline"
              size="icon"
              className="h-8 w-8 text-primary"
              onClick={() => onMagicClick?.(slide)}
              disabled={!onMagicClick || magicStatus?.state === "loading"}
              aria-label="Agrupar highlights para este término"
              title="Agrupar highlights para este término"
            >
              {magicStatus?.state === "loading" ? (
                <span className="text-[10px] font-semibold">...</span>
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="opacity-0 transition group-hover:opacity-100 focus-visible:opacity-100 text-muted-foreground hover:text-destructive"
              onClick={() => onDelete(slide.id)}
              aria-label="Eliminar slide"
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          </div>
        </div>
        <div className="space-y-1">
          {isEditing ? (
            <input
              ref={inputRef}
              className="w-full rounded-lg border bg-white/70 px-3 py-2 text-base font-semibold shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onBlur={commit}
              onKeyDown={handleKeyDown}
            />
          ) : (
            <button
              type="button"
              className="w-full text-left text-lg leading-tight transition hover:text-primary focus-visible:outline-none"
              onClick={() => setIsEditing(true)}
            >
              {(() => {
                const embeddingText = slide.embedding_text || slide.title;
                const embeddingLower = embeddingText.toLowerCase();
                const titleLower = slide.title.toLowerCase();
                const startIdx = embeddingLower.indexOf(titleLower);
                
                if (startIdx === -1) {
                  // Fallback: solo highlight
                  return <span className="font-bold text-foreground">{slide.title}</span>;
                }
                
                const before = embeddingText.slice(0, startIdx);
                const highlight = embeddingText.slice(startIdx, startIdx + slide.title.length);
                const after = embeddingText.slice(startIdx + slide.title.length);
                
                return (
                  <>
                    {before && <span className="text-gray-400">{before}</span>}
                    <span className="font-bold text-foreground">{highlight}</span>
                    {after && <span className="text-gray-400">{after}</span>}
                  </>
                );
              })()}
            </button>
          )}
          {magicStatus && (
            <p
              className={cn(
                "text-xs",
                magicStatus.state === "error"
                  ? "text-destructive"
                  : magicStatus.state === "loading"
                    ? "text-muted-foreground"
                    : "text-foreground"
              )}
            >
              {magicStatus.state === "loading"
                ? "Agrupando..."
                : magicStatus.message ||
                  (magicStatus.state === "success"
                    ? "Agrupado"
                    : magicStatus.state === "abort"
                      ? "Operacion cancelada/expirada"
                      : "Sin agrupar")}
            </p>
          )}
          {magicStatus?.definitions && magicStatus.status_definitions ? (
            <div className="rounded-lg border border-border/70 bg-muted/20 px-3 py-2 space-y-3">
              <div className="space-y-1">
                {(showAllDefinitions
                  ? magicStatus.definitions.filter((item) => normalizeText(item.text) !== normalizeText(slide.title))
                  : magicStatus.definitions
                      .filter((item) => normalizeText(item.text) !== normalizeText(slide.title))
                      .slice(0, 3)
                ).map((item) => (
                  <div key={item.id} className="border-l-2 border-muted-foreground/50 pl-3 text-sm text-foreground">
                    <div>
                      {item.text}
                      {item.score !== undefined && (
                        <span className="ml-2 text-[10px] text-muted-foreground">({(item.score * 100).toFixed(0)}%)</span>
                      )}
                    </div>
                    <div className="text-[11px] text-muted-foreground mt-0.5">ID: {item.id}</div>
                  </div>
                ))}
              </div>
              {magicStatus.definitions.filter((item) => normalizeText(item.text) !== normalizeText(slide.title)).length > 3 && (
                <button
                  type="button"
                  className="text-xs font-medium text-primary hover:underline"
                  onClick={() => setShowAllDefinitions(!showAllDefinitions)}
                >
                  {showAllDefinitions
                    ? "Ver menos"
                    : `Ver más ${
                        magicStatus.definitions.filter((item) => normalizeText(item.text) !== normalizeText(slide.title)).length -
                        3
                      }`}
                </button>
              )}
              <ExamplesBlock
                examples={(magicStatus.examples || []).filter(
                  (item) => normalizeText(item.text) !== normalizeText(slide.title)
                )}
                status={magicStatus.status_examples || "empty"}
                onExpand={() => setShowAllExamples(!showAllExamples)}
                showAll={showAllExamples}
              />
            </div>
          ) : magicStatus?.description ? (
            <div className="rounded-lg border border-border/70 bg-muted/20 px-3 py-2">
              <p className="text-sm text-foreground whitespace-pre-line">{magicStatus.description}</p>
            </div>
          ) : magicStatus?.highlights && magicStatus.highlights.length > 0 ? (
            <div className="rounded-lg border border-border/70 bg-muted/20 px-3 py-2">
              <ul className="space-y-1 text-xs text-muted-foreground">
                {magicStatus.highlights.slice(0, 3).map((h) => (
                  <li key={h.id} className="truncate">
                    • {h.text}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
        <div className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
          <div className="flex flex-wrap items-center gap-2">
            {slide.article ? <Badge variant="outline" className="text-[11px]">{slide.article}</Badge> : null}
            {typeof slide.page === "number" ? (
              <Badge variant="secondary" className="text-[11px]">Pág. {slide.page}</Badge>
            ) : null}
            {typeof slide.lineStart === "number" || typeof slide.lineEnd === "number" ? (
              <span className="rounded-md bg-muted px-2 py-1 text-[11px]">
                Líneas: {slide.lineStart ?? "?"} - {slide.lineEnd ?? "?"}
              </span>
            ) : slide.positionConfidence === "sin_linea" ? (
              <span className="rounded-md bg-muted px-2 py-1 text-[11px] text-muted-foreground">Sin línea</span>
            ) : null}
            {slide.positionConfidence && slide.positionConfidence !== "sin_linea" ? (
              <span className="rounded-md bg-primary/10 px-2 py-1 text-[11px] text-primary">
                {slide.positionConfidence}
              </span>
            ) : null}
          </div>
          <span>Creada: {new Date(slide.createdAt).toLocaleString()}</span>
        </div>
      </CardContent>
    </Card>
  );
};

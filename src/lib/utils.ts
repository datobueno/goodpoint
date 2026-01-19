/**
 * Utils - Pure utility functions
 */

export const COLOR_HEX_MAP: Record<string, string> = {
  "interesante": "#FFD400",
  "buscar": "#FF6666",
  "termino clave": "#5FB236",
  "término clave": "#5FB236",
  "negro": "#000000",
  "purpura": "#800080",
  "púrpura": "#800080",
  "azul": "#3B82F6",
  "verde": "#22C55E"
};

export const mapColorToHex = (colorName: string | undefined): string => {
  if (!colorName) return "#2ae600";
  const normalized = colorName.trim().toLowerCase();
  return COLOR_HEX_MAP[normalized] || "#2ae600";
};

export const dedupeColorValues = (values: unknown[]): string[] => {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const value of values) {
    const cleaned = value === undefined || value === null ? "" : String(value).trim();
    if (!cleaned) continue;
    const key = cleaned.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    result.push(cleaned);
  }
  return result;
};

export const splitHighlightParts = (text?: string): string[] | undefined => {
  if (!text) return undefined;
  const parts = text.split(" [...] ").map((p) => p.trim()).filter(Boolean);
  return parts.length > 1 ? parts : undefined;
};

export const createSlide = (term: string, index: number, sourceColor = "Sin color") => ({
  id: crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${index}`,
  title: term,
  sourceTerm: sourceColor,
  createdAt: new Date().toISOString()
});
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

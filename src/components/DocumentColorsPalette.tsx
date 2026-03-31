import React from "react";
import { cn } from "../lib/utils";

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

const HEX_COLOR_RE = /^#([0-9a-f]{3}){1,2}$/i;

const mapColorToHexLocal = (colorName: string): string => {
  const raw = (colorName || "").trim();
  if (HEX_COLOR_RE.test(raw)) {
    return raw;
  }
  const normalized = raw.toLowerCase();
  return COLOR_HEX_MAP[normalized] || "#FFD400";
};

type DocumentColorsPaletteProps = {
  documentColors: string[];
  selectedColor?: string;
  selectedHex?: string;
  onSelectColor: (colorName: string) => void;
  onAfterSelect?: () => void;
};

export const DocumentColorsPalette: React.FC<DocumentColorsPaletteProps> = ({
  documentColors,
  selectedColor,
  selectedHex,
  onSelectColor,
  onAfterSelect,
}) => (
  <div className="flex items-center gap-2">
    {documentColors.map((colorName, index) => {
      const colorHex = mapColorToHexLocal(colorName);
      const isSelected = Boolean(
        (selectedColor && selectedColor === colorName) ||
          (selectedHex && selectedHex.toLowerCase() === colorHex.toLowerCase())
      );

      return (
        <button
          key={`${colorName}-${index}`}
          type="button"
          onClick={() => {
            onSelectColor(colorName);
            onAfterSelect?.();
          }}
          className={cn(
            "h-8 w-8 rounded-full transition-[opacity,transform] duration-100 ease-in-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/30 hover:scale-125 hover:z-10 hover:opacity-100",
            isSelected ? "opacity-100 scale-125 z-10" : "opacity-25"
          )}
          style={{ backgroundColor: colorHex }}
          title={colorName}
          aria-pressed={isSelected}
        >
          <span className="sr-only">{colorName}</span>
        </button>
      );
    })}
  </div>
);

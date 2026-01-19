import React, { useMemo, useState } from "react";
import { CirclePlus, CircleX } from "lucide-react";
import { cn } from "../lib/utils";
import { mapColorToHex } from "../lib/colorMap";
import { STAGGER_DELAY_MS, SWATCH_GAP, SWATCH_SIZE, SYSTEM_SWATCH_SIZE } from "./colorPickerShared";

type SystemColorsPaletteProps = {
  documentColors: string[];
  systemColors: string[];
  onAddColor: (colorName: string) => void;
  mode?: "idle" | "add";
  onModeChange?: (mode: "idle" | "add") => void;
  defaultMode?: "idle" | "add";
};

export const SystemColorsPalette: React.FC<SystemColorsPaletteProps> = ({
  documentColors,
  systemColors,
  onAddColor,
  mode,
  onModeChange,
  defaultMode = "idle",
}) => {
  const [internalMode, setInternalMode] = useState<"idle" | "add">(defaultMode);
  const paletteMode = mode ?? internalMode;
  const setPaletteMode = onModeChange ?? setInternalMode;

  const availableSystemColors = useMemo(() => {
    return systemColors.filter((color) => !documentColors.includes(color));
  }, [systemColors, documentColors]);

  if (availableSystemColors.length === 0) {
    return null;
  }

  const paletteWidth = SWATCH_SIZE
    + SWATCH_GAP
    + (availableSystemColors.length * SYSTEM_SWATCH_SIZE)
    + ((availableSystemColors.length - 1) * SWATCH_GAP);

  return (
    <div
      className="flex items-center transition-[width] duration-200 ease-in-out"
      style={{ width: paletteMode === "add" ? paletteWidth : SWATCH_SIZE }}
    >
      <button
        type="button"
        onClick={() => setPaletteMode(paletteMode === "idle" ? "add" : "idle")}
        className="flex h-8 w-8 items-center justify-center text-neutral-400 transition-colors hover:text-neutral-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/30"
        aria-label={paletteMode === "idle" ? "Abrir colores del sistema" : "Cerrar colores del sistema"}
        aria-expanded={paletteMode === "add"}
      >
        {paletteMode === "idle" ? <CirclePlus className="h-8 w-8" /> : <CircleX className="h-8 w-8" />}
      </button>
      <div
        className={cn(
          "flex items-center gap-2 pl-2",
          paletteMode === "add" ? "pointer-events-auto" : "pointer-events-none"
        )}
      >
        {availableSystemColors.map((colorName, index) => {
          const delay = paletteMode === "add" ? index * STAGGER_DELAY_MS : 0;

          return (
            <button
              key={`${colorName}-${index}`}
              type="button"
              onClick={() => onAddColor(colorName)}
              className={cn(
                "group h-8 w-8 rounded-full transition-[opacity,transform] duration-200 ease-in-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/30",
                paletteMode === "add" ? "opacity-100 translate-x-0" : "opacity-0 -translate-x-2"
              )}
              style={{ transitionDelay: `${delay}ms` }}
              title={colorName}
              aria-label={`Agregar color ${colorName}`}
            >
              <span
                className="block h-8 w-8 rounded-full transition-transform duration-100 ease-in-out group-hover:scale-125"
                style={{ backgroundColor: mapColorToHex(colorName) }}
              />
            </button>
          );
        })}
      </div>
    </div>
  );
};

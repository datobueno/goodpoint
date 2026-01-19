import React from "react";
import { ToggleGroup, ToggleGroupItem } from "./ui/toggle-group";

type ColorFilterOption = {
  id: string;
  label: string;
  colors?: string[];
  isAll?: boolean;
};

type ColorFilterSegmentedControlProps = {
  options: ColorFilterOption[];
  selectedId: string;
  onSelect?: (id: string) => void;
};

const supportsCssColor = (value: string) => {
  if (typeof CSS === "undefined" || typeof CSS.supports !== "function") return false;
  return CSS.supports("color", value);
};

const swatchStyle = (value: string) => ({
  backgroundColor: supportsCssColor(value) ? value : "hsl(var(--muted-foreground) / 0.35)"
});

export const ColorFilterSegmentedControl: React.FC<ColorFilterSegmentedControlProps> = ({
  options,
  selectedId,
  onSelect
}) => {
  if (!options.length) return null;

  return (
    <div className="w-full overflow-x-auto">
      <ToggleGroup
        type="single"
        value={selectedId}
        onValueChange={(value) => value && onSelect?.(value)}
        className="min-w-max flex-nowrap"
        aria-label="Filtrar por color"
      >
        {options.map((option) => {
          const isAllButton = option.isAll;
          const colors = option.colors || [];
          const displayColors = colors.slice(0, 3); // Máximo 3 colores
          const remainingCount = colors.length - 3;

          return (
            <ToggleGroupItem key={option.id} value={option.id} className="px-3 py-1">
              {isAllButton ? (
                <span className="flex items-center gap-1.5">
                  {/* Mostrar hasta 3 colores superpuestos */}
                  <span className="flex items-center -space-x-1">
                    {displayColors.map((color, idx) => (
                      <span
                        key={`${option.id}-${color}-${idx}`}
                        className="h-3 w-3 rounded-full border-2 border-white shadow-sm"
                        style={swatchStyle(color)}
                        title={color}
                      />
                    ))}
                  </span>
                  {/* Badge si hay más de 3 colores */}
                  {remainingCount > 0 && (
                    <span className="text-[10px] font-medium text-muted-foreground">
                      +{remainingCount}
                    </span>
                  )}
                </span>
              ) : (
                <span
                  className="h-2.5 w-2.5 rounded-full border border-white/80"
                  style={swatchStyle(option.label)}
                />
              )}
              <span>{option.label}</span>
            </ToggleGroupItem>
          );
        })}
      </ToggleGroup>
    </div>
  );
};

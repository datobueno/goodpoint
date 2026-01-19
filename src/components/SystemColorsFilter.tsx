import React from "react";
import { cn } from "../lib/utils";
import { ColorFilterItem } from "./ColorFilterItem";

type SystemColorsFilterProps = {
  colors: string[];
  isVisible: boolean;
  onSelectColor: (color: string) => void;
};

export const SystemColorsFilter: React.FC<SystemColorsFilterProps> = ({
  colors,
  isVisible,
  onSelectColor,
}) => (
  <div
    className={cn(
      "flex flex-col items-start gap-3 overflow-x-visible overflow-y-hidden transition-[max-height,opacity,margin-top] duration-[180ms] ease-out",
      isVisible ? "mt-3 max-h-[320px] opacity-100" : "mt-0 max-h-0 opacity-0 pointer-events-none"
    )}
    aria-hidden={!isVisible}
  >
    {colors.map((colorName, index) => (
      <ColorFilterItem
        key={`system-${colorName}-${index}`}
        label={colorName}
        color={colorName}
        isSelected={false}
        onClick={() => onSelectColor(colorName)}
      />
    ))}
  </div>
);

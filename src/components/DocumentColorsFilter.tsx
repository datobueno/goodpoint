import React from "react";
import { ColorFilterItem } from "./ColorFilterItem";

type DocumentColorsFilterProps = {
  colors: string[];
  selectedColor: string;
  onSelectColor: (color: string) => void;
  showAllColors?: boolean;
  disableHover?: boolean;
};

export const DocumentColorsFilter: React.FC<DocumentColorsFilterProps> = ({
  colors,
  selectedColor,
  onSelectColor,
  showAllColors = true,
  disableHover = false
}) => (
  <>
    {showAllColors && (
      <ColorFilterItem
        label="Todos"
        color="todos"
        isSelected={selectedColor === "all"}
        onClick={() => onSelectColor("all")}
        disableHover={disableHover}
      />
    )}
    {colors.map((colorName, index) => (
      <ColorFilterItem
        key={`${colorName}-${index}`}
        label={colorName}
        color={colorName}
        isSelected={selectedColor === colorName}
        onClick={() => onSelectColor(colorName)}
        disableHover={disableHover}
      />
    ))}
  </>
);

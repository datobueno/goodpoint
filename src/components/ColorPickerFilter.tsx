import React, { useEffect, useMemo, useState } from "react";
import { DocumentColorsFilter } from "./DocumentColorsFilter";
import { SystemColorsFilter } from "./SystemColorsFilter";

type ColorPickerFilterProps = {
  documentColors: string[];
  systemColors: string[];
  selectedColor: string;
  onSelectColor: (color: string) => void;
  defaultMode?: "idle" | "add";
  showAllColors?: boolean;
};

const addSystemIconUrl = "/icons/color-filter-add.svg";
const closeSystemIconUrl = "/icons/color-filter-close.svg";

export const ColorPickerFilter: React.FC<ColorPickerFilterProps> = ({
  documentColors,
  systemColors,
  selectedColor,
  onSelectColor,
  showAllColors: showAllColorsProp,
  defaultMode = "idle",
}) => {
  const [userAddedColors, setUserAddedColors] = useState<string[]>([]);
  const [isAddMode, setIsAddMode] = useState(defaultMode === "add");

  // Todos los colores del documento (detectados + agregados por usuario)
  const allDocumentColors = useMemo(() => {
    return [...documentColors, ...userAddedColors];
  }, [documentColors, userAddedColors]);
  const showAllColors = showAllColorsProp ?? true;

  const availableSystemColors = useMemo(() => {
    const documentSet = new Set(allDocumentColors.map((color) => color.toLowerCase()));
    return systemColors.filter((color) => !documentSet.has(color.toLowerCase()));
  }, [allDocumentColors, systemColors]);

  useEffect(() => {
    if (!isAddMode || availableSystemColors.length > 0) return;
    setIsAddMode(false);
  }, [availableSystemColors.length, isAddMode]);

  useEffect(() => {
    setIsAddMode(defaultMode === "add");
  }, [defaultMode]);

  const handleAddColor = (colorName: string) => {
    setUserAddedColors((prev) => (prev.includes(colorName) ? prev : [...prev, colorName]));
  };

  const hasSystemColors = availableSystemColors.length > 0;

  return (
    <div
      className="flex flex-col items-start"
      role="group"
      aria-label="Filtrar por color"
    >
      <div className="flex flex-col items-start gap-3">
        <DocumentColorsFilter
          colors={allDocumentColors}
          selectedColor={selectedColor}
          onSelectColor={onSelectColor}
          showAllColors={showAllColors}
        />
        {hasSystemColors && (
          <button
            type="button"
            onClick={() => setIsAddMode((prev) => !prev)}
            className="flex h-[32px] w-[32px] items-center justify-center transition-opacity hover:opacity-70"
            aria-label={isAddMode ? "Cerrar colores del sistema" : "Agregar colores del sistema"}
            aria-expanded={isAddMode}
          >
            <img
              src={isAddMode ? closeSystemIconUrl : addSystemIconUrl}
              alt=""
              className={isAddMode ? "h-[20px] w-[20px]" : "h-[24px] w-[24px]"}
            />
          </button>
        )}
      </div>
      {hasSystemColors && (
        <SystemColorsFilter
          colors={availableSystemColors}
          isVisible={isAddMode}
          onSelectColor={(colorName) => {
            handleAddColor(colorName);
            onSelectColor(colorName);
          }}
        />
      )}
    </div>
  );
};

export default ColorPickerFilter;

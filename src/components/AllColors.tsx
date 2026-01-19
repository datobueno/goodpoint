import React from "react";
import { cn } from "../lib/utils";
import { mapColorToHex } from "../lib/colorMap";
import { PREVIEW_COUNT, STAGGER_DELAY_MS } from "./colorPickerShared";

type AllColorsProps = {
  documentColors: string[];
  selectedColor: string;
  onSelectAll: () => void;
  isEnabled?: boolean;
  minVisibleCount?: number;
  previewCount?: number;
};

export const AllColors: React.FC<AllColorsProps> = ({
  documentColors,
  selectedColor,
  onSelectAll,
  isEnabled = true,
  minVisibleCount = 2,
  previewCount = PREVIEW_COUNT,
}) => {
  if (!isEnabled || documentColors.length < minVisibleCount) {
    return null;
  }

  const previewColors = documentColors.slice(0, previewCount);
  const remainingCount = Math.max(documentColors.length - previewColors.length, 0);

  return (
    <button
      type="button"
      onClick={onSelectAll}
      aria-pressed={selectedColor === "all"}
      className={cn(
        "group flex items-center gap-[3px] p-0 transition-opacity hover:opacity-100",
        selectedColor === "all" ? "opacity-100" : "opacity-25"
      )}
    >
      <div className="flex items-center pr-4">
        {previewColors.map((colorName, index) => (
          <div
            key={`${colorName}-${index}`}
            className={cn(
              "-mr-4 h-8 w-8 rounded-full transition-transform duration-100 ease-in-out group-hover:scale-125",
              index > 0 ? "border border-white" : ""
            )}
            style={{
              backgroundColor: mapColorToHex(colorName),
              transitionDelay: `${index * STAGGER_DELAY_MS}ms`,
            }}
          />
        ))}
      </div>
      {remainingCount > 0 && (
        <span className="font-serif text-[16px] leading-[16px] text-black">
          +{remainingCount}
        </span>
      )}
    </button>
  );
};

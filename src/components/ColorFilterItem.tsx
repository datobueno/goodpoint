import React, { useMemo, useState } from "react";
import { cn } from "../lib/utils";
import { mapColorToHex } from "../lib/colorMap";

const filterIconUrl = "/icons/color-filter.svg";

type ColorFilterItemProps = {
  label: string;
  color?: string;
  isSelected?: boolean;
  onClick?: () => void;
  disableHover?: boolean;
};

export const ColorFilterItem = ({
  label,
  color,
  isSelected,
  onClick,
  disableHover = false
}: ColorFilterItemProps) => {
  const [isHovered, setIsHovered] = useState(false);
  const [isFocused, setIsFocused] = useState(false);
  const showLabel = disableHover ? false : isHovered || isFocused;
  const textClass = isSelected
    ? "text-[rgba(145,145,145,0.25)]"
    : "text-black";
  const normalizedLabel = label.trim().toLowerCase();
  const isNeutralLabel = normalizedLabel === "todos" || normalizedLabel === "sin color";
  const iconColor = useMemo(() => {
    const value = (color ?? label).trim();
    if (!value) return "#232323";
    if (isNeutralLabel) return normalizedLabel === "sin color" ? "#808080" : "#232323";
    if (/^#([0-9a-f]{3}){1,2}$/i.test(value)) {
      return value;
    }
    return mapColorToHex(value);
  }, [color, isNeutralLabel, label, normalizedLabel]);
  return (
    <button
      type="button"
      onClick={onClick}
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
      onFocus={() => setIsFocused(true)}
      onBlur={() => setIsFocused(false)}
      aria-pressed={isSelected}
      className="relative flex h-[32px] w-[32px] items-center justify-start overflow-visible"
    >
      <span className="flex items-center p-[4px] shrink-0">
        <span
          className="block h-[24px] w-[24px]"
          style={{
            backgroundColor: iconColor,
            WebkitMaskImage: `url(${filterIconUrl})`,
            WebkitMaskRepeat: "no-repeat",
            WebkitMaskSize: "contain",
            WebkitMaskPosition: "center",
            maskImage: `url(${filterIconUrl})`,
            maskRepeat: "no-repeat",
            maskSize: "contain",
            maskPosition: "center",
          }}
        />
      </span>
      <span
        className={cn(
          "absolute left-[32px] top-0 z-20 h-[32px] overflow-hidden transition-[max-width,opacity] duration-[180ms] ease-out",
          showLabel ? "max-w-[180px] opacity-100" : "max-w-0 opacity-0 pointer-events-none"
        )}
      >
        <span className="flex h-full w-[180px] items-center bg-gradient-to-r from-white from-[56.368%] to-[rgba(255,255,255,0)] pl-[10px] pr-[6px]">
          <span
            className={cn(
              "flex-1 font-medium text-[12px] leading-[16px] text-left whitespace-pre-wrap",
              textClass
            )}
            style={{ fontFamily: "IBM Plex Sans" }}
          >
            {label}
          </span>
        </span>
      </span>
    </button>
  );
};

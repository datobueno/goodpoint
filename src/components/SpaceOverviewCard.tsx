import React from "react";
import { cn } from "../lib/utils";

type SpaceOverviewCardProps = {
  name: string;
  highlightsCount: number;
  isActive?: boolean;
  onSelect?: () => void;
  className?: string;
};

export const SpaceOverviewCard: React.FC<SpaceOverviewCardProps> = ({
  name,
  highlightsCount,
  isActive = false,
  onSelect,
  className
}) => (
  <button
    type="button"
    onClick={onSelect}
    className={cn(
      "flex w-full flex-col gap-2 rounded-[6px] border border-black/10 bg-white p-4 text-left shadow-[0px_1px_2px_rgba(0,0,0,0.1)]",
      isActive && "ring-1 ring-black/20",
      className
    )}
  >
    <span
      className="text-[32px] leading-[32px] text-black"
      style={{ fontFamily: "DM Serif Display" }}
    >
      {name}
    </span>
    <span
      className="text-[12px] font-medium leading-[16px] text-black"
      style={{ fontFamily: "IBM Plex Sans" }}
    >
      {highlightsCount} Highlights
    </span>
  </button>
);

export default SpaceOverviewCard;

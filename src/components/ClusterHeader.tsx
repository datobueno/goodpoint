import React from "react";
import { cn } from "../lib/utils";
import { ChevronsDownUp, ChevronsUpDown } from "lucide-react";

type ClusterHeaderProps = {
  name: string;
  count: number;
  color?: string | null;
  isActive?: boolean;
  isExpanded?: boolean;
  onToggle?: () => void;
  className?: string;
};

export const ClusterHeader: React.FC<ClusterHeaderProps> = ({
  name,
  count,
  isActive = false,
  isExpanded = false,
  onToggle,
  className
}) => {
  const displayName = name?.trim() || "Add name";
  const isPlaceholder = !name?.trim();
  return (
    <button
      type="button"
      onClick={onToggle}
      className={cn(
        "flex h-[24px] w-full items-center justify-end gap-[8px] text-left transition",
        isExpanded && "px-[16px]",
        isActive && "opacity-80",
        className
      )}
    >
      <span
        className="flex flex-1 items-center justify-between gap-[10px] text-[12px] font-medium leading-[16px] text-black"
        style={{ fontFamily: "IBM Plex Sans" }}
      >
        <span className={cn("min-w-0 truncate", isPlaceholder && "text-[#919191]")}>
          {displayName}
        </span>
        <span className="shrink-0 text-right">{count} highlights</span>
      </span>
      {isExpanded ? (
        <ChevronsDownUp className="h-[24px] w-[24px] text-black" aria-hidden="true" />
      ) : (
        <ChevronsUpDown className="h-[24px] w-[24px] text-black" aria-hidden="true" />
      )}
    </button>
  );
};

export default ClusterHeader;

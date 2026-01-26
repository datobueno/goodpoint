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
        "flex h-[24px] w-full items-center justify-end gap-[8px] text-left",
        className
      )}
    >
      <span
        className="flex flex-1 items-center gap-[10px] text-[12px] font-medium leading-[16px] text-black"
        style={{ fontFamily: "IBM Plex Sans" }}
      >
        <span className={cn("flex-1 min-w-0 truncate", isPlaceholder && "text-[#919191]")}>
          {displayName}
        </span>
        <span className="flex flex-1 items-center justify-end gap-[2px] text-right">
          <span className="min-w-0">{count}</span>
          <span className="shrink-0">highlights</span>
        </span>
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

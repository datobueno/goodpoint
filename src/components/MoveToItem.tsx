import React from "react";
import { cn } from "../lib/utils";

type MoveToItemProps = {
  label: string;
  isActive?: boolean;
  showShortcut?: boolean;
  onSelect?: () => void;
};

export const MoveToItem: React.FC<MoveToItemProps> = ({
  label,
  isActive = false,
  showShortcut = false,
  onSelect
}) => (
  <button
    type="button"
    onClick={onSelect}
    className={cn(
      "flex w-full items-center gap-2 rounded-[4px] px-2 py-2 text-left",
      isActive ? "bg-[#f5f5f5]" : "bg-transparent"
    )}
  >
    <span
      className="flex-1 text-[14px] leading-[20px] text-black"
      style={{ fontFamily: "IBM Plex Sans" }}
    >
      {label}
    </span>
    {showShortcut && (
      <span
        className="text-[12px] leading-[16px] text-[#737373]"
        style={{ fontFamily: "IBM Plex Sans" }}
      >
        Enter
      </span>
    )}
  </button>
);

export default MoveToItem;

import React from "react";
import { X } from "lucide-react";

type SplitReaderDragOverlayProps = {
  label?: string | null;
};

export const SplitReaderDragOverlay: React.FC<SplitReaderDragOverlayProps> = ({ label }) => {
  if (!label) return null;

  return (
    <div className="flex min-w-[160px] items-center rounded-[8px] bg-white px-2 shadow-[0_16px_40px_rgba(0,0,0,0.16)] ring-1 ring-[#d4d4d4]">
      <span
        className="min-w-0 truncate text-[12px] font-normal leading-6 text-black"
        style={{ fontFamily: "Inter" }}
      >
        {label}
      </span>
      <X className="ml-4 h-4 w-4 shrink-0 text-[#737373]" />
    </div>
  );
};

export default SplitReaderDragOverlay;

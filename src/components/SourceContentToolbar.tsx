import React from "react";
import { ArrowLeft } from "lucide-react";
import { cn } from "../lib/utils";

type SourceContentToolbarProps = {
  onClose: () => void;
  actions?: React.ReactNode;
  className?: string;
};

export const SourceContentToolbar: React.FC<SourceContentToolbarProps> = ({
  onClose,
  actions,
  className
}) => (
  <div className={cn("flex h-[40px] items-center justify-between gap-[32px]", className)}>
    <div className="flex items-center gap-[12px]">
      <button
        type="button"
        onClick={onClose}
        className="flex h-6 w-6 items-center justify-center text-black transition-opacity hover:opacity-70"
        aria-label="Close source view"
      >
        <ArrowLeft className="h-5 w-5" />
      </button>
      <span
        className="text-[12px] font-medium leading-[16px] text-black"
        style={{ fontFamily: "IBM Plex Sans" }}
      >
        (esc)
      </span>
    </div>
    <div className="flex items-center gap-[32px]">
      {actions}
    </div>
  </div>
);

export default SourceContentToolbar;

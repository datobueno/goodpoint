import React from "react";
import { ArrowLeft } from "lucide-react";
import { cn } from "../lib/utils";
import { Button } from "./ui/button";

type SourceContentToolbarProps = {
  onClose: () => void;
  actions?: React.ReactNode;
  className?: string;
  hideClose?: boolean;
};

export const SourceContentToolbar: React.FC<SourceContentToolbarProps> = ({
  onClose,
  actions,
  className,
  hideClose = false,
}) => (
  <div className={cn("flex h-[40px] items-center justify-between gap-[32px]", className)}>
    <div className="flex items-center gap-[12px]">
      {!hideClose ? (
        <>
          <Button
            type="button"
            onClick={onClose}
            variant="ghost"
            size="icon"
            className="h-8 w-8 rounded-[10px] text-black hover:bg-black/[0.04]"
            aria-label="Close source view"
          >
            <ArrowLeft className="h-5 w-5" />
          </Button>
          <span
            className="text-[12px] font-medium leading-[16px] text-black"
            style={{ fontFamily: "IBM Plex Sans" }}
          >
            (esc)
          </span>
        </>
      ) : null}
    </div>
    <div className="flex items-center gap-[32px]">
      {actions}
    </div>
  </div>
);

export default SourceContentToolbar;

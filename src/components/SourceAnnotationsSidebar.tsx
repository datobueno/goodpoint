import React from "react";
import { PanelRightClose, Quote, TextQuote } from "lucide-react";
import { cn } from "../lib/utils";
import { Button } from "./ui/button";
import { ToggleGroup, ToggleGroupItem } from "./ui/toggle-group";

type SourceAnnotationsSidebarProps = {
  sourceTitle: string;
  summary?: React.ReactNode;
  mode: "annotations" | "outline";
  showOutlineToggle?: boolean;
  onModeChange?: (mode: "annotations" | "outline") => void;
  onClose?: () => void;
  className?: string;
  children: React.ReactNode;
};

export const SourceAnnotationsSidebar: React.FC<SourceAnnotationsSidebarProps> = ({
  sourceTitle,
  summary,
  mode,
  showOutlineToggle = false,
  onModeChange,
  onClose,
  className,
  children,
}) => {
  return (
    <aside
      className={cn(
        "flex h-[calc(100vh-32px)] w-full max-w-[288px] flex-col overflow-hidden rounded-[8px] bg-white shadow-[0_20px_25px_-5px_rgba(0,0,0,0.1),0_8px_10px_-6px_rgba(0,0,0,0.1)]",
        className
      )}
    >
      <div className="flex flex-col items-start gap-0 p-2">
        <div className="flex w-full items-center gap-2 p-2">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="h-6 w-6 rounded-[6px] p-0 text-[#171717] hover:bg-transparent"
            onClick={onClose}
            aria-label="Close annotations sidebar"
          >
            <PanelRightClose className="h-4 w-4" />
          </Button>
          {showOutlineToggle ? (
            <ToggleGroup
              type="single"
              value={mode}
              onValueChange={(value) => {
                if (value === "annotations" || value === "outline") {
                  onModeChange?.(value);
                }
              }}
              className="ml-auto gap-[10px] p-0"
              aria-label="Reader sidebar mode"
            >
              <ToggleGroupItem
                value="annotations"
                aria-label="Show highlights"
                className="h-6 w-6 rounded-none p-0 text-[#171717] data-[state=on]:bg-transparent data-[state=on]:text-[#171717] data-[state=on]:shadow-none"
              >
                <Quote className="h-4 w-4" />
              </ToggleGroupItem>
              <ToggleGroupItem
                value="outline"
                aria-label="Show document outline"
                className="h-6 w-6 rounded-none p-0 text-[#171717] data-[state=on]:bg-transparent data-[state=on]:text-[#171717] data-[state=on]:shadow-none"
              >
                <TextQuote className="h-4 w-4" />
              </ToggleGroupItem>
            </ToggleGroup>
          ) : null}
        </div>
      </div>
      <div className="flex flex-col items-start p-2 pt-0">
        <p
          className="flex h-8 w-full items-center px-2 text-[12px] font-normal leading-4 text-black opacity-70"
          style={{ fontFamily: "Inter" }}
        >
          {sourceTitle}
        </p>
        {summary ? <div className="w-full">{summary}</div> : null}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-2">{children}</div>
    </aside>
  );
};

export default SourceAnnotationsSidebar;

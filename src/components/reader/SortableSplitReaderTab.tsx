import React from "react";
import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { Button } from "../ui/button";
import sourceIcon from "../../assets/source-tabs/source.svg";
import closeIcon from "../../assets/source-tabs/close.svg";
import { cn } from "../../lib/utils";

type SplitReaderTabProps = {
  label: string;
  isActive: boolean;
  onSelect: () => void;
  onClose: () => void;
  className?: string;
};

type SortableSplitReaderTabProps = SplitReaderTabProps & {
  id: string;
  paneId: string;
};

export const SplitReaderTab: React.FC<SplitReaderTabProps> = ({
  label,
  isActive,
  onSelect,
  onClose,
  className,
}) => {
  return (
    <div
      className={cn(
        "flex h-10 w-60 shrink-0 select-none items-center gap-2 rounded-lg pl-3 pr-1 font-['Inter',sans-serif]",
        isActive ? "bg-[#f5f5f5] text-[#0a0a0a]" : "bg-background text-[#737373] hover:bg-[#e5e5e5]",
        className
      )}
    >
      <Button
        type="button"
        variant="ghost"
        onClick={onSelect}
        aria-pressed={isActive}
        title={label}
        className="h-full min-w-0 flex-1 justify-start gap-2 p-0 hover:bg-transparent"
      >
        <img src={sourceIcon} alt="" className="shrink-0" />
        <span className="truncate text-sm font-medium leading-5">{label}</span>
      </Button>
      <Button
        type="button"
        variant="ghost"
        size="icon"
        onPointerDown={(event) => event.stopPropagation()}
        onKeyDown={(event) => event.stopPropagation()}
        onClick={(event) => {
          event.stopPropagation();
          onClose();
        }}
        className="size-8 shrink-0 rounded-lg"
        aria-label={`Cerrar ${label}`}
      >
        <img src={closeIcon} alt="" />
      </Button>
    </div>
  );
};

export const SortableSplitReaderTab: React.FC<SortableSplitReaderTabProps> = ({
  id,
  label,
  isActive,
  paneId,
  onSelect,
  onClose,
}) => {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id,
    data: {
      type: "tab",
      paneId,
      hash: id,
    },
  });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition: transition || "transform 220ms cubic-bezier(0.2, 0, 0, 1)",
    zIndex: isDragging ? 20 : undefined,
    touchAction: "none" as const,
  };

  return (
    <div
      ref={setNodeRef}
      style={style}
      className={cn(
        "touch-none",
        isDragging && "cursor-grabbing",
        !isDragging && "cursor-grab"
      )}
      {...attributes}
      {...listeners}
    >
      <SplitReaderTab
        label={label}
        isActive={isActive}
        onSelect={onSelect}
        onClose={onClose}
        className={cn(
          "touch-none",
          isDragging && "shadow-[0_12px_24px_rgba(0,0,0,0.12)] opacity-95"
        )}
      />
    </div>
  );
};

export default SortableSplitReaderTab;

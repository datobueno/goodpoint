import React, { useEffect, useRef, useState } from "react";
import { cn } from "../lib/utils";
import { SpaceItem } from "./SpaceItem";

type SpacesBoardSpace = {
  id: string;
  name: string;
  count?: number;
};

type SpacesBoardRowData = {
  id: string;
  spaces: SpacesBoardSpace[];
  variant?: "filled" | "full";
};

type SpacesBoardProps = {
  rows: SpacesBoardRowData[];
  onSelectSpace?: (spaceId: string) => void;
  onCreateSpace?: (name?: string) => void;
  className?: string;
  rowClassName?: string;
};

const filledWidths = ["181.3px", "181.3px", "186px", "181.3px"];

const SpacesBoardRow: React.FC<{
  row: SpacesBoardRowData;
  onSelectSpace?: (spaceId: string) => void;
  onCreateSpace?: (name?: string) => void;
  className?: string;
  isCreating?: boolean;
  createName?: string;
  onCreateStart?: () => void;
  onCreateChange?: (value: string) => void;
  onCreateSubmit?: () => void;
  onCreateCancel?: () => void;
  createInputRef?: React.RefObject<HTMLInputElement>;
}> = ({
  row,
  onSelectSpace,
  onCreateSpace,
  className,
  isCreating,
  createName,
  onCreateStart,
  onCreateChange,
  onCreateSubmit,
  onCreateCancel,
  createInputRef
}) => {
  const skipBlurRef = useRef(false);
  const variant = row.variant ?? "filled";
  const isFull = variant === "full";
  const columnCount = isFull ? 6 : 4;
  const visibleSpaces = row.spaces.slice(0, isFull ? columnCount : columnCount - 1);
  const hasSpaces = row.spaces.length > 0;
  const createLabel = hasSpaces ? null : "First space +";

  const cells = isFull
    ? visibleSpaces.map((space) => ({ type: "space" as const, space }))
    : [
        ...visibleSpaces.map((space) => ({ type: "space" as const, space })),
        { type: "create" as const }
      ];

  return (
    <div className={cn("flex h-[128px] w-[1080px] border-y border-black", className)}>
      {Array.from({ length: columnCount }).map((_, index) => {
        const cell = cells[index];
        const showBorder = index < columnCount - 1;
        const isSpace = cell?.type === "space";
        const isCreate = cell?.type === "create";
        const isInteractive = (isSpace && Boolean(onSelectSpace)) || (isCreate && Boolean(onCreateSpace));
        const cellClasses = cn(
          "flex h-full items-end p-[16px] text-left",
          showBorder && "border-r border-dashed border-black",
          isFull ? "flex-1" : "shrink-0",
          isInteractive && "cursor-pointer hover:bg-[#f3f3f3] focus-visible:bg-[#f3f3f3]"
        );

        if (isSpace) {
          const content = (
            <SpaceItem
              name={cell.space.name}
              highlightsCount={cell.space.count ?? 0}
              size="lg"
              showCount
            />
          );
          const commonProps = {
            className: cellClasses,
            style: !isFull ? { width: filledWidths[index] } : undefined
          };
          if (onSelectSpace) {
            return (
              <button
                key={cell.space.id}
                type="button"
                onClick={() => onSelectSpace(cell.space.id)}
                {...commonProps}
              >
                {content}
              </button>
            );
          }
          return (
            <div key={cell.space.id} {...commonProps}>
              {content}
            </div>
          );
        }

        const createContent = isCreating ? (
          <input
            ref={createInputRef}
            value={createName ?? ""}
            onChange={(event) => onCreateChange?.(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                skipBlurRef.current = true;
                onCreateSubmit?.();
              }
              if (event.key === "Escape") {
                event.preventDefault();
                skipBlurRef.current = true;
                onCreateCancel?.();
              }
            }}
            onBlur={() => {
              if (skipBlurRef.current) {
                skipBlurRef.current = false;
                return;
              }
              if (createName && createName.trim()) {
                onCreateSubmit?.();
              } else {
                onCreateCancel?.();
              }
            }}
            placeholder="New space"
            className="w-full bg-transparent text-[18px] leading-[21px] text-black outline-none placeholder:text-black/10"
            style={{ fontFamily: "IBM Plex Sans" }}
          />
        ) : createLabel ? (
          <SpaceItem name={createLabel} size="lg" showCount={false} />
        ) : (
          <SpaceItem showPlusIcon />
        );
        const createProps = {
          className: cellClasses,
          style: !isFull ? { width: filledWidths[index] } : undefined
        };
        if (onCreateSpace) {
          if (isCreating) {
            return (
              <div key={`create-${index}`} {...createProps}>
                {createContent}
              </div>
            );
          }
          return (
            <button
              key={`create-${index}`}
              type="button"
              onClick={() => {
                if (isCreating) return;
                if (onCreateStart) {
                  onCreateStart();
                } else {
                  onCreateSpace();
                }
              }}
              aria-label="Create space"
              {...createProps}
            >
              {createContent}
            </button>
          );
        }
        return (
          <div key={`create-${index}`} {...createProps}>
            {createContent}
          </div>
        );
      })}
    </div>
  );
};

export const SpacesBoard: React.FC<SpacesBoardProps> = ({
  rows,
  onSelectSpace,
  onCreateSpace,
  className,
  rowClassName
}) => {
  const [isCreating, setIsCreating] = useState(false);
  const [createName, setCreateName] = useState("");
  const createInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (isCreating) {
      createInputRef.current?.focus();
    }
  }, [isCreating]);

  const handleCreateStart = () => {
    if (!onCreateSpace) return;
    setIsCreating(true);
    setCreateName("");
  };

  const handleCreateCancel = () => {
    setIsCreating(false);
    setCreateName("");
  };

  const handleCreateSubmit = () => {
    if (!onCreateSpace) return;
    const trimmed = createName.trim();
    onCreateSpace(trimmed || undefined);
    setIsCreating(false);
    setCreateName("");
  };

  return (
    <div className={cn("flex flex-col gap-[40px] p-[40px]", className)}>
      {rows.map((row) => (
        <SpacesBoardRow
          key={row.id}
          row={row}
          onSelectSpace={onSelectSpace}
          onCreateSpace={onCreateSpace}
          className={rowClassName}
          isCreating={isCreating}
          createName={createName}
          onCreateStart={handleCreateStart}
          onCreateChange={setCreateName}
          onCreateSubmit={handleCreateSubmit}
          onCreateCancel={handleCreateCancel}
          createInputRef={createInputRef}
        />
      ))}
    </div>
  );
};

export default SpacesBoard;

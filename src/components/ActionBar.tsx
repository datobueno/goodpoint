import React, { useMemo } from "react";
import { cn } from "../lib/utils";
import type { MoveToItemData } from "./MoveToDropdown";
import { Button } from "./ui/button";
import { Checkbox } from "./ui/checkbox";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuShortcut,
  DropdownMenuTrigger
} from "./ui/dropdown-menu";

type ActionBarProps = {
  selectedCount: number;
  totalCount: number;
  items: MoveToItemData[];
  isOpen: boolean;
  onOpenChange?: (open: boolean) => void;
  onSelectItem?: (item: MoveToItemData) => void;
  onToggleSelectAll?: () => void;
  className?: string;
};

export const ActionBar: React.FC<ActionBarProps> = ({
  selectedCount,
  totalCount,
  items,
  isOpen,
  onOpenChange,
  onSelectItem,
  onToggleSelectAll,
  className
}) => {
  const hasItems = useMemo(() => items.length > 0, [items.length]);
  const allSelected = selectedCount === totalCount && totalCount > 0;
  const someSelected = selectedCount > 0 && selectedCount < totalCount;

  return (
    <div className={cn("flex items-center gap-2 rounded-md border bg-background p-1 shadow-sm", className)}>
      {/* Move to dropdown */}
      <DropdownMenu open={isOpen} onOpenChange={onOpenChange}>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="sm">
            Move to
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent className="w-56 font-['Inter']">
          {hasItems ? (
            <>
              <DropdownMenuLabel>Spaces</DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuGroup>
                {items.map((item) => (
                  <DropdownMenuItem
                    key={item.id}
                    onSelect={() => onSelectItem?.(item)}
                  >
                    <span className="flex-1">{item.label}</span>
                    {!item.isNew && <DropdownMenuShortcut>Enter</DropdownMenuShortcut>}
                  </DropdownMenuItem>
                ))}
              </DropdownMenuGroup>
            </>
          ) : (
            <DropdownMenuItem disabled>No spaces yet</DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>

      {/* Checkbox con contador */}
      <div className="flex items-center gap-2 px-3 py-1.5">
        <span className="text-sm font-medium">
          {selectedCount > 0 ? `${selectedCount} selected` : `${totalCount} highlight${totalCount !== 1 ? 's' : ''}`}
        </span>
        <Checkbox
          checked={allSelected ? true : someSelected ? "indeterminate" : false}
          onCheckedChange={onToggleSelectAll}
        />
      </div>
    </div>
  );
};

export default ActionBar;

import React, { useMemo } from "react";
import { cn } from "../lib/utils";
import type { MoveToItemData } from "./MoveToDropdown";
import {
  Menubar,
  MenubarCheckboxItem,
  MenubarContent,
  MenubarItem,
  MenubarMenu,
  MenubarShortcut,
  MenubarTrigger
} from "./ui/menubar";

type MoveToMenuProps = {
  selectedCount: number;
  totalCount: number;
  items: MoveToItemData[];
  isOpen: boolean;
  activeIndex?: number;
  onOpenChange?: (open: boolean) => void;
  onSelectItem?: (item: MoveToItemData) => void;
  onToggleSelectAll?: () => void;
  className?: string;
};

export const MoveToMenu: React.FC<MoveToMenuProps> = ({
  selectedCount,
  totalCount,
  items,
  isOpen,
  activeIndex = 0,
  onOpenChange,
  onSelectItem,
  onToggleSelectAll,
  className
}) => {
  const hasItems = useMemo(() => items.length > 0, [items.length]);
  const allSelected = selectedCount === totalCount && totalCount > 0;
  const someSelected = selectedCount > 0 && selectedCount < totalCount;

  return (
    <div className={className}>
      <Menubar>
        {/* Primer menú - Move to con spaces */}
        <MenubarMenu
          open={isOpen}
          onOpenChange={onOpenChange}
        >
          <MenubarTrigger>
            Move to
          </MenubarTrigger>
          {hasItems && (
            <MenubarContent>
              {items.map((item, idx) => (
                <MenubarItem
                  key={item.id}
                  onSelect={() => onSelectItem?.(item)}
                  className={cn(
                    idx === activeIndex && "bg-accent text-accent-foreground"
                  )}
                >
                  <span className="flex-1">{item.label}</span>
                  {!item.isNew && <MenubarShortcut>Enter</MenubarShortcut>}
                </MenubarItem>
              ))}
            </MenubarContent>
          )}
        </MenubarMenu>

        {/* Segundo menú - Count con checkbox integrado en el trigger */}
        <MenubarMenu>
          <MenubarTrigger 
            onClick={(e) => {
              e.preventDefault();
              onToggleSelectAll?.();
            }}
            className="gap-2"
          >
            <input
              type="checkbox"
              checked={allSelected}
              ref={(el) => {
                if (el) el.indeterminate = someSelected;
              }}
              onChange={() => {}}
              className="cursor-pointer"
            />
            {totalCount} highlight{totalCount !== 1 ? 's' : ''}
          </MenubarTrigger>
        </MenubarMenu>
      </Menubar>
    </div>
  );
};

export default MoveToMenu;

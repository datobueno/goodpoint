import React from "react";
import { MoveToItem } from "./MoveToItem";

export type MoveToItemData = {
  id: string;
  label: string;
  isNew?: boolean;
};

type MoveToDropdownProps = {
  items: MoveToItemData[];
  activeIndex?: number;
  onSelectItem?: (item: MoveToItemData) => void;
};

export const MoveToDropdown: React.FC<MoveToDropdownProps> = ({
  items,
  activeIndex = 0,
  onSelectItem
}) => (
  <div className="absolute left-0 top-11 w-[192px] rounded-[6px] border border-black/10 bg-white shadow-[0px_4px_6px_-1px_rgba(0,0,0,0.1),0px_2px_4px_-2px_rgba(0,0,0,0.1)]">
    <div className="flex flex-col gap-1 px-1 py-1">
      {items.map((item, idx) => (
        <MoveToItem
          key={item.id}
          label={item.label}
          isActive={idx === activeIndex}
          showShortcut={!item.isNew}
          onSelect={onSelectItem ? () => onSelectItem(item) : undefined}
        />
      ))}
    </div>
  </div>
);

export default MoveToDropdown;

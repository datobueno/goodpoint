import React from "react";
import { useDroppable } from "@dnd-kit/core";
import { horizontalListSortingStrategy, SortableContext } from "@dnd-kit/sortable";
import { Plus } from "lucide-react";
import type { SourceListItem } from "../../types";
import { cn } from "../../lib/utils";
import type { SplitPaneState } from "./split-reader-types";
import { SortableSplitReaderTab } from "./SortableSplitReaderTab";

type SplitReaderTabStripProps = {
  pane: SplitPaneState;
  focused: boolean;
  getReaderTabMeta: (pdfHash: string) => SourceListItem;
  onSelectTab: (paneId: string, pdfHash: string) => void;
  onCloseTab: (pdfHash: string) => void;
  onOpenSourcePicker: (paneId: string) => void;
  trailingControls?: React.ReactNode;
};

export const SplitReaderTabStrip: React.FC<SplitReaderTabStripProps> = ({
  pane,
  focused,
  getReaderTabMeta,
  onSelectTab,
  onCloseTab,
  onOpenSourcePicker,
  trailingControls,
}) => {
  const { setNodeRef, isOver } = useDroppable({
    id: `pane:${pane.id}`,
    data: {
      type: "pane",
      paneId: pane.id,
    },
  });

  return (
    <div
      ref={setNodeRef}
      className={cn(
        "flex h-12 w-full items-center justify-between overflow-hidden border-b border-[#e5e5e5] bg-white pl-2 pr-4 py-1 transition-colors duration-200",
        isOver && "bg-[#fafafa]"
      )}
    >
      <div className="flex min-w-0 flex-1 items-center overflow-hidden">
        <div className="flex min-w-0 flex-1 items-center overflow-x-auto scrollbar-hidden">
          <SortableContext items={pane.hashes} strategy={horizontalListSortingStrategy}>
            {pane.hashes.map((hash) => {
              const tab = getReaderTabMeta(hash);
              const pdfHash = (tab.pdf_hash || "").trim();
              const tabLabel = (tab.title || tab.source || pdfHash).trim() || pdfHash;
              return (
                <SortableSplitReaderTab
                  key={pdfHash || tab.source}
                  id={pdfHash}
                  label={tabLabel}
                  isActive={pane.activeHash === pdfHash}
                  paneId={pane.id}
                  onSelect={() => onSelectTab(pane.id, pdfHash)}
                  onClose={() => onCloseTab(pdfHash)}
                />
              );
            })}
          </SortableContext>
        </div>
        <button
          type="button"
          onClick={() => onOpenSourcePicker(pane.id)}
          className="ml-2 shrink-0 text-[#c4c4c4] transition-colors hover:text-[#a3a3a3] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/20"
          aria-label="Open source picker"
        >
          <Plus className="h-4 w-4" />
        </button>
      </div>
      {focused && trailingControls ? (
        <div className="ml-3 flex min-w-0 shrink items-center justify-end gap-2 overflow-hidden">{trailingControls}</div>
      ) : null}
    </div>
  );
};

export default SplitReaderTabStrip;

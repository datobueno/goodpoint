import React from "react";
import { Plus } from "lucide-react";
import type { CreateHighlightPayload, Slide, SourceListItem } from "../../types";
import { SourceTextPanel } from "../SourceTextPanel";
import { SplitReaderTabStrip } from "./SplitReaderTabStrip";
import type { SplitPaneState } from "./split-reader-types";

type SplitReaderPaneProps = {
  pane: SplitPaneState;
  paneCount?: number;
  focused: boolean;
  selected?: boolean;
  onActivatePane?: (paneId: string) => void;
  getReaderTabMeta: (pdfHash: string) => SourceListItem;
  onSelectTab: (paneId: string, pdfHash: string) => void;
  onCloseTab: (pdfHash: string) => void;
  onOpenSourcePicker: (paneId: string) => void;
  trailingControls?: React.ReactNode;
  paneText: string;
  paneError: string | null;
  paneLoading: boolean;
  resolvedSourcePdfHash?: string | null;
  displayHighlights: Slide[];
  activeHighlightId: string | null;
  searchQuery: string;
  activeMatchIndex: number;
  isSearchActiveMatch?: boolean;
  onMatchCountChange?: (count: number) => void;
  documentColors: string[];
  systemColors: string[];
  onHighlightColorChange?: (highlightId: string, colorHex: string) => void;
  onCreateHighlight?: (payload: CreateHighlightPayload) => Promise<void> | void;
  onRemoveHighlight?: (highlightId: string) => void;
  outlineAnchorText?: string;
  outlineAnchorToken?: number;
};

export const SplitReaderPane: React.FC<SplitReaderPaneProps> = ({
  pane,
  paneCount = 1,
  focused,
  selected = false,
  onActivatePane,
  getReaderTabMeta,
  onSelectTab,
  onCloseTab,
  onOpenSourcePicker,
  trailingControls,
  paneText,
  paneError,
  paneLoading,
  resolvedSourcePdfHash,
  displayHighlights,
  activeHighlightId,
  searchQuery,
  activeMatchIndex,
  isSearchActiveMatch = false,
  onMatchCountChange,
  documentColors,
  systemColors,
  onHighlightColorChange,
  onCreateHighlight,
  onRemoveHighlight,
  outlineAnchorText,
  outlineAnchorToken,
}) => {
  const activePaneHash = pane.activeHash || pane.hashes[0] || "";
  const hasActiveDocument = Boolean(activePaneHash);
  const sourceLabel = hasActiveDocument ? getReaderTabMeta(activePaneHash).source : "Sin fuente";
  const showInteractiveHighlights = activePaneHash === resolvedSourcePdfHash;
  const isDenseLayout = paneCount >= 3;

  return (
    <div
      className={selected
        ? "flex min-w-0 w-full flex-col gap-12 overflow-hidden border-l border-[#171717] ring-1 ring-inset ring-[#171717] first:border-l-0"
        : "flex min-w-0 w-full flex-col gap-12 overflow-hidden border-l border-[#e5e5e5] first:border-l-0"}
      onMouseDown={(event) => {
        const target = event.target as HTMLElement | null;
        if (
          target?.closest?.(
            "button,input,textarea,select,a,[role='button'],[role='link']"
          )
        ) {
          return;
        }
        onActivatePane?.(pane.id);
      }}
    >
      <SplitReaderTabStrip
        pane={pane}
        focused={focused}
        getReaderTabMeta={getReaderTabMeta}
        onSelectTab={onSelectTab}
        onCloseTab={onCloseTab}
        onOpenSourcePicker={onOpenSourcePicker}
        trailingControls={trailingControls}
      />
      <div className={isDenseLayout ? "flex min-h-0 flex-1 flex-col items-center px-4 pt-6" : "flex min-h-0 flex-1 flex-col items-center px-8 pt-8 lg:px-14"}>
        {hasActiveDocument ? (
          <div className="h-[calc(100vh-168px)] w-full overflow-y-auto scrollbar-hidden">
            <SourceTextPanel
              className={isDenseLayout ? "mx-auto w-full max-w-full" : "mx-auto w-full max-w-[704px]"}
              fullText={paneText}
              highlights={showInteractiveHighlights ? displayHighlights : []}
              activeHighlightId={showInteractiveHighlights ? activeHighlightId : null}
              searchQuery={searchQuery}
              activeMatchIndex={isSearchActiveMatch ? activeMatchIndex : -1}
              onMatchCountChange={onMatchCountChange}
              documentColors={documentColors}
              systemColors={systemColors}
              onHighlightColorChange={showInteractiveHighlights ? onHighlightColorChange : undefined}
              onCreateHighlight={showInteractiveHighlights ? onCreateHighlight : undefined}
              onRemoveHighlight={showInteractiveHighlights ? onRemoveHighlight : undefined}
              sourceLabel={sourceLabel}
              pdfHash={activePaneHash}
              isLoading={paneLoading}
              error={paneError}
              outlineAnchorText={showInteractiveHighlights ? outlineAnchorText : undefined}
              outlineAnchorToken={showInteractiveHighlights ? outlineAnchorToken : undefined}
            />
          </div>
        ) : (
          <div className="flex h-[calc(100vh-168px)] w-full items-center justify-center rounded-[8px] border border-dashed border-[#e5e5e5] bg-[#fcfcfc]">
            <button
              type="button"
              onClick={() => onOpenSourcePicker(pane.id)}
              className="flex items-center gap-2 rounded-[8px] px-3 py-2 text-[12px] text-[#525252] transition-colors hover:bg-[#f5f5f5] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black/20"
              style={{ fontFamily: "Inter" }}
            >
              <Plus className="h-4 w-4" />
              Open source in this split
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

export default SplitReaderPane;

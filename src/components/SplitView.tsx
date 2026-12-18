import { useId, type ReactNode } from "react";
import { Plus } from "lucide-react";
import { SplitReaderTab } from "./reader/SortableSplitReaderTab";
import { Button } from "./ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuGroup,
  DropdownMenuItem, DropdownMenuLabel, DropdownMenuTrigger,
} from "./ui/dropdown-menu";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "./ui/resizable";
import { Separator } from "./ui/separator";
import { cn } from "../lib/utils";
import chevronDown from "../assets/source-tabs/chevron-down.svg";

export type SplitViewTab = {
  id: string;
  label: string;
  content: ReactNode;
};

export type SplitViewPane = {
  id: string;
  tabs: SplitViewTab[];
  activeTabId: string | null;
};

export type SplitViewProps = {
  panes: SplitViewPane[];
  onPanesChange: (panes: SplitViewPane[]) => void;
  /** Sources offered in each pane's menu, including previously closed tabs. */
  availableTabs?: SplitViewTab[];
  orientation?: "horizontal" | "vertical";
  className?: string;
};

/** Controlled, resizable workspace with independent source navigation per pane. */
export function SplitView({
  panes, onPanesChange, availableTabs = [], orientation = "horizontal", className,
}: SplitViewProps) {
  const instanceId = useId();

  const selectTab = (paneId: string, tab: SplitViewTab) => {
    onPanesChange(panes.map((pane) => pane.id === paneId ? {
      ...pane,
      tabs: pane.tabs.some((item) => item.id === tab.id) ? pane.tabs : [...pane.tabs, tab],
      activeTabId: tab.id,
    } : pane));
  };

  const closeTab = (paneId: string, tabId: string) => {
    onPanesChange(panes.map((pane) => {
      if (pane.id !== paneId) return pane;
      const index = pane.tabs.findIndex((tab) => tab.id === tabId);
      const tabs = pane.tabs.filter((tab) => tab.id !== tabId);
      return {
        ...pane, tabs,
        activeTabId: pane.activeTabId === tabId
          ? tabs[Math.min(index, tabs.length - 1)]?.id ?? null
          : pane.activeTabId,
      };
    }));
  };

  return (
    <ResizablePanelGroup
      orientation={orientation}
      className={cn("min-h-0 min-w-0 bg-background", className)}
    >
      {panes.flatMap((pane, index) => {
        const activeTab = pane.tabs.find((tab) => tab.id === pane.activeTabId) ?? pane.tabs[0];
        const menuTabs = [...pane.tabs, ...availableTabs.filter((tab) => !pane.tabs.some((item) => item.id === tab.id))];
        const panelId = `${instanceId}-${pane.id}`;
        return [
          ...(index > 0 ? [
            <ResizableHandle
              key={`handle-${pane.id}`}
              orientation={orientation}
              withHandle
            />,
          ] : []),
          <ResizablePanel
            key={pane.id}
            id={pane.id}
            defaultSize={`${100 / panes.length}%`}
            minSize="12%"
            className="flex min-h-0 min-w-0 flex-col overflow-hidden"
          >
            <nav aria-label={`Fuentes del panel ${index + 1}`} className="flex h-14 shrink-0 items-end gap-2 px-2 pt-4">
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="ghost" size="icon" className="mb-1 size-8 shrink-0 rounded-lg" aria-label={`Lista de fuentes del panel ${index + 1}`}>
                    <img src={chevronDown} alt="" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start" className="max-h-80 max-w-80 overflow-y-auto">
                  <DropdownMenuLabel>Fuentes disponibles</DropdownMenuLabel>
                  <DropdownMenuGroup>
                    {menuTabs.map((tab) => (
                      <DropdownMenuItem key={tab.id} onSelect={() => selectTab(pane.id, tab)} aria-current={activeTab?.id === tab.id ? "true" : undefined}>
                        <span className="truncate">{tab.label}</span>
                      </DropdownMenuItem>
                    ))}
                    {menuTabs.length === 0 ? <DropdownMenuItem disabled>Sin fuentes disponibles</DropdownMenuItem> : null}
                  </DropdownMenuGroup>
                </DropdownMenuContent>
              </DropdownMenu>
              <div className="flex min-w-0 flex-1 items-center gap-2 overflow-x-auto scrollbar-hidden">
                {pane.tabs.map((tab, tabIndex) => (
                  <div key={tab.id} className="flex shrink-0 items-center gap-2">
                    {tabIndex > 0 ? <Separator orientation="vertical" className="h-5" /> : null}
                    <SplitReaderTab
                      label={tab.label}
                      isActive={activeTab?.id === tab.id}
                      onSelect={() => selectTab(pane.id, tab)}
                      onClose={() => closeTab(pane.id, tab.id)}
                    />
                  </div>
                ))}
              </div>
            </nav>
            <section id={panelId} aria-label={activeTab?.label ?? "Panel sin fuente"} className="min-h-0 flex-1 overflow-auto">
              {activeTab ? activeTab.content : (
                <div className="flex h-full min-h-40 items-center justify-center">
                  {availableTabs[0] ? (
                    <Button variant="outline" onClick={() => selectTab(pane.id, availableTabs[0])}>
                      <Plus aria-hidden="true" />Abrir fuente
                    </Button>
                  ) : <p className="text-sm text-muted-foreground">Sin fuentes abiertas</p>}
                </div>
              )}
            </section>
          </ResizablePanel>,
        ];
      })}
    </ResizablePanelGroup>
  );
}

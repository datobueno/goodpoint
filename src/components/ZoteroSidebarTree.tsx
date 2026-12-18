import { type ReactNode, useState } from "react";
import {
  AlertTriangle,
  ChevronRight,
  FileText,
  FolderClosed,
  FolderOpen,
  Loader2,
} from "lucide-react";

import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSkeleton,
  SidebarMenuSub,
  SidebarMenuSubItem,
} from "./ui/sidebar";
import type { ZoteroCollectionNode, ZoteroItemNode, ZoteroTreeNode } from "../types";
import { cn } from "../lib/utils";


type ZoteroSidebarTreeProps = {
  nodes: ZoteroTreeNode[];
  loading?: boolean;
  selectedCollectionKey: string | null;
  selectedItemKey: string | null;
  onSelectCollection: (collection: ZoteroCollectionNode) => void;
  onSelectItem: (item: ZoteroItemNode) => void;
};

const isProcessingItem = (item: ZoteroItemNode) =>
  item.processing_status === "annotations_loading" || item.processing_status === "materializing";

const isInteractableItem = (item: ZoteroItemNode) =>
  item.has_pdf_attachment && !isProcessingItem(item);

const showWarning = (item: ZoteroItemNode) =>
  !item.has_pdf_attachment ||
  item.processing_status === "missing_attachment" ||
  item.processing_status === "annotations_failed" ||
  item.processing_status === "materialization_failed";

const buildCountLabel = (collection: ZoteroCollectionNode) => {
  if (collection.processing_item_count > 0) {
    return `${collection.processed_item_count}/${collection.item_count}`;
  }
  if (collection.item_count > 0) {
    return `${collection.item_count}`;
  }
  return null;
};

export function ZoteroSidebarTree({
  nodes,
  loading = false,
  selectedCollectionKey,
  selectedItemKey,
  onSelectCollection,
  onSelectItem,
}: ZoteroSidebarTreeProps) {
  const [expandedKeys, setExpandedKeys] = useState<Record<string, boolean>>({});

  const toggleCollection = (collectionKey: string) => {
    setExpandedKeys((previous) => ({
      ...previous,
      [collectionKey]: !previous[collectionKey],
    }));
  };

  const isExpanded = (collectionKey: string, depth: number) =>
    expandedKeys[collectionKey] ?? depth === 0;

  const renderItem = (item: ZoteroItemNode, depth: number) => {
    const processing = isProcessingItem(item);
    const interactable = isInteractableItem(item);
    const warning = showWarning(item);
    const content = (
      <>
        <FileText className="h-4 w-4 shrink-0" />
        <span className="min-w-0 flex-1 truncate">{item.title}</span>
        {processing ? <Loader2 className="ml-auto h-3.5 w-3.5 shrink-0 animate-spin text-muted-foreground" /> : null}
        {!processing && warning ? <AlertTriangle className="ml-auto h-3.5 w-3.5 shrink-0 text-amber-600" /> : null}
      </>
    );

    if (depth === 0) {
      return (
        <SidebarMenuItem key={item.key}>
          <SidebarMenuButton
            isActive={selectedItemKey === item.key}
            tooltip={item.title}
            disabled={!interactable}
            className={cn(!interactable && "cursor-not-allowed opacity-60")}
            onClick={() => {
              if (!interactable) return;
              onSelectItem(item);
            }}
          >
            {content}
          </SidebarMenuButton>
        </SidebarMenuItem>
      );
    }

    return (
      <SidebarMenuSubItem key={item.key}>
        <SidebarMenuButton asChild isActive={selectedItemKey === item.key} tooltip={item.title}>
          <button
            type="button"
            className={cn("w-full", !interactable && "cursor-not-allowed opacity-60")}
            disabled={!interactable}
            onClick={() => {
              if (!interactable) return;
              onSelectItem(item);
            }}
          >
            {content}
          </button>
        </SidebarMenuButton>
      </SidebarMenuSubItem>
    );
  };

  const renderCollectionRow = (collection: ZoteroCollectionNode, depth: number) => {
    const expanded = isExpanded(collection.key, depth);
    const icon = expanded ? <FolderOpen className="h-4 w-4 shrink-0" /> : <FolderClosed className="h-4 w-4 shrink-0" />;
    const countLabel = buildCountLabel(collection);
    const content = (
      <>
        <span
          className="flex h-4 w-4 shrink-0 items-center justify-center text-muted-foreground"
          role="button"
          tabIndex={0}
          onClick={(event) => {
            event.stopPropagation();
            toggleCollection(collection.key);
          }}
          onKeyDown={(event) => {
            if (event.key !== "Enter" && event.key !== " ") return;
            event.preventDefault();
            event.stopPropagation();
            toggleCollection(collection.key);
          }}
        >
          <ChevronRight className={cn("h-3.5 w-3.5 transition-transform", expanded && "rotate-90")} />
        </span>
        {icon}
        <span className="min-w-0 flex-1 truncate">{collection.name}</span>
        {collection.processing_item_count > 0 ? (
          <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-muted-foreground" />
        ) : null}
        {countLabel ? <span className="ml-1 shrink-0 text-[11px] text-muted-foreground">{countLabel}</span> : null}
      </>
    );

    if (depth === 0) {
      return (
        <SidebarMenuItem key={collection.key}>
          <SidebarMenuButton
            isActive={selectedCollectionKey === collection.key}
            tooltip={collection.name}
            onClick={() => onSelectCollection(collection)}
          >
            {content}
          </SidebarMenuButton>
          {expanded && collection.children.length ? (
            <SidebarMenuSub>{renderNodes(collection.children, depth + 1)}</SidebarMenuSub>
          ) : null}
        </SidebarMenuItem>
      );
    }

    return (
      <SidebarMenuSubItem key={collection.key}>
        <SidebarMenuButton asChild isActive={selectedCollectionKey === collection.key} tooltip={collection.name}>
          <button type="button" className="w-full" onClick={() => onSelectCollection(collection)}>
            {content}
          </button>
        </SidebarMenuButton>
        {expanded && collection.children.length ? (
          <SidebarMenuSub>{renderNodes(collection.children, depth + 1)}</SidebarMenuSub>
        ) : null}
      </SidebarMenuSubItem>
    );
  };

  const renderNodes = (treeNodes: ZoteroTreeNode[], depth: number): ReactNode =>
    treeNodes.map((node) =>
      node.type === "collection"
        ? renderCollectionRow(node, depth)
        : renderItem(node, depth)
    );

  if (loading && !nodes.length) {
    return (
      <SidebarMenu>
        {Array.from({ length: 4 }).map((_, index) => (
          <SidebarMenuItem key={`zotero-skeleton-${index}`}>
            <SidebarMenuSkeleton showIcon />
          </SidebarMenuItem>
        ))}
      </SidebarMenu>
    );
  }

  if (!nodes.length) {
    return <div className="px-2 py-2 text-xs text-muted-foreground">No hay artículos sincronizados.</div>;
  }

  return <SidebarMenu>{renderNodes(nodes, 0)}</SidebarMenu>;
}

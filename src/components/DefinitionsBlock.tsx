import React, { useState } from "react";
import { BookOpen, ChevronDown, ChevronUp } from "lucide-react";

type DefinitionsBlockProps = {
  definitions: Array<{
    id: string;
    text: string;
    color: string;
    score?: number;
    embedding_text?: string;  // IMP-UI-0303
  }>;
  status: "assigned" | "empty";
  onExpand?: () => void;
  showAll?: boolean;
};

export const DefinitionsBlock: React.FC<DefinitionsBlockProps> = ({
  definitions,
  status,
  onExpand,
  showAll = false
}) => {
  const [expandedIds, setExpandedIds] = useState<Set<string>>(new Set());
  
  const toggleContext = (id: string) => {
    setExpandedIds(prev => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  };
  if (status === "empty") {
    return (
      <div className="rounded-lg border border-border/50 bg-muted/20 px-4 py-3">
        <div className="flex items-center gap-2 mb-2">
          <BookOpen className="h-4 w-4 text-muted-foreground" />
          <h4 className="text-sm font-semibold text-foreground">📚 Definiciones y contexto</h4>
        </div>
        <p className="text-xs text-muted-foreground">
          Sin definiciones relevantes para este término.
        </p>
      </div>
    );
  }

  const itemsToShow = showAll ? definitions : definitions.slice(0, 3);
  const hasMore = definitions.length > 3;

  return (
    <div className="rounded-lg border border-yellow-200 bg-yellow-50/30 px-4 py-3">
      <div className="flex items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-yellow-700" />
          <h4 className="text-sm font-semibold text-foreground">📚 Definiciones y contexto</h4>
        </div>
        {hasMore && !showAll && (
          <button
            onClick={onExpand}
            className="text-xs text-yellow-700 hover:text-yellow-900 font-medium"
          >
            Ver más {definitions.length - 3}
          </button>
        )}
      </div>
      <ul className="space-y-2">
        {itemsToShow.map((item) => {
          const ctx = item.embedding_text || item.text;
          const highlight = item.text;
          const hasContext = !!ctx;
          const isExpanded = expandedIds.has(item.id);

          const renderContextLine = () => {
            const parts = ctx.split(new RegExp(`(${highlight.replace(/[.*+?^${}()|[\\]\\\\]/g, "\\\\$&")})`, "i"));
            return (
              <span className="text-xs leading-snug text-gray-500">
                {parts.map((part, idx) =>
                  part.toLowerCase() === highlight.toLowerCase() ? (
                    <span key={idx} className="font-semibold text-foreground">
                      {part}
                    </span>
                  ) : (
                    <span key={idx}>{part}</span>
                  )
                )}
              </span>
            );
          };

          return (
            <li
              key={item.id}
              className="text-xs border-l-2 border-yellow-500 pl-3 py-1"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex-1">
                  {hasContext ? (
                    <>
                      <button
                        onClick={() => toggleContext(item.id)}
                        className="mb-1 inline-flex items-center gap-1 text-[11px] text-gray-400 hover:text-gray-600"
                      >
                        {isExpanded ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                        {isExpanded ? "Ocultar contexto" : "Ver contexto"}
                      </button>
                      {isExpanded ? (
                        <div className="space-y-1">{renderContextLine()}</div>
                      ) : (
                        <span className="font-semibold text-foreground">{highlight}</span>
                      )}
                    </>
                  ) : (
                    <span className="font-semibold text-foreground">{highlight}</span>
                  )}
                </div>
              </div>
              <div className="text-[11px] text-gray-400 mt-1">ID: {item.id}</div>
            </li>
          );
        })}
      </ul>
    </div>
  );
};

import React from "react";
import { FileSpreadsheet } from "lucide-react";
import { Button } from "./ui/button";
import { cn } from "../lib/utils";

type ExcelDownloadButtonProps = {
  disabled?: boolean;
  onClick?: () => void;
  helperText?: string;
  helperTone?: "default" | "error";
};

export const ExcelDownloadButton: React.FC<ExcelDownloadButtonProps> = ({
  disabled = false,
  onClick,
  helperText,
  helperTone = "default"
}) => {
  return (
    <div className="rounded-2xl border bg-white/80 p-4 shadow-sm glass">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-[11px] uppercase tracking-[0.24em] text-muted-foreground">Export</p>
          <p className="text-sm font-semibold text-foreground">Descargar Excel</p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onClick}
          disabled={disabled}
          className="gap-2"
        >
          <FileSpreadsheet className="h-4 w-4" />
          Excel
        </Button>
      </div>
      {helperText ? (
        <p
          className={cn(
            "mt-2 text-xs",
            helperTone === "error" ? "text-destructive" : "text-muted-foreground",
            disabled && helperTone !== "error" && "text-muted-foreground/70"
          )}
        >
          {helperText}
        </p>
      ) : null}
    </div>
  );
};

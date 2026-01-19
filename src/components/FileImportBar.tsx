import React, { useId, useRef } from "react";
import { Upload, FileDown, Loader2 } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Badge } from "./ui/badge";
import { cn } from "../lib/utils";

type FileImportBarProps = {
  selectedFileName?: string;
  onFileSelected: (file: File | null) => void;
  onImport: () => void;
  canImport: boolean;
  isImporting: boolean;
  helperText?: string;
};

const ACCEPTED_TYPES = ".csv,.xlsx,.xls";

export const FileImportBar: React.FC<FileImportBarProps> = ({
  selectedFileName,
  onFileSelected,
  onImport,
  canImport,
  isImporting,
  helperText
}) => {
  const inputId = useId();
  const inputRef = useRef<HTMLInputElement | null>(null);

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const [file] = Array.from(event.target.files || []);
    onFileSelected(file ?? null);
    event.target.value = "";
  };

  return (
    <div className="rounded-2xl border bg-white/80 p-4 shadow-sm glass">
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="space-y-1">
          <p className="text-[11px] uppercase tracking-[0.24em] text-muted-foreground">Web importer</p>
          <div className="flex flex-wrap items-center gap-3 text-sm font-semibold text-foreground">
            <span>Color + Texto → Slides</span>
            <Badge variant="secondary" className="hidden md:inline-flex">CSV / Excel</Badge>
          </div>
        </div>
        <div className="flex flex-col gap-2 md:flex-row md:items-center md:gap-3 w-full md:w-auto">
          <div className="flex items-center gap-2 rounded-xl border bg-white/90 px-3 py-2 shadow-sm">
            <Label htmlFor={inputId} className="sr-only">
              Seleccionar archivo
            </Label>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="gap-2"
              onClick={() => inputRef.current?.click()}
            >
              <Upload className="h-4 w-4" />
              <span>Elegir archivo</span>
            </Button>
            <div className={cn("text-xs text-muted-foreground max-w-[160px] md:max-w-[220px] truncate", !selectedFileName && "text-muted-foreground/80")}>
              {selectedFileName || "Ningún archivo seleccionado"}
            </div>
            <Input
              ref={inputRef}
              id={inputId}
              type="file"
              className="hidden"
              accept={ACCEPTED_TYPES}
              onChange={handleFileChange}
            />
          </div>
          <Button
            type="button"
            onClick={onImport}
            disabled={!canImport || isImporting}
            className="min-w-[130px] gap-2"
          >
            {isImporting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Importando…
              </>
            ) : (
              <>
                <FileDown className="h-4 w-4" />
                Importar
              </>
            )}
          </Button>
        </div>
      </div>
        <div className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
          <div className="h-2 w-2 rounded-full bg-primary/70" />
          <p>
            {helperText ||
              "Acepta .csv, .xlsx, .xls. Usa columnas 'Color' y 'Texto' para crear una slide por highlight."}
          </p>
        </div>
    </div>
  );
};

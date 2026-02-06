import React from "react";
import { FilePlus2, Loader2, Trash2 } from "lucide-react";

export type PdfSelectionStripProps = {
  files: File[];
  onSelectFiles: (files: File[]) => void;
  onUpload: () => void;
  isUploading?: boolean;
  onRemoveFile?: (index: number) => void;
};

const getTileLabel = (name: string) => {
  const base = name.replace(/\.pdf$/i, "");
  const trimmed = base.replace(/[^a-zA-Z0-9]/g, " ").trim();
  if (!trimmed) return "PDF";
  const [first, second] = trimmed.split(/\s+/);
  const letters = `${first?.[0] || ""}${second?.[0] || ""}`.trim();
  return (letters || first || "PDF").slice(0, 2).toUpperCase();
};

export const PdfSelectionStrip: React.FC<PdfSelectionStripProps> = ({
  files,
  onSelectFiles,
  onUpload,
  isUploading = false,
  onRemoveFile
}) => {
  const handleChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const nextFiles = Array.from(event.target.files || []);
    event.target.value = "";
    if (!nextFiles.length) return;
    onSelectFiles(nextFiles);
  };

  const handleRemove = (index: number) => {
    if (onRemoveFile) {
      onRemoveFile(index);
      return;
    }
    const nextFiles = files.filter((_, idx) => idx !== index);
    onSelectFiles(nextFiles);
  };

  return (
    <div className="flex items-center gap-4 rounded-xl border border-black/10 bg-white px-4 py-3">
      <div className="flex min-w-0 flex-1 items-center gap-2 overflow-x-auto">
        {files.length ? (
          files.map((file, index) => (
            <div
              key={`${file.name}-${index}`}
              className="relative flex h-12 w-12 shrink-0 items-center justify-center rounded-lg border border-black/15 bg-white text-[11px] font-semibold uppercase text-black"
              title={file.name}
            >
              {getTileLabel(file.name)}
              <button
                type="button"
                onClick={() => handleRemove(index)}
                className="absolute -right-2 -top-2 flex h-5 w-5 items-center justify-center rounded-full border border-black/10 bg-white text-black/70 hover:text-black"
                aria-label={`Remove ${file.name}`}
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))
        ) : (
          <span className="text-xs text-neutral-500">No PDFs selected</span>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <label className="relative inline-flex items-center gap-2 rounded-lg border border-black/15 bg-white px-3 py-2 text-xs font-semibold text-black hover:bg-black/5">
          <FilePlus2 className="h-4 w-4" />
          Select PDFs
          <input
            type="file"
            accept=".pdf,application/pdf"
            multiple
            onChange={handleChange}
            className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
            aria-label="Select PDFs"
          />
        </label>
        <button
          type="button"
          onClick={onUpload}
          disabled={!files.length || isUploading}
          className="inline-flex items-center gap-2 rounded-lg bg-black px-3 py-2 text-xs font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"
          aria-label="Upload selected PDFs"
        >
          {isUploading ? <Loader2 className="h-4 w-4 animate-spin" /> : "Upload"}
        </button>
      </div>
    </div>
  );
};

export default PdfSelectionStrip;

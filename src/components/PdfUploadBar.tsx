import React from "react";
import { FilePlus2, Loader2, AlertTriangle, Trash2, FileType2 } from "lucide-react";

type PdfUploadBarProps = {
  selectedFiles: File[];
  onFilesSelected: (files: File[]) => void;
  onError: (message: string | null) => void;
  onProcess: () => void;
  isProcessing?: boolean;
  maxFiles?: number;
  maxSizeMb?: number;
  errorText?: string | null;
};

export const PdfUploadBar: React.FC<PdfUploadBarProps> = ({
  selectedFiles,
  onFilesSelected,
  onError,
  onProcess,
  isProcessing = false,
  maxFiles = 10,
  maxSizeMb = 25,
  errorText
}) => {
  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    e.target.value = "";
    
    if (!files.length) return;

    const maxBytes = maxSizeMb * 1024 * 1024;
    const nonPdf = files.filter(f => !f.type.includes("pdf"));
    
    if (nonPdf.length) {
      onError("Solo PDFs");
      return;
    }
    
    const tooBig = files.filter(f => f.size > maxBytes);
    if (tooBig.length) {
      onError(`Máximo ${maxSizeMb}MB`);
      return;
    }
    
    if (files.length > maxFiles) {
      onError(`Máximo ${maxFiles} PDFs`);
      return;
    }
    
    onError(null);
    onFilesSelected(files);
  };

  return (
    <div className="p-4 border rounded-lg bg-white">
      <div className="flex gap-2 items-center">
        <label className="relative inline-flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded hover:bg-blue-700 cursor-pointer">
          <FilePlus2 size={16} />
          Seleccionar PDFs ({selectedFiles.length})
          <input
            type="file"
            accept=".pdf,application/pdf"
            multiple
            onChange={handleChange}
            className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
          />
        </label>
        
        {selectedFiles.length > 0 && (
          <button
            onClick={onProcess}
            disabled={isProcessing}
            className="px-4 py-2 bg-green-600 text-white rounded hover:bg-green-700 disabled:opacity-50 flex items-center gap-2"
          >
            {isProcessing ? (
              <>
                <Loader2 size={16} className="animate-spin" />
                Procesando...
              </>
            ) : (
              `Procesar ${selectedFiles.length} PDF${selectedFiles.length > 1 ? 's' : ''}`
            )}
          </button>
        )}
      </div>
      
      {errorText && (
        <div className="mt-2 p-3 bg-red-100 text-red-800 rounded">
          {errorText}
        </div>
      )}
      
      {selectedFiles.length > 0 && (
        <div className="mt-3 space-y-2">
          {selectedFiles.map((file, i) => (
            <div key={i} className="flex items-center gap-2 p-2 bg-gray-50 rounded text-sm">
              <FileType2 size={16} />
              <span className="flex-1">{file.name}</span>
              <span className="text-gray-500">{(file.size / 1024 / 1024).toFixed(1)}MB</span>
              <button
                onClick={() => onFilesSelected(selectedFiles.filter((_, idx) => idx !== i))}
                className="text-red-600 hover:text-red-800"
              >
                <Trash2 size={16} />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

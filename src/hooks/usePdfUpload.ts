/**
 * usePdfUpload - Custom hook for PDF upload management
 */
import { useState, useCallback } from "react";
import * as api from "../lib/api";

export type PdfUploadStatus = "idle" | "loading" | "success" | "error" | "abort";

export const usePdfUpload = () => {
  const [status, setStatus] = useState<PdfUploadStatus>("idle");
  const [progress, setProgress] = useState({ loaded: 0, total: 0 });
  const [error, setError] = useState<string | null>(null);

  const uploadPdfs = useCallback(async (files: File[]) => {
    setStatus("loading");
    setError(null);
    setProgress({ loaded: 0, total: 0 });

    try {
      const result = await api.uploadPdfs(files, (loaded, total) => {
        setProgress({ loaded, total });
      });
      
      setStatus("success");
      return result;
    } catch (err) {
      setStatus("error");
      setError(err instanceof Error ? err.message : "Upload failed");
      throw err;
    }
  }, []);

  const reset = useCallback(() => {
    setStatus("idle");
    setProgress({ loaded: 0, total: 0 });
    setError(null);
  }, []);

  return {
    status,
    progress,
    error,
    uploadPdfs,
    reset
  };
};

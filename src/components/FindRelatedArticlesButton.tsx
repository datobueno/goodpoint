/**
 * FindRelatedArticlesButton - Botón para buscar artículos relacionados en arXiv
 * PRD-0905: arXiv Related Articles
 */
import React, { useCallback, useState } from "react";
import { Search, Loader2 } from "lucide-react";
import { Button } from "./ui/button";
import { fetchArxivRelatedArticles, ArxivResponse } from "../lib/api";

export interface FindRelatedArticlesButtonProps {
  /** Textos de highlights seleccionados para buscar */
  highlightTexts: string[];
  /** Callback cuando se obtienen resultados */
  onResults: (results: ArxivResponse) => void;
  /** Callback cuando hay un error */
  onError?: (error: string) => void;
  /** Variante del botón */
  variant?: "default" | "outline" | "ghost";
  /** Tamaño del botón */
  size?: "default" | "sm" | "lg" | "icon";
  /** Deshabilitar el botón */
  disabled?: boolean;
  /** Clase CSS adicional */
  className?: string;
}

export const FindRelatedArticlesButton: React.FC<FindRelatedArticlesButtonProps> = ({
  highlightTexts,
  onResults,
  onError,
  variant = "outline",
  size = "sm",
  disabled = false,
  className
}) => {
  const [isLoading, setIsLoading] = useState(false);

  const handleClick = useCallback(async () => {
    if (!highlightTexts.length || isLoading) return;

    setIsLoading(true);
    try {
      const results = await fetchArxivRelatedArticles({
        texts: highlightTexts
      });
      onResults(results);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Error buscando artículos";
      onError?.(message);
    } finally {
      setIsLoading(false);
    }
  }, [highlightTexts, isLoading, onResults, onError]);

  const isDisabled = disabled || isLoading || !highlightTexts.length;

  return (
    <Button
      variant={variant}
      size={size}
      onClick={handleClick}
      disabled={isDisabled}
      className={className}
    >
      {isLoading ? (
        <Loader2 className="h-4 w-4 animate-spin" />
      ) : (
        <Search className="h-4 w-4" />
      )}
      <span className="ml-2">Find related articles</span>
    </Button>
  );
};

export default FindRelatedArticlesButton;

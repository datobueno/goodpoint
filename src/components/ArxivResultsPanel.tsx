/**
 * ArxivResultsPanel - Panel que muestra los resultados de arXiv
 * PRD-0905: arXiv Related Articles
 */
import React from "react";
import { ExternalLink, FileText, Clock, AlertCircle, Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Skeleton } from "./ui/skeleton";
import { ArxivPaper, ArxivResponse } from "../lib/api";
import { cn } from "../lib/utils";

export interface ArxivResultsPanelProps {
  /** Resultados de la búsqueda */
  results: ArxivResponse | null;
  /** Estado de carga */
  isLoading?: boolean;
  /** Mensaje de error */
  error?: string | null;
  /** Callback para cerrar el panel */
  onClose?: () => void;
  /** Clase CSS adicional */
  className?: string;
}

const ArxivPaperCard: React.FC<{ paper: ArxivPaper }> = ({ paper }) => {
  const truncatedAbstract = paper.abstract.length > 200 
    ? paper.abstract.slice(0, 200) + "..." 
    : paper.abstract;

  return (
    <Card className="hover:shadow-md transition-shadow">
      <CardHeader className="pb-2">
        <div className="flex items-start justify-between gap-2">
          <CardTitle className="text-sm font-medium leading-tight line-clamp-2">
            {paper.title}
          </CardTitle>
          <Button
            variant="ghost"
            size="icon"
            className="h-6 w-6 shrink-0"
            asChild
          >
            <a href={paper.url} target="_blank" rel="noopener noreferrer">
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          </Button>
        </div>
        {paper.authors.length > 0 && (
          <p className="text-xs text-muted-foreground line-clamp-1">
            {paper.authors.slice(0, 3).join(", ")}
            {paper.authors.length > 3 && ` +${paper.authors.length - 3}`}
          </p>
        )}
      </CardHeader>
      <CardContent className="pt-0">
        <p className="text-xs text-muted-foreground leading-relaxed">
          {truncatedAbstract}
        </p>
        {paper.keywords.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {paper.keywords.slice(0, 3).map((keyword) => (
              <Badge key={keyword} variant="secondary" className="text-[10px] px-1.5 py-0">
                {keyword}
              </Badge>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
};

const LoadingSkeleton: React.FC = () => (
  <div className="space-y-3">
    {[1, 2, 3].map((i) => (
      <Card key={i}>
        <CardHeader className="pb-2">
          <Skeleton className="h-4 w-3/4" />
          <Skeleton className="h-3 w-1/2" />
        </CardHeader>
        <CardContent className="pt-0">
          <div className="space-y-2">
            <Skeleton className="h-3 w-full" />
            <Skeleton className="h-3 w-full" />
            <Skeleton className="h-3 w-2/3" />
          </div>
        </CardContent>
      </Card>
    ))}
  </div>
);

const EmptyState: React.FC = () => (
  <div className="flex flex-col items-center justify-center py-8 text-center">
    <FileText className="h-8 w-8 text-muted-foreground/50 mb-2" />
    <p className="text-sm text-muted-foreground">
      No related articles found
    </p>
    <p className="text-xs text-muted-foreground/70 mt-1">
      Try selecting different highlights
    </p>
  </div>
);

const ErrorState: React.FC<{ message: string }> = ({ message }) => (
  <div className="flex flex-col items-center justify-center py-8 text-center">
    <AlertCircle className="h-8 w-8 text-destructive/50 mb-2" />
    <p className="text-sm text-destructive">
      {message}
    </p>
  </div>
);

export const ArxivResultsPanel: React.FC<ArxivResultsPanelProps> = ({
  results,
  isLoading = false,
  error = null,
  onClose,
  className
}) => {
  // Loading state
  if (isLoading) {
    return (
      <div className={cn("space-y-4", className)}>
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Searching arXiv...</span>
        </div>
        <LoadingSkeleton />
      </div>
    );
  }

  // Error state
  if (error) {
    return (
      <div className={cn("space-y-4", className)}>
        <ErrorState message={error} />
      </div>
    );
  }

  // No results yet (initial state)
  if (!results) {
    return null;
  }

  // Empty results
  if (!results.papers.length) {
    return (
      <div className={cn("space-y-4", className)}>
        <EmptyState />
      </div>
    );
  }

  // Results
  return (
    <div className={cn("space-y-4", className)}>
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-medium">Related Articles</h3>
          <Badge variant="secondary" className="text-xs">
            {results.papers.length}
          </Badge>
          {results.cached && (
            <Badge variant="outline" className="text-xs gap-1">
              <Clock className="h-3 w-3" />
              Cached
            </Badge>
          )}
        </div>
        {onClose && (
          <Button variant="ghost" size="sm" onClick={onClose}>
            Close
          </Button>
        )}
      </div>
      
      {results.query_used && (
        <p className="text-xs text-muted-foreground">
          Query: <span className="italic">{results.query_used}</span>
        </p>
      )}
      
      <div className="space-y-3">
        {results.papers.map((paper, index) => (
          <ArxivPaperCard key={`${paper.url}-${index}`} paper={paper} />
        ))}
      </div>
    </div>
  );
};

export default ArxivResultsPanel;

import React from "react";
import { Sparkles, Loader2, AlertCircle, CheckCircle2 } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./ui/card";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";

type KeyTermsListProps = {
  terms: string[];
  isLoading?: boolean;
  error?: string | null;
  title?: string;
  description?: string;
  onMagicClick?: (term: string) => void;
  disableMagic?: boolean;
};

export const KeyTermsList: React.FC<KeyTermsListProps> = ({
  terms,
  isLoading = false,
  error = null,
  title = "Highlights desde PDFs",
  description = "Subrayados detectados",
  onMagicClick,
  disableMagic = false
}) => {
  const hasTerms = terms.length > 0;

  return (
    <Card className="border border-border/70 shadow-sm">
      <CardHeader className="flex flex-col gap-1">
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2 text-lg">
              {title}
              {hasTerms && <CheckCircle2 className="h-4 w-4 text-emerald-600" />}
            </CardTitle>
            <CardDescription>{description}</CardDescription>
          </div>
          <Badge variant="secondary" className="rounded-full px-3 py-1 text-xs font-semibold">
            {terms.length} highlights
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-3 pt-0">
        {isLoading ? (
          <div className="flex items-center gap-2 rounded-lg border bg-white/80 px-3 py-2 text-sm text-primary">
            <Loader2 className="h-4 w-4 animate-spin" />
            Procesando PDFs…
          </div>
        ) : error ? (
          <div className="flex items-start gap-2 rounded-lg border border-destructive/50 bg-destructive/10 px-3 py-2 text-sm text-destructive">
            <AlertCircle className="mt-0.5 h-4 w-4" />
            <p>{error}</p>
          </div>
        ) : hasTerms ? (
          <div className="grid gap-2">
            {terms.map((term, idx) => (
              <div key={`${term}-${idx}`} className="flex items-center justify-between gap-2 rounded-lg border bg-white/80 px-3 py-2 text-sm leading-snug text-foreground shadow-sm">
                <span className="truncate">{term}</span>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-8 px-2"
                  onClick={() => onMagicClick?.(term)}
                  disabled={disableMagic || !onMagicClick}
                  aria-label={`Agrupar highlights para ${term}`}
                >
                  <Sparkles className="h-4 w-4" />
                </Button>
              </div>
            ))}
          </div>
        ) : (
          <div className="rounded-lg border border-dashed border-muted bg-muted/40 px-3 py-3 text-sm text-muted-foreground">
            No hay highlights extraídos de PDFs todavía.
          </div>
        )}
      </CardContent>
    </Card>
  );
};

import React from "react";
import { Plus } from "lucide-react";
import { cn } from "../lib/utils";

type SpaceItemProps = {
  name?: string;
  highlightsCount?: number;
  variant?:
    | "idle"
    | "hover"
    | "create"
    | "idle 2 lines"
    | "idle 3 lines"
    | "idle truncated"
    | "hover truncated";
  size?: "sm" | "lg";
  maxLines?: number;
  showCount?: boolean;
  showPlusIcon?: boolean;
  className?: string;
};

export const SpaceItem: React.FC<SpaceItemProps> = ({
  name,
  highlightsCount,
  variant = "idle",
  size = "sm",
  maxLines,
  showCount,
  showPlusIcon = false,
  className
}) => {
  if (showPlusIcon) {
    return (
      <div className={cn("flex items-center justify-start", className)}>
        <Plus className="h-8 w-8 text-black" aria-hidden="true" />
      </div>
    );
  }

  const normalizedVariant = variant
    .replace(/[-_]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  const isCreate = normalizedVariant === "create";
  const isHoverTruncated = normalizedVariant === "hover truncated";
  const isIdleTruncated = normalizedVariant === "idle truncated";
  const isIdle2Lines = normalizedVariant === "idle 2 lines";
  const isIdle3Lines = normalizedVariant === "idle 3 lines";
  const shouldShowCount =
    showCount ??
    (["idle", "hover", "hover truncated"].includes(normalizedVariant) &&
      typeof highlightsCount === "number");
  const resolvedMaxLines =
    maxLines ??
    (isIdle2Lines
      ? 2
      : isIdle3Lines
        ? 3
        : isIdleTruncated || isHoverTruncated
          ? 3
          : !shouldShowCount
            ? 3
            : undefined);
  const textColor = isCreate ? "text-black/10" : "text-black";
  const textSize = size === "lg" ? "text-[21px]" : "text-[18px]";
  const allowWrap = Boolean(resolvedMaxLines);
  const clampStyles: React.CSSProperties | undefined = resolvedMaxLines
    ? {
        display: "-webkit-box",
        WebkitBoxOrient: "vertical",
        WebkitLineClamp: resolvedMaxLines,
        maxHeight: `${resolvedMaxLines * 21}px`
      }
    : undefined;
  const label = name ?? (isCreate ? "New space" : "Space 1");

  return (
    <div
      className={cn(
        "flex flex-col justify-center",
        shouldShowCount && "gap-[10px]",
        className
      )}
    >
      <div
        className={cn(
          "leading-[21px]",
          allowWrap ? "whitespace-pre-wrap" : "whitespace-nowrap",
          textSize,
          textColor,
          resolvedMaxLines && "overflow-hidden"
        )}
        style={{ fontFamily: "IBM Plex Sans", ...clampStyles }}
      >
        {label}
      </div>
      {shouldShowCount && (
        <div
          className="text-[12px] leading-[21px] text-black"
          style={{ fontFamily: "IBM Plex Sans" }}
        >
          {highlightsCount ?? 0} highlights
        </div>
      )}
    </div>
  );
};

export default SpaceItem;

import React, { useEffect, useRef } from "react";
import { ChevronDown, ChevronUp, Search, X } from "lucide-react";
import { cn } from "../lib/utils";
import { Button } from "./ui/button";
import { Input } from "./ui/input";

type SourceSearchProps = {
  value: string;
  matchIndex: number;
  matchCount: number;
  isActive: boolean;
  onQueryChange: (value: string) => void;
  onPrev: () => void;
  onNext: () => void;
  onClose: () => void;
  onOpen?: () => void;
  className?: string;
  compactWhenInactive?: boolean;
};

const formatMatchCount = (index: number, count: number) => {
  const safeCount = Math.max(0, count);
  if (safeCount === 0) return "0 of 0";
  const safeIndex = Math.min(Math.max(index + 1, 1), safeCount);
  return `${safeIndex} of ${safeCount}`;
};

export const SourceSearch: React.FC<SourceSearchProps> = ({
  value,
  matchIndex,
  matchCount,
  isActive,
  onQueryChange,
  onPrev,
  onNext,
  onClose,
  onOpen,
  className,
  compactWhenInactive = false,
}) => {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const countLabel = formatMatchCount(matchIndex, matchCount);
  const navDisabled = matchCount <= 1;

  useEffect(() => {
    if (!isActive) return;
    inputRef.current?.focus();
    inputRef.current?.select();
  }, [isActive]);

  const handleActivate = () => {
    if (isActive) return;
    onOpen?.();
  };

  const handleInputFocus = () => {
    if (isActive) return;
    onOpen?.();
  };

  const handleInputChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    onQueryChange(event.target.value);
    if (!isActive) onOpen?.();
  };

  const handleInputKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    onNext();
  };

  if (compactWhenInactive && !isActive) {
    return (
      <Button
        type="button"
        variant="outline"
        size="icon"
        onClick={handleActivate}
        className={cn(
          "h-10 w-10 rounded-full border-[#d4d4d4] bg-white text-[#171717] shadow-none hover:bg-[#fafafa]",
          className
        )}
        aria-label="Open search"
      >
        <Search className="h-5 w-5" />
      </Button>
    );
  }

  return (
    <div
      className={cn(
        "flex h-10 items-center gap-2 rounded-full border bg-white px-3",
        isActive ? "border-[#737373]" : "border-[#e5e5e5]",
        "focus-within:border-[#737373] focus-within:shadow-[0_0_0_3px_rgba(161,161,161,0.5)]",
        className
      )}
    >
      <Button
        type="button"
        onClick={handleActivate}
        variant="ghost"
        size="icon"
        className="h-6 w-6 rounded-[6px] p-0 text-[#171717] hover:bg-transparent"
        aria-label="Open search"
      >
        <Search className="h-4 w-4" />
      </Button>
      <Input
        ref={inputRef}
        type="text"
        value={value}
        placeholder="Search in source"
        onFocus={handleInputFocus}
        onChange={handleInputChange}
        onKeyDown={handleInputKeyDown}
        className="h-6 flex-1 border-0 bg-transparent px-0 py-0 text-[14px] leading-[24px] text-[#171717] shadow-none placeholder:text-[#737373] focus-visible:ring-0"
        style={{ fontFamily: "Inter" }}
        aria-label="Search input"
      />
      {isActive && (
        <div className="flex items-center gap-2">
          <span
            className="text-[12px] font-medium leading-[16px] text-[#737373]"
            style={{ fontFamily: "IBM Plex Sans" }}
          >
            {countLabel}
          </span>
          <div className="h-4 w-px bg-neutral-200" />
          <Button
            type="button"
            onClick={onPrev}
            disabled={navDisabled}
            variant="ghost"
            size="icon"
            className="h-6 w-6 rounded-[6px] p-0 text-[#171717] hover:bg-transparent disabled:opacity-40"
            aria-label="Previous match"
          >
            <ChevronUp className="h-4 w-4" />
          </Button>
          <Button
            type="button"
            onClick={onNext}
            disabled={navDisabled}
            variant="ghost"
            size="icon"
            className="h-6 w-6 rounded-[6px] p-0 text-[#171717] hover:bg-transparent disabled:opacity-40"
            aria-label="Next match"
          >
            <ChevronDown className="h-4 w-4" />
          </Button>
          <div className="h-4 w-px bg-neutral-200" />
          <Button
            type="button"
            onClick={onClose}
            variant="ghost"
            size="icon"
            className="h-6 w-6 rounded-[6px] p-0 text-[#171717] hover:bg-transparent"
            aria-label="Close search"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>
      )}
    </div>
  );
};

export default SourceSearch;

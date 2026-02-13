import React, { useEffect, useRef } from "react";
import { ChevronDown, ChevronUp, Search, X } from "lucide-react";
import { cn } from "../lib/utils";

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
  className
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

  return (
    <div
      className={cn(
        "flex h-9 items-center gap-2 rounded-[8px] border bg-white px-3",
        isActive ? "border-[#737373]" : "border-[#e5e5e5]",
        "focus-within:border-[#737373] focus-within:shadow-[0_0_0_3px_rgba(161,161,161,0.5)]",
        className
      )}
    >
      <button
        type="button"
        onClick={handleActivate}
        className="flex h-6 w-6 items-center justify-center text-[#171717]"
        aria-label="Open search"
      >
        <Search className="h-6 w-6" />
      </button>
      <input
        ref={inputRef}
        type="text"
        value={value}
        placeholder="Search in source"
        onFocus={handleInputFocus}
        onChange={handleInputChange}
        onKeyDown={handleInputKeyDown}
        className="h-6 flex-1 bg-transparent text-[16px] leading-[24px] text-[#171717] placeholder:text-[#737373] focus:outline-none"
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
          <button
            type="button"
            onClick={onPrev}
            disabled={navDisabled}
            className="flex h-6 w-6 items-center justify-center text-[#171717] disabled:opacity-40"
            aria-label="Previous match"
          >
            <ChevronUp className="h-6 w-6" />
          </button>
          <button
            type="button"
            onClick={onNext}
            disabled={navDisabled}
            className="flex h-6 w-6 items-center justify-center text-[#171717] disabled:opacity-40"
            aria-label="Next match"
          >
            <ChevronDown className="h-6 w-6" />
          </button>
          <div className="h-4 w-px bg-neutral-200" />
          <button
            type="button"
            onClick={onClose}
            className="flex h-6 w-6 items-center justify-center text-[#171717]"
            aria-label="Close search"
          >
            <X className="h-6 w-6" />
          </button>
        </div>
      )}
    </div>
  );
};

export default SourceSearch;

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { cn } from "../lib/utils";

type ContentListVariant = "default" | "drag" | "clusterActive";

type ContentListProps = React.HTMLAttributes<HTMLDivElement> & {
  variant?: ContentListVariant;
  children?: React.ReactNode;
  slotCount?: number;
  showDragPreview?: boolean;
  activeIndex?: number | null;
  defaultActiveIndex?: number | null;
  hoveredIndex?: number | null;
  onActiveIndexChange?: (index: number | null) => void;
  onHoverIndexChange?: (index: number | null) => void;
  enableKeyboardNavigation?: boolean;
  scrollOffset?: number;
  slotLabel?: string;
  
  // Drag & Drop con reordenamiento
  enableDragReorder?: boolean; // Habilitar drag & drop con reordenamiento automático
  onReorder?: (newOrder: React.ReactNode[]) => void; // Callback cuando se reordena
  dragDropGapHeight?: number; // Altura de los gaps entre items (default: 10px)
  dragGapAnimationDuration?: number; // Duración animación gap (default: 180ms)
};

type SlotProps = {
  label: string;
  className?: string;
  style?: React.CSSProperties;
};

const Slot: React.FC<SlotProps> = ({ label, className, style }) => (
  <div
    className={cn(
      "flex h-[234px] w-full items-center justify-center rounded-[4px] bg-[#eaeaea]",
      className
    )}
    style={style}
  >
    <span
      className="text-[12px] font-medium leading-[16px] text-black"
      style={{ fontFamily: "IBM Plex Sans" }}
    >
      {label}
    </span>
  </div>
);

export const ContentList: React.FC<ContentListProps> = ({
  variant = "default",
  children,
  slotCount = 3,
  showDragPreview = false,
  activeIndex,
  defaultActiveIndex = null,
  hoveredIndex,
  onActiveIndexChange,
  onHoverIndexChange,
  enableKeyboardNavigation = true,
  scrollOffset = 128,
  slotLabel = "SLOT",
  enableDragReorder = false,
  onReorder,
  dragDropGapHeight = 10,
  dragGapAnimationDuration = 180,
  className,
  ...rest
}) => {
  const isDrag = variant === "drag";
  const isClusterActive = variant === "clusterActive";
  const shouldShift = true;
  const slotHeight = 234;
  const slotGap = 8;
  const slotPadding = 16;
  const contentItems = useMemo(() => React.Children.toArray(children), [children]);
  const itemRefs = useRef(new Map<number, HTMLDivElement>());
  const animationTimeoutRef = useRef<number | null>(null);
  const [isAnimating, setIsAnimating] = useState(false);
  const [internalActiveIndex, setInternalActiveIndex] = useState<number | null>(defaultActiveIndex);
  const [internalHoverIndex, setInternalHoverIndex] = useState<number | null>(null);
  
  // Estados para drag & drop con reordenamiento
  const [draggingIndex, setDraggingIndex] = useState<number | null>(null);
  const [dropZoneIndex, setDropZoneIndex] = useState<number | null>(null);
  const [draggingItemHeight, setDraggingItemHeight] = useState<number>(90);

  const resolvedActiveIndex = activeIndex ?? internalActiveIndex;
  const resolvedHoverIndex = hoveredIndex ?? internalHoverIndex;
  const itemCount = isDrag ? Math.max(slotCount, 0) : contentItems.length;
  const hasActive =
    typeof resolvedActiveIndex === "number" && resolvedActiveIndex >= 0 && resolvedActiveIndex < itemCount;
  const hasHover =
    typeof resolvedHoverIndex === "number" && resolvedHoverIndex >= 0 && resolvedHoverIndex < itemCount;
  const resolveSlotIndex = (index: number | null | undefined) =>
    typeof index === "number" && index >= 0 && index < itemCount ? index : null;
  const fallbackDragIndex =
    showDragPreview && itemCount > 0 ? Math.min(Math.floor(itemCount / 2), itemCount - 1) : null;
  const dragPreviewIndex = showDragPreview
    ? resolveSlotIndex(resolvedHoverIndex) ??
      resolveSlotIndex(resolvedActiveIndex) ??
      resolveSlotIndex(fallbackDragIndex)
    : null;
  const dragPreviewTop =
    dragPreviewIndex !== null ? slotPadding + dragPreviewIndex * (slotHeight + slotGap) : null;

  const updateActiveIndex = useCallback(
    (nextIndex: number | null) => {
      if (activeIndex === undefined) {
        setInternalActiveIndex(nextIndex);
      }
      onActiveIndexChange?.(nextIndex);
    },
    [activeIndex, onActiveIndexChange]
  );

  const updateHoverIndex = useCallback(
    (nextIndex: number | null) => {
      if (hoveredIndex === undefined) {
        setInternalHoverIndex(nextIndex);
      }
      onHoverIndexChange?.(nextIndex);
    },
    [hoveredIndex, onHoverIndexChange]
  );

  const registerItemRef = useCallback((index: number, node: HTMLDivElement | null) => {
    if (!node) {
      itemRefs.current.delete(index);
      return;
    }
    itemRefs.current.set(index, node);
  }, []);

  const navigateToIndex = useCallback(
    (nextIndex: number) => {
      if (isAnimating || nextIndex === resolvedActiveIndex) return;
      if (nextIndex < 0 || nextIndex >= contentItems.length) return;

      setIsAnimating(true);
      updateHoverIndex(null);
      updateActiveIndex(nextIndex);

      const target = itemRefs.current.get(nextIndex);
      if (target) {
        const elementTop = target.getBoundingClientRect().top;
        const offsetPosition = window.pageYOffset + elementTop - scrollOffset;
        window.scrollTo({ top: offsetPosition, behavior: "smooth" });
      }

      if (animationTimeoutRef.current !== null) {
        window.clearTimeout(animationTimeoutRef.current);
      }
      animationTimeoutRef.current = window.setTimeout(() => {
        setIsAnimating(false);
      }, 100);
    },
    [contentItems.length, isAnimating, resolvedActiveIndex, scrollOffset, updateActiveIndex, updateHoverIndex]
  );

  useEffect(() => {
    return () => {
      if (animationTimeoutRef.current !== null) {
        window.clearTimeout(animationTimeoutRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (resolvedActiveIndex === null) return;
    if (resolvedActiveIndex >= itemCount) {
      updateActiveIndex(null);
    }
  }, [itemCount, resolvedActiveIndex, updateActiveIndex]);

  useEffect(() => {
    if (resolvedHoverIndex === null) return;
    if (resolvedHoverIndex >= itemCount) {
      updateHoverIndex(null);
    }
  }, [itemCount, resolvedHoverIndex, updateHoverIndex]);

  useEffect(() => {
    if (!enableKeyboardNavigation || isDrag || contentItems.length === 0) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const isInteractive = !!target?.closest?.(
        "input, textarea, button, select, a, [role='button'], [role='link']"
      );
      if (isInteractive || target?.isContentEditable) return;

      // Navegación con flechas -> mueve hover
      if (event.key === "ArrowUp" || event.key === "ArrowDown") {
        event.preventDefault();
        const currentIndex = typeof resolvedHoverIndex === "number" ? resolvedHoverIndex : -1;
        const nextIndex = event.key === "ArrowDown" ? currentIndex + 1 : currentIndex - 1;
        
        if (nextIndex >= 0 && nextIndex < contentItems.length) {
          updateHoverIndex(nextIndex);
          
          // Scroll al item
          const target = itemRefs.current.get(nextIndex);
          if (target) {
            const elementTop = target.getBoundingClientRect().top;
            const offsetPosition = window.pageYOffset + elementTop - scrollOffset;
            window.scrollTo({ top: offsetPosition, behavior: "smooth" });
          }
        }
        return;
      }

      // Enter -> simula click en el item en hover
      if (event.key === "Enter" && resolvedHoverIndex !== null) {
        event.preventDefault();
        updateActiveIndex(resolvedHoverIndex);
        
        // Disparar evento Enter directamente en el child para que ejecute onToggleSelect
        const wrapper = itemRefs.current.get(resolvedHoverIndex);
        if (wrapper) {
          const enterEvent = new KeyboardEvent('keydown', {
            key: 'Enter',
            bubbles: true,
            cancelable: true
          });
          wrapper.firstElementChild?.dispatchEvent(enterEvent);
        }
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [contentItems.length, enableKeyboardNavigation, isDrag, resolvedHoverIndex, updateHoverIndex, updateActiveIndex, scrollOffset]);

  // Handlers para drag & drop con reordenamiento
  const handleDragStart = useCallback((index: number, element: HTMLDivElement) => {
    if (!enableDragReorder) return;
    setDraggingIndex(index);
    setDraggingItemHeight(element.offsetHeight);
    
    // Forzar opacidad 0.25 después de que el navegador capture el ghost
    requestAnimationFrame(() => {
      element.style.opacity = '0.25';
    });
  }, [enableDragReorder]);

  const handleDrop = useCallback((targetIndex: number) => {
    if (!enableDragReorder || draggingIndex === null) return;

    const newItems = [...contentItems];
    const [movedItem] = newItems.splice(draggingIndex, 1);
    const insertIndex = draggingIndex < targetIndex ? targetIndex - 1 : targetIndex;
    newItems.splice(insertIndex, 0, movedItem);

    onReorder?.(newItems);
    
    // Restaurar opacidad del elemento
    const element = itemRefs.current.get(draggingIndex);
    if (element) {
      element.style.opacity = '1';
    }
    
    setDraggingIndex(null);
    setDropZoneIndex(null);
    setDraggingItemHeight(90);
  }, [enableDragReorder, draggingIndex, contentItems, onReorder]);

  return (
    <div
      className={cn(
        "relative isolate flex w-[455px] min-w-[455px] max-w-[455px] shrink-0 flex-col rounded-[4px] bg-white",
        isDrag ? "gap-[8px] p-[16px]" : "gap-[10px]",
        className
      )}
      {...rest}
    >
      {isDrag ? (
        <>
          {showDragPreview && dragPreviewTop !== null && (
            <Slot
              label={slotLabel}
              className="absolute left-4 right-4 z-[6] shadow-[0px_20px_25px_-5px_rgba(0,0,0,0.1),0px_8px_10px_-6px_rgba(0,0,0,0.1)]"
              style={{ top: dragPreviewTop }}
            />
          )}
          {Array.from({ length: Math.max(slotCount, 0) }).map((_, index) => {
            const isHovered = hasHover && index === resolvedHoverIndex;
            const isActive = hasActive && index === resolvedActiveIndex;
            const isShifted = shouldShift && (isHovered || isActive);
            const isHiddenSlot = showDragPreview && dragPreviewIndex === index;

            if (isHiddenSlot) {
              return null;
            }

            return (
              <div
                key={`content-slot-${index}`}
                onMouseEnter={() => updateHoverIndex(index)}
                onMouseLeave={() => updateHoverIndex(null)}
                onClick={() => updateActiveIndex(index)}
                className={cn(
                  "w-full transition-[padding] duration-[180ms] ease-in-out hover:pl-[16px]",
                  isShifted && "pl-[16px]"
                )}
              >
                <Slot
                  label={slotLabel}
                  className={cn(
                    "relative transition-[padding] duration-[180ms] ease-in-out hover:pr-[16px]",
                    isShifted && "pr-[16px]",
                    slotCount > 0 ? "" : "hidden"
                  )}
                  style={{ zIndex: slotCount - index }}
                />
              </div>
            );
          })}
        </>
      ) : enableDragReorder ? (
        // Modo con drag & drop y reordenamiento
        contentItems.map((child, index) => {
          const shouldPropagate = React.isValidElement(child) && typeof child.type !== "string";
          const childElement = child as React.ReactElement<any>;
          
          const childHasActive = shouldPropagate && childElement.props.isActive === true;
          const isActive = childHasActive || (hasActive && index === resolvedActiveIndex);
          const isHovered = hasHover && index === resolvedHoverIndex;
          const isShifted = shouldShift && (isHovered || isActive);
          const isDraggingThis = draggingIndex === index;
          
          const nextChild = shouldPropagate
            ? React.cloneElement(childElement, {
                ...(childElement.props.isActive === undefined ? { isActive } : {}),
                ...(childElement.props.isHovered === undefined ? { isHovered } : {}),
                ...(isHovered && childElement.props.forceHover === undefined ? { forceHover: true } : {}),
                draggable: true,
                onDragStart: (event: React.DragEvent) => {
                  const node = itemRefs.current.get(index);
                  if (node) handleDragStart(index, node);
                  childElement.props.onDragStart?.(event);
                },
                onDragEnd: (event: React.DragEvent) => {
                  // Restaurar opacidad
                  const node = itemRefs.current.get(index);
                  if (node) {
                    node.style.opacity = '1';
                  }
                  setDraggingIndex(null);
                  setDropZoneIndex(null);
                  childElement.props.onDragEnd?.(event);
                },
                style: {
                  ...childElement.props.style,
                  opacity: isDraggingThis ? 0.25 : 1,
                  transition: 'opacity 0ms', // Sin transición para cambio inmediato
                }
              })
            : child;

          return (
            <React.Fragment key={`drag-item-${index}`}>
              {/* Drop zone ANTES del item */}
              <div
                className="relative w-full flex items-center justify-center"
                onDragOver={(e) => {
                  e.preventDefault();
                  setDropZoneIndex(index);
                }}
                onDragLeave={() => setDropZoneIndex(null)}
                onDrop={() => handleDrop(index)}
                style={{
                  height: dropZoneIndex === index ? `${draggingItemHeight}px` : `${dragDropGapHeight}px`,
                  transition: `height ${dragGapAnimationDuration}ms ease-in-out`,
                }}
              >
                {dropZoneIndex === index && (
                  <div className="h-[1px] w-full bg-black" />
                )}
              </div>

              {/* Item wrapper con shift */}
              <div
                ref={(node) => registerItemRef(index, node)}
                onMouseEnter={() => updateHoverIndex(index)}
                onMouseLeave={() => updateHoverIndex(null)}
                onClick={() => updateActiveIndex(index)}
                className={cn(
                  "w-full transition-[padding] duration-[180ms] ease-in-out hover:pl-[16px]",
                  isShifted && "pl-[16px]",
                  isClusterActive && hasActive && index !== resolvedActiveIndex ? "opacity-25" : ""
                )}
              >
                {nextChild}
              </div>

              {/* Drop zone DESPUÉS del último item */}
              {index === contentItems.length - 1 && (
                <div
                  className="relative w-full flex items-center justify-center"
                  onDragOver={(e) => {
                    e.preventDefault();
                    setDropZoneIndex(index + 1);
                  }}
                  onDragLeave={() => setDropZoneIndex(null)}
                  onDrop={() => handleDrop(index + 1)}
                  style={{
                    height: dropZoneIndex === index + 1 ? `${draggingItemHeight}px` : `${dragDropGapHeight}px`,
                    transition: `height ${dragGapAnimationDuration}ms ease-in-out`,
                  }}
                >
                  {dropZoneIndex === index + 1 && (
                    <div className="h-[1px] w-full bg-black" />
                  )}
                </div>
              )}
            </React.Fragment>
          );
        })
      ) : (
        // Modo sin drag & drop (comportamiento actual)
        contentItems.map((child, index) => {
          const shouldPropagate = React.isValidElement(child) && typeof child.type !== "string";
          const childElement = child as React.ReactElement<any>;
          
          // Check if child already has isActive prop set
          const childHasActive = shouldPropagate && childElement.props.isActive === true;
          const isActive = childHasActive || (hasActive && index === resolvedActiveIndex);
          const isHovered = hasHover && index === resolvedHoverIndex;
          const isShifted = shouldShift && (isHovered || isActive);
          
          const nextChild = shouldPropagate
            ? React.cloneElement(childElement, {
                ...(childElement.props.isActive === undefined ? { isActive } : {}),
                ...(childElement.props.isHovered === undefined ? { isHovered } : {}),
                ...(isHovered && childElement.props.forceHover === undefined
                  ? { forceHover: true }
                  : {})
              })
            : child;

          return (
            <div
              key={`content-item-${index}`}
              ref={(node) => registerItemRef(index, node)}
              onMouseEnter={() => updateHoverIndex(index)}
              onMouseLeave={() => updateHoverIndex(null)}
              onClick={() => updateActiveIndex(index)}
              className={cn(
                "w-full transition-[padding] duration-[180ms] ease-in-out hover:pl-[16px]",
                isShifted && "pl-[16px]",
                isClusterActive && hasActive && index !== resolvedActiveIndex ? "opacity-25" : ""
              )}
            >
              {nextChild}
            </div>
          );
        })
      )}
    </div>
  );
};

export default ContentList;

import React from "react";
import { SpaceOverviewCard } from "./SpaceOverviewCard";

export type SpaceOverviewItem = {
  id: string;
  name: string;
  highlightsCount?: number;
  count?: number;
};

type SpaceOverviewGridProps = {
  spaces: SpaceOverviewItem[];
  activeSpaceId?: string | null;
  onSelectSpace?: (spaceId: string) => void;
  className?: string;
};

export const SpaceOverviewGrid: React.FC<SpaceOverviewGridProps> = ({
  spaces,
  activeSpaceId,
  onSelectSpace,
  className
}) => (
  <div className={className}>
    <div className="grid gap-6 md:grid-cols-2">
      {spaces.map((space) => (
        <SpaceOverviewCard
          key={space.id}
          name={space.name}
          highlightsCount={
            typeof space.highlightsCount === "number"
              ? space.highlightsCount
              : typeof space.count === "number"
                ? space.count
                : 0
          }
          isActive={space.id === activeSpaceId}
          onSelect={onSelectSpace ? () => onSelectSpace(space.id) : undefined}
        />
      ))}
    </div>
  </div>
);

export default SpaceOverviewGrid;

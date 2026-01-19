import React from "react";
import { SpacesBoard } from "./SpacesBoard";

type OverviewViewProps = {
  title: string;
  spaces: { id: string; name: string; highlightsCount?: number; count?: number }[];
  onSelectSpace?: (spaceId: string) => void;
  onCreateSpace?: (name?: string) => void;
  colorFilter?: React.ReactNode;
  slidesBoard: React.ReactNode;
  matchesPanel?: React.ReactNode;
};

export const OverviewView: React.FC<OverviewViewProps> = ({
  title,
  spaces,
  onSelectSpace,
  onCreateSpace,
  colorFilter,
  slidesBoard,
  matchesPanel
}) => {
  const recentSpaces = spaces
    .filter((space) => {
      const count =
        typeof space.highlightsCount === "number"
          ? space.highlightsCount
          : typeof space.count === "number"
            ? space.count
            : 0;
      return count > 0;
    })
    .slice(0, 6);
  const rowVariant = recentSpaces.length > 3 ? "full" : "filled";
  const rowSpaces =
    rowVariant === "full" ? recentSpaces : recentSpaces.slice(0, 3);

  return (
    <div className="min-h-screen bg-white">
      <div className="mx-auto flex w-full max-w-[1224px] gap-[24px]">
        <aside className="hidden w-[80px] border-r border-black px-[10px] pt-[80px] lg:flex lg:justify-center">
          {colorFilter}
        </aside>
        <main className="flex w-full flex-1 flex-col gap-[80px] pt-[80px]">
          <div className="flex lg:hidden">{colorFilter}</div>
          <div className="flex flex-col gap-[32px]">
            <h1
              className="max-w-[496px] text-[48px] leading-[64px] text-black"
              style={{ fontFamily: "DM Serif Display" }}
            >
              {title}
            </h1>
            <div className="flex flex-col gap-[8px]">
              <p
                className="w-[240px] text-[12px] font-medium leading-[16px] text-black"
                style={{ fontFamily: "IBM Plex Sans" }}
              >
                Recent used
              </p>
              <SpacesBoard
                rows={[{ id: "recent", spaces: rowSpaces, variant: rowVariant }]}
                onSelectSpace={onSelectSpace}
                onCreateSpace={onCreateSpace}
                className="w-full gap-0 p-0"
                rowClassName="w-full"
              />
            </div>
          </div>
          <div className="flex gap-[128px]">
            <div className="w-full max-w-[496px]">{slidesBoard}</div>
            <div className="flex-1">{matchesPanel}</div>
          </div>
        </main>
      </div>
    </div>
  );
};

export default OverviewView;

import React from "react";
import { WorkspaceHeader } from "./WorkspaceHeader";

type WorkspaceViewProps = {
  spaceName: string;
  onClose: () => void;
  actions?: React.ReactNode;
  colorFilter?: React.ReactNode;
  highlightList: React.ReactNode;
  sourcePanel: React.ReactNode;
};

export const WorkspaceView: React.FC<WorkspaceViewProps> = ({
  spaceName,
  onClose,
  actions,
  colorFilter,
  highlightList,
  sourcePanel
}) => (
  <div className="min-h-screen bg-white">
    <div className="mx-auto flex w-full max-w-[1280px]">
      <aside className="hidden w-[80px] border-r border-black/10 px-[10px] pt-20 lg:flex lg:justify-center">
        {colorFilter}
      </aside>
      <main className="flex-1">
        <div className="mt-6 flex lg:hidden">{colorFilter}</div>
        <div className="mt-8 flex flex-col gap-12 lg:flex-row lg:items-start lg:gap-32">
          <div className="w-full max-w-[392px] h-[calc(100vh-80px)] overflow-y-auto pr-2 pt-20 scrollbar-hidden">
            <WorkspaceHeader
              spaceName={spaceName}
              onClose={onClose}
              actions={actions}
            />
            <div className="mt-6">{highlightList}</div>
          </div>
          <div className="w-full max-w-[700px] h-[calc(100vh-80px)] overflow-y-auto pr-2 pt-20 scrollbar-hidden">
            {sourcePanel}
          </div>
        </div>
      </main>
    </div>
  </div>
);

export default WorkspaceView;

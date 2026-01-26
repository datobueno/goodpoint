import React from "react";
import { cn } from "../lib/utils";
import { SourceContentToolbar } from "./SourceContentToolbar";

type WorkspaceHeaderProps = {
  spaceName: string;
  onClose: () => void;
  actions?: React.ReactNode;
  className?: string;
};

export const WorkspaceHeader: React.FC<WorkspaceHeaderProps> = ({
  spaceName,
  onClose,
  actions,
  className
}) => (
  <div className={cn("flex flex-col gap-6", className)}>
    <SourceContentToolbar onClose={onClose} actions={actions} />
    <p
      className="text-[21px] font-semibold leading-[30px] text-black"
      style={{ fontFamily: "\"Playfair Display\", serif" }}
    >
      {spaceName}
    </p>
  </div>
);

export default WorkspaceHeader;

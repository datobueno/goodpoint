import React from "react";

type OverviewPageProps = {
  children: React.ReactNode;
};

export const OverviewPage: React.FC<OverviewPageProps> = ({ children }) => (
  <div className="min-h-screen bg-white">
    <div className="container max-w-[1280px] space-y-6 pb-10 pt-0">
      <div className="space-y-4">{children}</div>
    </div>
  </div>
);

export default OverviewPage;

import React from "react";

type SourceContentPageProps = {
  children: React.ReactNode;
};

export const SourceContentPage: React.FC<SourceContentPageProps> = ({ children }) => (
  <div className="min-h-screen bg-white">{children}</div>
);

export default SourceContentPage;

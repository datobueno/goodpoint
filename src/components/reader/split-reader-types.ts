export type SplitPaneState = {
  id: string;
  hashes: string[];
  activeHash: string | null;
};

export const cloneSplitPanes = (panes: SplitPaneState[]) =>
  panes.map((pane) => ({
    id: pane.id,
    hashes: [...pane.hashes],
    activeHash: pane.activeHash,
  }));

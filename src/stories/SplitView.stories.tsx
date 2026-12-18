import { useState } from "react";
import type { Meta, StoryObj } from "@storybook/react";
import { SplitView, type SplitViewPane, type SplitViewTab } from "../components/SplitView";

const sources: SplitViewTab[] = [
  { id: "who-am-ai", label: "Who am AI.pdf", content: <Article title="Who am AI" text="Exploring identity, language and human interaction with artificial intelligence." /> },
  { id: "research-methods", label: "Research methods.pdf", content: <Article title="Research methods" text="A practical introduction to qualitative and quantitative approaches to research." /> },
  { id: "notes", label: "Research notes.pdf", content: <Article title="Research notes" text="Compare ideas across sources and keep the relevant documents open side by side." /> },
  { id: "review", label: "Literature review.pdf", content: <Article title="Literature review" text="A synthesis of the concepts, evidence and questions emerging from the literature." /> },
  { id: "interviews", label: "Interview findings.pdf", content: <Article title="Interview findings" text="Observations and recurring themes from the research interviews." /> },
];

function Article({ title, text }: { title: string; text: string }) {
  return (
    <article className="mx-auto flex max-w-2xl flex-col gap-6 px-8 py-12">
      <p className="text-xs text-muted-foreground">Documento de ejemplo</p>
      <h2 className="text-2xl font-semibold">{title}</h2>
      <p className="text-sm leading-7">{text}</p>
    </article>
  );
}

function Example({ initialPanes, orientation = "horizontal" }: {
  initialPanes: SplitViewPane[];
  orientation?: "horizontal" | "vertical";
}) {
  const [panes, setPanes] = useState(initialPanes);
  return <SplitView panes={panes} onPanesChange={setPanes} availableTabs={sources} orientation={orientation} className="h-[640px] w-full border" />;
}

const initialPanes: SplitViewPane[] = [
  { id: "left", tabs: sources.slice(0, 3), activeTabId: sources[0].id },
  { id: "right", tabs: sources.slice(1), activeTabId: sources[1].id },
];

const meta: Meta<typeof SplitView> = {
  title: "Components/SplitView",
  component: SplitView,
  parameters: { layout: "padded" },
  tags: ["autodocs"],
};

export default meta;
type Story = StoryObj<typeof SplitView>;

export const TwoPanes: Story = {
  render: () => <Example initialPanes={initialPanes} />,
};

export const MultipleTabs: Story = {
  render: () => <Example initialPanes={[{ id: "main", tabs: sources, activeTabId: sources[0].id }]} />,
};

export const ThreePanes: Story = {
  render: () => <Example initialPanes={[...initialPanes, { id: "notes", tabs: sources.slice(2), activeTabId: sources[2].id }]} />,
};

export const Vertical: Story = {
  render: () => <Example initialPanes={initialPanes} orientation="vertical" />,
};

export const EmptyPane: Story = {
  render: () => <Example initialPanes={[{ id: "empty", tabs: [], activeTabId: null }]} />,
};

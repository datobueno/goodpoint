import React, { useRef, useState } from "react";
import type { Meta, StoryObj } from "@storybook/react";
import { ContentList } from "../components/ContentList";
import { HighlightCluster } from "../components/HighlightCluster";
import { HighlightItem } from "../components/HighlightItem";
import { ClusterContentView } from "../components/ClusterContentView";
import { HighlightMatchesCard } from "../components/HighlightMatchesCard";
import type { HighlightCluster as HighlightClusterType, Slide } from "../types";
import { cn } from "../lib/utils";

const excerpt =
  "language models (LLMs), arguing that their perceived selfhood emerges from algorithmic mimicry, anthropomorphic projection, and socio-technical co-construction rather than genuine consciousness.";
const highlightText = "algorithmic mimicry, anthropomorphic projection, and socio-technical";

const makeHighlight = (index: number): Slide => ({
  id: `highlight-${index}`,
  title: highlightText,
  embedding_text: excerpt,
  sourceTerm: "yellow",
  color_hex: "#FFD500",
  article: `Source ${index}`,
  createdAt: "2024-01-01T00:00:00.000Z"
});

const sampleCluster: HighlightClusterType = {
  id: "cluster-1",
  name: "Meaning-making",
  color: "#D1D1D1"
};

const baseHighlights = [1, 2, 3, 4, 5].map(makeHighlight);
const clusterHighlights = baseHighlights.slice(1, 4);
const standaloneHighlights = [baseHighlights[0], baseHighlights[4]];
const initialHighlights = baseHighlights.map((highlight, index) => ({
  ...highlight,
  clusterId: index >= 1 && index <= 3 ? sampleCluster.id : undefined
}));

const meta: Meta<typeof ContentList> = {
  title: "Components/ContentList",
  component: ContentList,
  parameters: {
    layout: "centered"
  },
  decorators: [
    (Story) => (
      <div className="w-[495px] bg-[#f6f6f6] p-[20px]">
        <Story />
      </div>
    )
  ]
};

export default meta;

type Story = StoryObj<typeof ContentList>;

export const Drag: Story = {
  args: {
    variant: "drag",
    slotCount: 3,
    showDragPreview: true
  }
};

export const ClusterActive: Story = {
  args: {
    variant: "clusterActive",
    activeIndex: 1,
    children: (
      <>
        <HighlightItem highlight={standaloneHighlights[0]} variant="list" />
        <HighlightCluster cluster={sampleCluster} highlights={clusterHighlights} isExpanded />
        <HighlightItem highlight={standaloneHighlights[1]} variant="list" />
      </>
    )
  }
};

const ShowcaseInteractive = () => {
  const [highlights, setHighlights] = useState(baseHighlights);
  
  const systemColors = ["negro", "interesante", "buscar", "purpura", "azul", "término clave", "naranja"];
  const [documentColors, setDocumentColors] = useState(["término clave"]);
  
  const handleColorChange = (highlightId: string, newColor: string) => {
    setHighlights(prev => 
      prev.map(h => h.id === highlightId ? { ...h, color_hex: newColor } : h)
    );
  };
  
  return (
    <ContentList variant="default">
      {highlights.map((highlight) => (
        <HighlightMatchesCard
          key={highlight.id}
          label="01.15"
          title={highlight.article || "Document"}
          excerpt={highlight.embedding_text || ""}
          highlightText={highlight.title || ""}
          matches={[]}
          initialExpanded={false}
          highlightColor={highlight.color_hex || "#5FB236"}
          onHighlightColorChange={(newColor) => handleColorChange(highlight.id, newColor)}
          documentColors={documentColors}
          systemColors={systemColors}
          isActive={false}
        />
      ))}
    </ContentList>
  );
};

export const Showcase: Story = {
  render: () => <ShowcaseInteractive />
};

const InteractiveContentList = () => {
  const [clusters, setClusters] = useState<HighlightCluster[]>([sampleCluster]);
  const [highlights, setHighlights] = useState<Slide[]>(initialHighlights);
  const [activeHighlightId, setActiveHighlightId] = useState<string | null>(
    initialHighlights[0]?.id ?? null
  );
  const clusterIndexRef = useRef(2);

  const handleAssignHighlight = (clusterId: string, highlightIds: string[]) => {
    setHighlights((prev) =>
      prev.map((highlight) =>
        highlightIds.includes(highlight.id) ? { ...highlight, clusterId } : highlight
      )
    );
  };

  const handleRemoveHighlight = (_clusterId: string, highlightIds: string[]) => {
    setHighlights((prev) =>
      prev.map((highlight) =>
        highlightIds.includes(highlight.id) ? { ...highlight, clusterId: undefined } : highlight
      )
    );
  };

  const handleCreateClusterWithHighlights = (highlightIds: string[]) => {
    const nextIndex = clusterIndexRef.current;
    const nextCluster: HighlightCluster = {
      id: `cluster-${nextIndex}`,
      name: `Cluster ${nextIndex}`,
      color: "#D1D1D1"
    };
    clusterIndexRef.current += 1;
    setClusters((prev) => [...prev, nextCluster]);
    setHighlights((prev) =>
      prev.map((highlight) =>
        highlightIds.includes(highlight.id)
          ? { ...highlight, clusterId: nextCluster.id }
          : highlight
      )
    );
  };

  return (
    <ContentList>
      <ClusterContentView
        clusters={clusters}
        highlights={highlights}
        activeHighlightId={activeHighlightId}
        onSelectHighlight={setActiveHighlightId}
        onAssignHighlight={handleAssignHighlight}
        onRemoveHighlight={handleRemoveHighlight}
        onCreateClusterWithHighlights={handleCreateClusterWithHighlights}
        className="w-full"
      />
    </ContentList>
  );
};

export const DragAndDrop: Story = {
  render: () => <InteractiveContentList />
};

const MixedListInteractive = () => {
  const [highlights, setHighlights] = useState([makeHighlight(1), makeHighlight(2), makeHighlight(3)]);
  const [selectedHighlightIds, setSelectedHighlightIds] = useState<string[]>([]);
  
  const handleToggleHighlight = (highlightId: string) => {
    setSelectedHighlightIds((prev) =>
      prev.includes(highlightId)
        ? prev.filter((id) => id !== highlightId)
        : [...prev, highlightId]
    );
  };

  return (
    <ContentList
      variant="default"
      enableDragReorder={true}
      onReorder={(newOrder) => {
        const newHighlights = newOrder.map((item: any) => item.props.highlight);
        setHighlights(newHighlights);
      }}
    >
      {highlights.map((highlight) => (
        <HighlightItem
          key={highlight.id}
          highlight={highlight}
          variant="list"
          isActive={selectedHighlightIds.includes(highlight.id)}
          onToggleSelect={() => handleToggleHighlight(highlight.id)}
        />
      ))}
    </ContentList>
  );
};

export const MixedList: Story = {
  render: () => <MixedListInteractive />
};

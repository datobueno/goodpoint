import React, { useRef, useState } from "react";
import type { Meta, StoryObj } from "@storybook/react";
import { ContentList } from "../components/ContentList";
import { HighlightCluster } from "../components/HighlightCluster";
import { HighlightItem } from "../components/HighlightItem";
import { HighlightMatchesCard } from "../components/HighlightMatchesCard";
import type { HighlightCluster as HighlightClusterType, Slide } from "../types";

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
  const [documentColors] = useState(["término clave"]);
  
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
  const [clusters, setClusters] = useState<HighlightClusterType[]>([sampleCluster]);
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
    const nextCluster: HighlightClusterType = {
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
    <ContentList
      enableClustering
      clusters={clusters}
      highlights={highlights}
      activeHighlightId={activeHighlightId}
      onSelectHighlight={setActiveHighlightId}
      onAssignHighlight={handleAssignHighlight}
      onRemoveHighlight={handleRemoveHighlight}
      onCreateClusterWithHighlights={handleCreateClusterWithHighlights}
      className="w-full"
    />
  );
};

export const DragAndDrop: Story = {
  render: () => <InteractiveContentList />
};

const MixedListInteractive = () => {
  const [clusters, setClusters] = useState<HighlightClusterType[]>([
    { id: "mixed-1", name: "Mixed cluster", color: "#D1D1D1" }
  ]);
  const [highlights, setHighlights] = useState<Slide[]>([
    { ...makeHighlight(1), clusterId: "mixed-1" },
    makeHighlight(2),
    makeHighlight(3),
    { ...makeHighlight(4), clusterId: "mixed-1" }
  ]);
  const [activeHighlightId, setActiveHighlightId] = useState<string | null>(
    highlights.find((item) => !item.clusterId)?.id ?? null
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
    const nextCluster: HighlightClusterType = {
      id: `mixed-${nextIndex}`,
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
    <ContentList
      variant="default"
      enableClustering
      enableDragReorder
      enableKeyboardNavigation
      scrollOffset={128}
      dragDropGapHeight={10}
      dragGapAnimationDuration={180}
      slotLabel="SLOT"
      clusters={clusters}
      highlights={highlights}
      activeHighlightId={activeHighlightId}
      onSelectHighlight={setActiveHighlightId}
      onAssignHighlight={handleAssignHighlight}
      onRemoveHighlight={handleRemoveHighlight}
      onCreateClusterWithHighlights={handleCreateClusterWithHighlights}
      onReorder={(newOrder) => {
        type ReorderElementProps =
          { highlight?: { id?: string }; cluster?: { id?: string } };
        const tokens = newOrder
          .map((item) => {
            if (!React.isValidElement(item)) return null;
            const props = item.props as ReorderElementProps;
            if (props.highlight?.id) return `highlight:${props.highlight.id}`;
            if (props.cluster?.id) return `cluster:${props.cluster.id}`;
            return null;
          })
          .filter(Boolean) as string[];
        if (!tokens.length) return;

        setHighlights((prev) => {
          const clusterMap = new Map<string, Slide[]>();
          prev.forEach((highlight) => {
            if (!highlight.clusterId) return;
            const list = clusterMap.get(highlight.clusterId) ?? [];
            list.push(highlight);
            clusterMap.set(highlight.clusterId, list);
          });

          const used = new Set<string>();
          const ordered: Slide[] = [];

          tokens.forEach((token) => {
            if (token.startsWith("highlight:")) {
              const id = token.replace("highlight:", "");
              if (used.has(id)) return;
              const item = prev.find((h) => h.id === id);
              if (!item) return;
              ordered.push(item);
              used.add(id);
              return;
            }
            if (token.startsWith("cluster:")) {
              const id = token.replace("cluster:", "");
              const items = clusterMap.get(id) ?? [];
              items.forEach((item) => {
                if (used.has(item.id)) return;
                ordered.push(item);
                used.add(item.id);
              });
            }
          });

          prev.forEach((item) => {
            if (used.has(item.id)) return;
            ordered.push(item);
          });

          return ordered;
        });
      }}
      onRegisterHighlightRef={() => {}}
      className="w-full"
    />
  );
};

export const MixedList: Story = {
  render: () => <MixedListInteractive />
};

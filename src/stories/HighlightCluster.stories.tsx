import React, { useEffect, useState } from "react";
import type { Meta, StoryObj } from "@storybook/react";
import { fn } from "@storybook/test";
import { HighlightCluster } from "../components/HighlightCluster";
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

const fewHighlights = [1, 2].map(makeHighlight);
const manyHighlights = [1, 2, 3, 4, 5, 6].map(makeHighlight);

const sampleCluster: HighlightClusterType = {
  id: "cluster-1",
  name: "Meaning-making",
  color: "#D1D1D1"
};

const placeholderCluster: HighlightClusterType = {
  id: "cluster-2",
  name: "",
  color: "#D1D1D1"
};

const ToggleHighlightCluster: React.FC<React.ComponentProps<typeof HighlightCluster>> = (props) => {
  const [expanded, setExpanded] = useState(Boolean(props.isExpanded));
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  useEffect(() => {
    setExpanded(Boolean(props.isExpanded));
  }, [props.isExpanded]);

  const handleToggleSelect = (highlightId: string) => {
    setSelectedIds((prev) => {
      if (prev.includes(highlightId)) {
        // Deseleccionar
        return prev.filter((id) => id !== highlightId);
      } else {
        // Seleccionar
        return [...prev, highlightId];
      }
    });
  };

  return (
    <HighlightCluster
      {...props}
      isExpanded={expanded}
      selectedHighlightIds={selectedIds}
      onToggle={() => setExpanded((prev) => !prev)}
      onToggleSelectHighlight={handleToggleSelect}
    />
  );
};

const meta: Meta<typeof HighlightCluster> = {
  title: "Components/HighlightCluster",
  component: HighlightCluster,
  parameters: {
    layout: "centered"
  },
  args: {
    onRegisterHighlightRef: fn()
  },
  decorators: [
    (Story) => (
      <div className="w-[460px] bg-white p-[16px]">
        <Story />
      </div>
    )
  ]
};

export default meta;

type Story = StoryObj<typeof HighlightCluster>;

export const CollapsedFew: Story = {
  args: {
    cluster: sampleCluster,
    highlights: fewHighlights,
    isExpanded: false
  },
  render: (args) => <ToggleHighlightCluster {...args} />
};

export const CollapsedMany: Story = {
  args: {
    cluster: sampleCluster,
    highlights: manyHighlights,
    isExpanded: false
  },
  render: (args) => <ToggleHighlightCluster {...args} />
};

export const Expanded: Story = {
  args: {
    cluster: sampleCluster,
    highlights: manyHighlights,
    isExpanded: true,
    activeHighlightId: manyHighlights[1]?.id
  },
  render: (args) => <ToggleHighlightCluster {...args} />
};

export const PlaceholderName: Story = {
  args: {
    cluster: placeholderCluster,
    highlights: fewHighlights,
    isExpanded: false
  },
  render: (args) => <ToggleHighlightCluster {...args} />
};

const DragReorderCluster = (props: any) => {
  const [highlights, setHighlights] = React.useState(props.highlights || manyHighlights);
  const [selectedIds, setSelectedIds] = React.useState<string[]>([]);

  return (
    <HighlightCluster
      {...props}
      highlights={highlights}
      isExpanded={true}
      enableDragReorder={true}
      selectedHighlightIds={selectedIds}
      onReorderHighlights={(newHighlights) => {
        console.log('Reordered highlights:', newHighlights);
        setHighlights(newHighlights);
      }}
      onToggleSelectHighlight={(highlightId) => {
        setSelectedIds((prev) =>
          prev.includes(highlightId)
            ? prev.filter((id) => id !== highlightId)
            : [...prev, highlightId]
        );
      }}
    />
  );
};

export const WithDragReorder: Story = {
  args: {
    cluster: sampleCluster,
    highlights: manyHighlights
  },
  render: (args) => <DragReorderCluster {...args} />
};

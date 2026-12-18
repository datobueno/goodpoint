import React from "react";
import type { Meta, StoryObj } from "@storybook/react";
import { fn } from "@storybook/test";
import { DndContext } from "@dnd-kit/core";
import { SortableContext, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { HighlightCard } from "../components/HighlightCard";
import { HighlightCardSpacingV2 } from "./internal/HighlightCardSpacingV2";
import type { Slide } from "../types";

const sampleHighlight: Slide = {
  id: "highlight-1",
  title: "algorithmic mimicry, anthropomorphic projection, and socio-technical",
  embedding_text:
    "language models (LLMs), arguing that their perceived selfhood emerges from algorithmic mimicry, anthropomorphic projection, and socio-technical co-construction rather than genuine consciousness.",
  sourceTerm: "yellow",
  color_hex: "#FFD500",
  article: "Ghosh and Ghosh — Who am AI",
  createdAt: "2024-01-01T00:00:00.000Z",
  page: 2,
  lineStart: 6,
  clusterName: "Meaning-making",
  clusterColor: "yellow"
};

// HighlightCard calls useSortable, which requires a DndContext/SortableContext ancestor.
const SortableHarness: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <DndContext>
    <SortableContext items={[sampleHighlight.id]} strategy={verticalListSortingStrategy}>
      {children}
    </SortableContext>
  </DndContext>
);

const meta: Meta<typeof HighlightCard> = {
  title: "Components/HighlightCard",
  component: HighlightCard,
  parameters: {
    layout: "centered"
  },
  args: {
    slide: sampleHighlight,
    index: 0,
    onDelete: fn(),
    onUpdateTitle: fn(),
    onUpdateColor: fn(),
    onRegisterRef: fn(),
    onRegisterToggle: fn(),
    onRegisterCollapse: fn(),
    isActive: true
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

type Story = StoryObj<typeof HighlightCard>;

export const Current: Story = {
  render: (args) => (
    <SortableHarness>
      <HighlightCard {...args} />
    </SortableHarness>
  )
};

export const SpacingSystemApplied: Story = {
  render: (args) => (
    <SortableHarness>
      <HighlightCardSpacingV2 {...(args as any)} />
    </SortableHarness>
  )
};

export const Comparison: Story = {
  parameters: {
    layout: "padded"
  },
  render: (args) => (
    <div className="flex gap-12">
      <div className="flex w-[460px] flex-col gap-3">
        <p className="text-xs font-semibold uppercase tracking-wide text-neutral-500">
          Current (gap-6 / mt-2)
        </p>
        <div className="rounded-lg border border-neutral-200 bg-white p-4">
          <SortableHarness>
            <HighlightCard {...args} />
          </SortableHarness>
        </div>
      </div>
      <div className="flex w-[460px] flex-col gap-3">
        <p className="text-xs font-semibold uppercase tracking-wide text-neutral-500">
          Spacing system applied (gap-4 / mt-4)
        </p>
        <div className="rounded-lg border border-neutral-200 bg-white p-4">
          <SortableHarness>
            <HighlightCardSpacingV2 {...(args as any)} />
          </SortableHarness>
        </div>
      </div>
    </div>
  )
};

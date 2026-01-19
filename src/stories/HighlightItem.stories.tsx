import { useState } from "react";
import type { Meta, StoryObj } from "@storybook/react";
import { fn } from "@storybook/test";
import { HighlightItem } from "../components/HighlightItem";
import type { Slide } from "../types";

const sampleHighlight: Slide = {
  id: "highlight-1",
  title: "algorithmic mimicry, anthropomorphic projection, and socio-technical",
  embedding_text:
    "language models (LLMs), arguing that their perceived selfhood emerges from algorithmic mimicry, anthropomorphic projection, and socio-technical co-construction rather than genuine consciousness.",
  sourceTerm: "yellow",
  color_hex: "#FFD500",
  article: "Ghosh and Ghosh — Who am AI",
  createdAt: "2024-01-01T00:00:00.000Z"
};

const meta: Meta<typeof HighlightItem> = {
  title: "Components/HighlightItem",
  component: HighlightItem,
  parameters: {
    layout: "centered"
  },
  args: {
    highlight: sampleHighlight,
    onSelect: fn(),
    onToggleSelect: fn(),
    onRegisterRef: fn()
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

type Story = StoryObj<typeof HighlightItem>;

const InteractiveHighlightItem = (args: any) => {
  const [isActive, setIsActive] = useState(args.isActive || false);
  
  return (
    <HighlightItem
      {...args}
      isActive={isActive}
      onToggleSelect={() => setIsActive(!isActive)}
    />
  );
};

export const Idle: Story = {
  args: {
    forceHover: false,
    isActive: false,
    variant: "default"
  },
  render: (args) => <InteractiveHighlightItem {...args} />
};

export const Hover: Story = {
  args: {
    forceHover: true,
    isActive: false,
    variant: "default"
  },
  render: (args) => <InteractiveHighlightItem {...args} />
};

export const Active: Story = {
  args: {
    isActive: true,
    variant: "default"
  },
  render: (args) => <InteractiveHighlightItem {...args} />
};

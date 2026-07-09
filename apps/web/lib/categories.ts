// Category display names + colors, consistent across review & exports.
export const CATEGORIES: Record<
  string,
  { label: string; chip: string; bar: string }
> = {
  funny_animal_reaction: {
    label: "Funny",
    chip: "bg-amber-500/15 text-amber-300 border-amber-500/40",
    bar: "bg-amber-400",
  },
  emotional_rescue: {
    label: "Emotional",
    chip: "bg-rose-500/15 text-rose-300 border-rose-500/40",
    bar: "bg-rose-400",
  },
  educational_fact: {
    label: "Educational",
    chip: "bg-sky-500/15 text-sky-300 border-sky-500/40",
    bar: "bg-sky-400",
  },
  viral_moment: {
    label: "Viral",
    chip: "bg-violet-500/15 text-violet-300 border-violet-500/40",
    bar: "bg-violet-400",
  },
  action: {
    label: "Action",
    chip: "bg-orange-500/15 text-orange-300 border-orange-500/40",
    bar: "bg-orange-400",
  },
  cute: {
    label: "Cute",
    chip: "bg-pink-500/15 text-pink-300 border-pink-500/40",
    bar: "bg-pink-400",
  },
  before_after: {
    label: "Before / After",
    chip: "bg-teal-500/15 text-teal-300 border-teal-500/40",
    bar: "bg-teal-400",
  },
  other: {
    label: "Other",
    chip: "bg-neutral-500/15 text-neutral-300 border-neutral-500/40",
    bar: "bg-neutral-400",
  },
};

export const cat = (type: string) => CATEGORIES[type] ?? CATEGORIES.other;

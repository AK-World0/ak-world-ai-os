export const AVATAR_CATALOG = [
  {
    id: "ak_bot_blue",
    name: "AK Bot Blue",
    category: "Compact Robot",
    presentation: "neutral",
    outfit: "white + blue",
    kind: "robot",
    theme: "blue",
    description: "Friendly compact desktop companion with expressive face and full-body motion.",
  },
  {
    id: "ak_bot_exec",
    name: "AK Executive Bot",
    category: "Executive Robot",
    presentation: "neutral",
    outfit: "graphite + silver",
    kind: "robot",
    theme: "executive",
    description: "Premium dark executive finish for work and CEO-side use.",
  },
  {
    id: "ak_bot_night",
    name: "AK Night Bot",
    category: "Compact Robot",
    presentation: "neutral",
    outfit: "midnight + cyan",
    kind: "robot",
    theme: "night",
    description: "Low-glare dark companion for evening and focused work.",
  },
];

export function avatarById(id) {
  return AVATAR_CATALOG.find((item) => item.id === id) || AVATAR_CATALOG[0];
}

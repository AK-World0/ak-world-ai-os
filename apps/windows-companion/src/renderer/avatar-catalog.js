export const AVATAR_CATALOG = [
  {
    id: "ak_bot_blue",
    name: "AK Nova",
    category: "Premium Desktop Robot",
    presentation: "neutral",
    outfit: "pearl white + electric blue",
    kind: "robot",
    theme: "blue",
    description: "Friendly premium mini companion inspired by modern personal assistant robots.",
  },
  {
    id: "ak_bot_exec",
    name: "AK Executive",
    category: "Executive Desktop Robot",
    presentation: "neutral",
    outfit: "pearl silver + royal blue",
    kind: "robot",
    theme: "executive",
    description: "Professional CEO-side finish with subtle motion and polished metallic detail.",
  },
  {
    id: "ak_bot_night",
    name: "AK Halo Night",
    category: "Focus Desktop Robot",
    presentation: "neutral",
    outfit: "midnight graphite + cyan",
    kind: "robot",
    theme: "night",
    description: "Low-glare premium assistant for evening work and focused sessions.",
  },
];

export function avatarById(id) {
  return AVATAR_CATALOG.find((item) => item.id === id) || AVATAR_CATALOG[0];
}

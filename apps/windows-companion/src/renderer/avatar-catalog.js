export const AVATAR_CATALOG = [
  {
    id: "ak_bot_blue",
    name: "AK Nova",
    category: "Premium Desktop Robot",
    presentation: "neutral",
    outfit: "pearl white + electric blue",
    kind: "robot",
    theme: "blue",
    description: "Rigged animated desktop companion with authored idle, walk, sit, stand and wave motion.",
  },
  {
    id: "ak_bot_exec",
    name: "AK Executive",
    category: "Executive Desktop Robot",
    presentation: "neutral",
    outfit: "pearl silver + royal blue",
    kind: "robot",
    theme: "executive",
    description: "Rigged executive robot with authored skeletal motion and a polished blue/silver runtime theme.",
  },
  {
    id: "ak_bot_night",
    name: "AK Halo Night",
    category: "Focus Desktop Robot",
    presentation: "neutral",
    outfit: "midnight graphite + cyan",
    kind: "robot",
    theme: "night",
    description: "Rigged low-glare companion using the same authored animation system for focus sessions.",
  },
];

export function avatarById(id) {
  return AVATAR_CATALOG.find((item) => item.id === id) || AVATAR_CATALOG[0];
}

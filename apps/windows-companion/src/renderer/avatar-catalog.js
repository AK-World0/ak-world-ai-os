export const AVATAR_CATALOG = [
  {
    id: "human_female",
    name: "Female Executive",
    category: "Realistic Human",
    presentation: "female",
    outfit: "professional office",
    kind: "human",
    slot: "female",
    voice_gender: "female",
    theme: "blue",
    description: "Import a realistic rigged female GLB/VRM. The voice switches to a natural female voice automatically.",
  },
  {
    id: "human_male",
    name: "Male Executive",
    category: "Realistic Human",
    presentation: "male",
    outfit: "professional office",
    kind: "human",
    slot: "male",
    voice_gender: "male",
    theme: "executive",
    description: "Import a realistic rigged male GLB/VRM. The voice switches to a natural male voice automatically.",
  },
  {
    id: "ak_bot_blue",
    name: "AK Nova",
    category: "Rigged Robot",
    presentation: "neutral",
    outfit: "friendly assistant",
    kind: "robot",
    asset: "godot",
    voice_gender: "male",
    theme: "blue",
    description: "A distinct CC0 rigged robot with its own animation set. V19 default.",
  },
  {
    id: "ak_bot_exec",
    name: "AK Expressive",
    category: "Rigged Robot",
    presentation: "neutral",
    outfit: "executive assistant",
    kind: "robot",
    asset: "expressive",
    voice_gender: "male",
    theme: "executive",
    description: "The expressive CC0 robot with authored idle, walk, sit, stand and wave motion.",
  },
  {
    id: "ak_bot_custom",
    name: "Custom Robot",
    category: "Owner Robot",
    presentation: "neutral",
    outfit: "owner supplied",
    kind: "robot_custom",
    slot: "robot",
    voice_gender: "male",
    theme: "night",
    description: "Import another licensed rigged robot while keeping the same executive voice and action system.",
  },
];

export function avatarById(id) {
  return AVATAR_CATALOG.find((item) => item.id === id) ||
    AVATAR_CATALOG.find((item) => item.id === "ak_bot_blue") ||
    AVATAR_CATALOG[0];
}

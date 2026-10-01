export const AVATAR_CATALOG = [
  {
    id: "human_female",
    name: "Female Executive",
    category: "Human Executive",
    presentation: "female",
    outfit: "professional business",
    kind: "human",
    slot: "female",
    voice_gender: "female",
    theme: "blue",
    description: "Natural female executive voice; AK Nova appears temporarily until a licensed realistic female GLB/VRM is imported.",
  },
  {
    id: "human_male",
    name: "Male Executive",
    category: "Human Executive",
    presentation: "male",
    outfit: "professional business",
    kind: "human",
    slot: "male",
    voice_gender: "male",
    theme: "executive",
    description: "Natural male executive voice; AK Nova appears temporarily until a licensed realistic male GLB/VRM is imported.",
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
    description: "Distinct CC0 rigged robot with its own animation set. Compact default for desktop use.",
  },
  {
    id: "ak_bot_exec",
    name: "Legacy Expressive (not final art)",
    category: "Rigged Robot",
    presentation: "neutral",
    outfit: "executive assistant",
    kind: "robot",
    asset: "expressive",
    voice_gender: "male",
    theme: "executive",
    description: "Legacy diagnostic rig only; not presented as the final premium visual.",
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
    description: "Import a licensed rigged GLB/VRM robot while keeping the same voice, action and executive brain system.",
  },
];

export function avatarById(id) {
  return AVATAR_CATALOG.find((item) => item.id === id) ||
    AVATAR_CATALOG.find((item) => item.id === "ak_bot_blue") ||
    AVATAR_CATALOG[0];
}

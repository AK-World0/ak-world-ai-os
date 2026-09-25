import executiveFemale1 from "./assets/avatars/Asian_F_1_Busi.vrm?url";
import executiveFemale2 from "./assets/avatars/White_F_1_Busi.vrm?url";
import executiveMale1 from "./assets/avatars/Asian_M_1_Busi.vrm?url";
import executiveMale2 from "./assets/avatars/White_M_1_Busi.vrm?url";
import casualFemale1 from "./assets/avatars/Black_F_1_Casual.vrm?url";
import casualMale1 from "./assets/avatars/Hispanic_M_1_Casual.vrm?url";

export const AVATAR_CATALOG = [
  {
    id: "executive_female_1",
    name: "Executive Woman 01",
    category: "Corporate",
    presentation: "female",
    outfit: "business",
    url: executiveFemale1,
  },
  {
    id: "executive_female_2",
    name: "Executive Woman 02",
    category: "Corporate",
    presentation: "female",
    outfit: "business",
    url: executiveFemale2,
  },
  {
    id: "executive_male_1",
    name: "Executive Man 01",
    category: "Corporate",
    presentation: "male",
    outfit: "business",
    url: executiveMale1,
  },
  {
    id: "executive_male_2",
    name: "Executive Man 02",
    category: "Corporate",
    presentation: "male",
    outfit: "business",
    url: executiveMale2,
  },
  {
    id: "casual_female_1",
    name: "Companion Woman 01",
    category: "Casual / Entertainment",
    presentation: "female",
    outfit: "casual",
    url: casualFemale1,
  },
  {
    id: "casual_male_1",
    name: "Companion Man 01",
    category: "Casual / Entertainment",
    presentation: "male",
    outfit: "casual",
    url: casualMale1,
  },
];

export function avatarById(id) {
  return AVATAR_CATALOG.find((item) => item.id === id) || AVATAR_CATALOG[0];
}

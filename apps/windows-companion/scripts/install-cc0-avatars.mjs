// Download only officially designated CC0 VRoid HairSample assets.
// Source repo revision and original Git blob SHA-1 are pinned to prevent
// silently replacing the owner's desktop character with changed content.
import { createHash } from "node:crypto";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url));
const folder = join(root, "..", "src", "renderer", "assets", "avatars");
const base = "https://raw.githubusercontent.com/madjin/vrm-samples/e16eb187100149a315ad92c3c9968f1d5baa6c7d/vroid/beta";
const models = [
  { name: "CC0_HairSample_Female.vrm", original: "HairSample_Female.vrm",
    length: 17518216, gitSha: "0e5235f9a7972fbcbceb74960479b208c27a8707" },
  { name: "CC0_HairSample_Male.vrm", original: "HairSample_Male.vrm",
    length: 18481892, gitSha: "46e8c583ce5df3b8ee167141b59ba3ad583a2687" },
];
function verify(buffer, model) {
  if (buffer.readUInt32LE(0) !== 0x46546c67 || buffer.readUInt32LE(16) !== 0x4e4f534a) {
    throw new Error("Avatar is not a valid binary glTF.");
  }
  const json = JSON.parse(buffer.subarray(20, 20 + buffer.readUInt32LE(12)).toString("utf8"));
  console.log("AK_CC0_SOURCE", model.name, JSON.stringify({
    images: json.images?.length || 0, textures: json.textures?.length || 0,
    materialCount: json.materials?.length || 0,
    baseColorTextures: json.materials?.filter(m => m.pbrMetallicRoughness?.baseColorTexture).length || 0,
    legacyMainTextures: json.extensions?.VRM?.materialProperties?.filter(m => m.textureProperties?._MainTex !== undefined).length || 0,
    sampleMaterials: json.materials?.slice(0, 2),
    sampleLegacy: json.extensions?.VRM?.materialProperties?.slice(0, 2),
  }));
  const hash = createHash("sha1").update(`blob ${buffer.length}\0`).update(buffer).digest("hex");
  if (buffer.length !== model.length || hash !== model.gitSha) {
    throw new Error(`CC0 avatar integrity mismatch: ${model.name}`);
  }
}
await mkdir(folder, { recursive: true });
for (const model of models) {
  const destination = join(folder, model.name);
  let valid = false;
  try { verify(await readFile(destination), model); valid = true; } catch {}
  if (valid) { console.log(`Verified: ${model.name}`); continue; }
  const response = await fetch(`${base}/${model.original}`, { signal: AbortSignal.timeout(90000) });
  if (!response.ok) throw new Error(`CC0 download failed: ${model.original} HTTP ${response.status}`);
  const declaredSize = Number(response.headers.get("content-length") || 0);
  if (declaredSize > model.length + 100) throw new Error("Unexpectedly large avatar download.");
  const data = Buffer.from(await response.arrayBuffer());
  verify(data, model);
  await writeFile(destination, data);
  console.log(`Downloaded and verified: ${model.name}`);
}

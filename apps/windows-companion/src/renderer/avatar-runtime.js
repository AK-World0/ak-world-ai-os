import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";
import referenceModelUrl from "./assets/cc0-female-rig-reference.vrm?url";

const VALID_STATES = new Set([
  "idle",
  "listening",
  "thinking",
  "speaking",
  "greeting",
  "interrupted",
  "walking",
]);

function base64ToArrayBuffer(value) {
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return bytes.buffer;
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

export class RiggedAvatarRuntime {
  constructor(canvas, statusElement) {
    this.canvas = canvas;
    this.statusElement = statusElement;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(24, 1, 0.01, 100);
    this.camera.position.set(0, 1.15, 4.4);
    this.camera.lookAt(0, 0.85, 0);

    this.renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: true,
      antialias: true,
      powerPreference: "high-performance",
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.setClearColor(0x000000, 0);

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x253040, 2.5));
    const key = new THREE.DirectionalLight(0xffffff, 3.0);
    key.position.set(2.2, 3.2, 3.4);
    this.scene.add(key);
    const fill = new THREE.DirectionalLight(0xb7ccff, 1.4);
    fill.position.set(-2.5, 1.8, 2.0);
    this.scene.add(fill);

    this.clock = new THREE.Clock();
    this.modelRoot = null;
    this.vrm = null;
    this.gltf = null;
    this.baseScale = 1;
    this.ownerScale = 1;
    this.movementMultiplier = 1;
    this.state = "idle";
    this.speechLevel = 0;
    this.bones = new Map();
    this.baseBoneRotations = new Map();
    this.baseBonePositions = new Map();
    this.loadedModelKey = "";

    this.resizeObserver = new ResizeObserver(() => this.resize());
    this.resizeObserver.observe(canvas);
    window.addEventListener("resize", () => this.resize());

    this.resize();
    this.animate = this.animate.bind(this);
    requestAnimationFrame(this.animate);
  }

  setStatus(text, kind = "info") {
    if (!this.statusElement) return;
    this.statusElement.textContent = text || "";
    this.statusElement.dataset.kind = kind;
    this.statusElement.classList.toggle("visible", Boolean(text));
  }

  async loadBundledReference() {
    if (this.loadedModelKey === "bundled-reference") return;
    this.setStatus("Loading rigged 3D reference…");
    const response = await fetch(referenceModelUrl);
    if (!response.ok) throw new Error("Bundled rigged reference model could not be loaded.");
    await this.loadArrayBuffer(await response.arrayBuffer(), {
      key: "bundled-reference",
      developmentReference: true,
    });
  }

  async loadCustomPayload(payload) {
    if (!payload?.base64 || !payload?.info?.sha256) return false;
    const key = `custom:${payload.info.sha256}`;
    if (this.loadedModelKey === key) return true;

    this.setStatus("Loading corporate rigged avatar…");
    await this.loadArrayBuffer(base64ToArrayBuffer(payload.base64), {
      key,
      developmentReference: false,
    });
    return true;
  }

  async loadArrayBuffer(buffer, descriptor) {
    const loader = new GLTFLoader();
    loader.register((parser) => new VRMLoaderPlugin(parser));

    const gltf = await new Promise((resolve, reject) => {
      loader.parse(buffer, "", resolve, reject);
    });

    const vrm = gltf.userData?.vrm ?? null;

    if (this.modelRoot) {
      this.scene.remove(this.modelRoot);
      this.disposeObject(this.modelRoot);
    }

    this.gltf = gltf;
    this.vrm = vrm;
    this.modelRoot = vrm?.scene ?? gltf.scene;
    if (!this.modelRoot) throw new Error("No renderable 3D scene found.");

    if (vrm) {
      try { VRMUtils.removeUnnecessaryVertices(vrm.scene); } catch {}
      try { VRMUtils.combineSkeletons(vrm.scene); } catch {}
      try { VRMUtils.rotateVRM0(vrm); } catch {}
    }

    this.scene.add(this.modelRoot);
    this.captureBones();
    this.fitModel();
    this.loadedModelKey = descriptor.key;

    let skinned = false;
    this.modelRoot.traverse((node) => {
      if (node.isSkinnedMesh && node.skeleton?.bones?.length > 5) skinned = true;
    });

    if (!skinned) {
      this.setStatus("Model loaded, but no humanoid skeleton was detected.", "warning");
    } else if (descriptor.developmentReference) {
      this.setStatus(
        "Rigged 3D engine active · development female rig. Import the final corporate VRM/GLB from Owner Dashboard.",
        "reference",
      );
    } else if (!vrm) {
      this.setStatus(
        "Rigged GLB active · body skeleton detected. VRM is recommended for face/blink/lip expressions.",
        "warning",
      );
    } else {
      this.setStatus("", "ready");
    }
  }

  captureBones() {
    this.bones.clear();
    this.baseBoneRotations.clear();
    this.baseBonePositions.clear();

    const vrmNames = [
      "hips","spine","chest","upperChest","neck","head",
      "leftShoulder","rightShoulder",
      "leftUpperArm","rightUpperArm","leftLowerArm","rightLowerArm",
      "leftUpperLeg","rightUpperLeg","leftLowerLeg","rightLowerLeg",
    ];

    if (this.vrm?.humanoid) {
      for (const name of vrmNames) {
        const node = this.vrm.humanoid.getNormalizedBoneNode(name);
        if (node) this.registerBone(name, node);
      }
      return;
    }

    const aliases = {
      hips: ["hips", "pelvis"],
      spine: ["spine"],
      chest: ["chest", "spine1"],
      upperChest: ["upperchest", "spine2"],
      neck: ["neck"],
      head: ["head"],
      leftUpperArm: ["leftupperarm", "upperarm_l"],
      rightUpperArm: ["rightupperarm", "upperarm_r"],
      leftLowerArm: ["leftlowerarm", "lowerarm_l", "forearm_l"],
      rightLowerArm: ["rightlowerarm", "lowerarm_r", "forearm_r"],
      leftUpperLeg: ["leftupperleg", "thigh_l"],
      rightUpperLeg: ["rightupperleg", "thigh_r"],
      leftLowerLeg: ["leftlowerleg", "calf_l"],
      rightLowerLeg: ["rightlowerleg", "calf_r"],
    };

    const allBones = [];
    this.modelRoot?.traverse((node) => {
      if (node.isBone) allBones.push(node);
    });

    for (const [semantic, candidates] of Object.entries(aliases)) {
      const match = allBones.find((bone) => {
        const normalized = String(bone.name || "").toLowerCase().replace(/[^a-z0-9]/g, "");
        return candidates.some((candidate) =>
          normalized.includes(candidate.toLowerCase().replace(/[^a-z0-9]/g, "")),
        );
      });
      if (match) this.registerBone(semantic, match);
    }
  }

  registerBone(name, node) {
    this.bones.set(name, node);
    this.baseBoneRotations.set(name, node.quaternion.clone());
    this.baseBonePositions.set(name, node.position.clone());
  }

  fitModel() {
    if (!this.modelRoot) return;
    this.modelRoot.scale.setScalar(1);
    this.modelRoot.position.set(0, 0, 0);
    this.modelRoot.updateMatrixWorld(true);

    const box = new THREE.Box3().setFromObject(this.modelRoot);
    const size = new THREE.Vector3();
    box.getSize(size);
    this.baseScale = 2.45 / Math.max(0.01, size.y);
    this.applyScale();

    this.modelRoot.updateMatrixWorld(true);
    const scaledBox = new THREE.Box3().setFromObject(this.modelRoot);
    const center = new THREE.Vector3();
    scaledBox.getCenter(center);

    this.modelRoot.position.x -= center.x;
    this.modelRoot.position.y -= scaledBox.min.y + 1.18;
    this.modelRoot.position.z -= center.z;
  }

  applyScale() {
    if (this.modelRoot) this.modelRoot.scale.setScalar(this.baseScale * this.ownerScale);
  }

  setOwnerScale(percent) {
    this.ownerScale = clamp(Number(percent || 100) / 100, 0.55, 1.8);
    this.applyScale();
  }

  setMovementLevel(level) {
    this.movementMultiplier =
      level === "subtle" ? 0.55 :
      level === "expressive" ? 1.4 :
      1.0;
  }

  setState(next) {
    this.state = VALID_STATES.has(next) ? next : "idle";
  }

  setSpeechLevel(level) {
    this.speechLevel = clamp(Number(level || 0), 0, 1);
  }

  rotateBone(name, x = 0, y = 0, z = 0) {
    const bone = this.bones.get(name);
    const base = this.baseBoneRotations.get(name);
    if (!bone || !base) return;

    bone.quaternion.copy(base);
    bone.quaternion.multiply(
      new THREE.Quaternion().setFromEuler(
        new THREE.Euler(
          x * this.movementMultiplier,
          y * this.movementMultiplier,
          z * this.movementMultiplier,
          "XYZ",
        ),
      ),
    );
  }

  restoreBonePositions() {
    for (const [name, position] of this.baseBonePositions.entries()) {
      const bone = this.bones.get(name);
      if (bone) bone.position.copy(position);
    }
  }

  animateBones(t) {
    if (!this.modelRoot) return;

    this.restoreBonePositions();
    const breath = Math.sin(t * 1.65) * 0.018;
    const sway = Math.sin(t * 0.7) * 0.025;
    const talk = Math.sin(t * 5.0);
    const walk = Math.sin(t * 5.8);

    this.rotateBone("spine", breath, 0, sway * 0.2);
    this.rotateBone("chest", breath * 0.7, sway * 0.2, -sway * 0.15);
    this.rotateBone("head", 0, sway * 0.35, Math.sin(t * 0.5) * 0.01);

    if (this.state === "listening") {
      this.rotateBone("head", -0.035, 0.03 + sway * 0.2, 0.055);
      this.rotateBone("leftUpperArm", -0.06, 0, -0.08);
      this.rotateBone("rightUpperArm", -0.06, 0, 0.08);
    } else if (this.state === "thinking") {
      this.rotateBone("head", 0.06, -0.10 + sway * 0.2, -0.025);
      this.rotateBone("rightUpperArm", -0.45, 0.10, 0.34);
      this.rotateBone("rightLowerArm", -0.55, 0, 0.06);
    } else if (this.state === "speaking") {
      const gesture = 0.18 + talk * 0.08;
      this.rotateBone("rightUpperArm", -0.25, 0.05, 0.28 + gesture);
      this.rotateBone("rightLowerArm", -0.28 - gesture * 0.6, 0, 0.06);
      this.rotateBone("leftUpperArm", -0.16, -0.04, -0.20 - gesture * 0.4);
    } else if (this.state === "greeting") {
      this.rotateBone("rightUpperArm", -0.70, 0.10, 0.85);
      this.rotateBone("rightLowerArm", -0.45, 0, Math.sin(t * 8) * 0.30);
    } else if (this.state === "interrupted") {
      this.rotateBone("head", -0.08, 0.08, 0);
      this.rotateBone("rightUpperArm", -0.10, 0, 0.12);
      this.rotateBone("leftUpperArm", -0.10, 0, -0.12);
    } else if (this.state === "walking") {
      this.rotateBone("leftUpperLeg", walk * 0.36, 0, 0);
      this.rotateBone("rightUpperLeg", -walk * 0.36, 0, 0);
      this.rotateBone("leftLowerLeg", Math.max(0, -walk) * 0.42, 0, 0);
      this.rotateBone("rightLowerLeg", Math.max(0, walk) * 0.42, 0, 0);
      this.rotateBone("leftUpperArm", -walk * 0.22, 0, -0.06);
      this.rotateBone("rightUpperArm", walk * 0.22, 0, 0.06);
    }

    const hips = this.bones.get("hips");
    const hipsBase = this.baseBonePositions.get("hips");
    if (hips && hipsBase) {
      hips.position.copy(hipsBase);
      hips.position.y += breath * 0.18;
      if (this.state === "walking") hips.position.y += Math.abs(walk) * 0.018;
    }
  }

  animateExpressions(t) {
    const expressions = this.vrm?.expressionManager;
    if (!expressions) return;

    const cycle = t % 4.6;
    let blink = 0;
    if (cycle > 4.32 && cycle < 4.48) {
      const p = (cycle - 4.32) / 0.16;
      blink = p < 0.5 ? p * 2 : (1 - p) * 2;
    }

    try { expressions.setValue("blink", blink); } catch {}

    const mouth = this.state === "speaking"
      ? clamp(this.speechLevel * 1.55, 0.04, 0.92)
      : 0;

    try { expressions.setValue("aa", mouth); } catch {}
    try {
      expressions.setValue(
        "happy",
        this.state === "greeting" ? 0.20 : this.state === "speaking" ? 0.06 : 0,
      );
    } catch {}
  }

  resize() {
    const width = Math.max(1, this.canvas.clientWidth || 520);
    const height = Math.max(1, this.canvas.clientHeight || 760);
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
  }

  animate() {
    requestAnimationFrame(this.animate);
    const dt = Math.min(this.clock.getDelta(), 0.05);
    const t = performance.now() / 1000;

    this.animateBones(t);
    this.animateExpressions(t);
    if (this.vrm) this.vrm.update(dt);
    this.renderer.render(this.scene, this.camera);
  }

  disposeObject(root) {
    root.traverse((node) => {
      if (node.geometry?.dispose) node.geometry.dispose();
      const materials = Array.isArray(node.material) ? node.material : [node.material];
      for (const material of materials) {
        if (!material) continue;
        for (const value of Object.values(material)) {
          if (value?.isTexture && value.dispose) value.dispose();
        }
        material.dispose?.();
      }
    });
  }
}

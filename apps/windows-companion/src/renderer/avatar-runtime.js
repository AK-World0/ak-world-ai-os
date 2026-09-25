import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";

const STATES = new Set([
  "idle",
  "attentive",
  "listening",
  "thinking",
  "speaking",
  "greeting",
  "interrupted",
  "walking",
  "urgent",
]);

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function decodeBase64(value) {
  const raw = atob(value);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
  return bytes.buffer;
}

export class HumanAvatarRuntime {
  constructor(canvas, statusElement) {
    this.canvas = canvas;
    this.statusElement = statusElement;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(25, 1, 0.01, 100);
    this.camera.position.set(0, 1.2, 4.4);
    this.camera.lookAt(0, 0.9, 0);

    this.renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: true,
      antialias: true,
      powerPreference: "high-performance",
    });
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x1b2330, 2.3));
    const key = new THREE.DirectionalLight(0xffffff, 3.2);
    key.position.set(2.2, 3.4, 3.0);
    this.scene.add(key);
    const fill = new THREE.DirectionalLight(0xb4c8ff, 1.6);
    fill.position.set(-2.0, 2.0, 1.8);
    this.scene.add(fill);
    const rim = new THREE.DirectionalLight(0xffd9c8, 1.0);
    rim.position.set(0, 2.5, -3.0);
    this.scene.add(rim);

    this.clock = new THREE.Clock();
    this.modelRoot = null;
    this.vrm = null;
    this.currentKey = "";
    this.baseScale = 1;
    this.ownerScale = 1;
    this.movement = 1;
    this.state = "idle";
    this.speechLevel = 0;
    this.lookX = 0;
    this.lookY = 0;
    this.bones = new Map();
    this.baseRot = new Map();
    this.basePos = new Map();
    this.morphMeshes = [];

    new ResizeObserver(() => this.resize()).observe(canvas);
    window.addEventListener("resize", () => this.resize());
    window.addEventListener("mousemove", (event) => {
      this.lookX = (event.clientX / Math.max(1, window.innerWidth) - 0.5) * 2;
      this.lookY = (event.clientY / Math.max(1, window.innerHeight) - 0.5) * 2;
    });

    this.resize();
    this.animate = this.animate.bind(this);
    requestAnimationFrame(this.animate);
  }

  status(text, kind = "info") {
    if (!this.statusElement) return;
    this.statusElement.textContent = text || "";
    this.statusElement.dataset.kind = kind;
    this.statusElement.classList.toggle("visible", Boolean(text));
  }

  async loadUrl(url, key, label) {
    if (!url || this.currentKey === key) return;
    this.status(`Loading ${label || "avatar"}…`);
    const response = await fetch(url);
    if (!response.ok) throw new Error(`Avatar asset failed to load (${response.status}).`);
    await this.loadBuffer(await response.arrayBuffer(), key, label);
  }

  async loadCustom(payload) {
    if (!payload?.base64 || !payload?.info?.sha256) return;
    const key = `custom:${payload.info.sha256}`;
    if (this.currentKey === key) return;
    this.status("Loading custom rigged avatar…");
    await this.loadBuffer(decodeBase64(payload.base64), key, payload.info.original_name || "Custom avatar");
  }

  async loadBuffer(buffer, key, label) {
    const loader = new GLTFLoader();
    loader.register((parser) => new VRMLoaderPlugin(parser));

    const gltf = await new Promise((resolve, reject) => {
      loader.parse(buffer, "", resolve, reject);
    });

    const vrm = gltf.userData?.vrm ?? null;
    const root = vrm?.scene ?? gltf.scene;
    if (!root) throw new Error("Avatar contains no renderable 3D scene.");

    if (this.modelRoot) {
      this.scene.remove(this.modelRoot);
      this.dispose(this.modelRoot);
    }

    if (vrm) {
      try { VRMUtils.removeUnnecessaryVertices(vrm.scene); } catch {}
      try { VRMUtils.combineSkeletons(vrm.scene); } catch {}
      try { VRMUtils.rotateVRM0(vrm); } catch {}
    }

    this.vrm = vrm;
    this.modelRoot = root;
    this.scene.add(root);
    this.captureRig();
    this.fitModel();
    this.currentKey = key;

    let skinned = false;
    root.traverse((node) => {
      if (node.isSkinnedMesh && node.skeleton?.bones?.length > 8) skinned = true;
    });

    if (!skinned) {
      this.status("Model loaded but a usable humanoid skeleton was not detected.", "warning");
    } else if (!vrm) {
      this.status(`${label} loaded. Body rig detected; VRM is recommended for face/lip expressions.`, "warning");
    } else {
      this.status("", "ready");
    }
  }

  captureRig() {
    this.bones.clear();
    this.baseRot.clear();
    this.basePos.clear();
    this.morphMeshes = [];

    const names = [
      "hips", "spine", "chest", "upperChest", "neck", "head",
      "leftShoulder", "rightShoulder",
      "leftUpperArm", "rightUpperArm", "leftLowerArm", "rightLowerArm",
      "leftHand", "rightHand",
      "leftUpperLeg", "rightUpperLeg", "leftLowerLeg", "rightLowerLeg",
      "leftFoot", "rightFoot",
    ];

    if (this.vrm?.humanoid) {
      for (const name of names) {
        const node = this.vrm.humanoid.getNormalizedBoneNode(name);
        if (node) this.registerBone(name, node);
      }
    } else {
      const aliases = {
        hips: ["hips", "pelvis"],
        spine: ["spine"],
        chest: ["chest", "spine1"],
        upperChest: ["upperchest", "spine2"],
        neck: ["neck"],
        head: ["head"],
        leftUpperArm: ["leftupperarm", "upperarm_l"],
        rightUpperArm: ["rightupperarm", "upperarm_r"],
        leftLowerArm: ["leftlowerarm", "forearm_l", "lowerarm_l"],
        rightLowerArm: ["rightlowerarm", "forearm_r", "lowerarm_r"],
        leftUpperLeg: ["leftupperleg", "thigh_l"],
        rightUpperLeg: ["rightupperleg", "thigh_r"],
        leftLowerLeg: ["leftlowerleg", "calf_l"],
        rightLowerLeg: ["rightlowerleg", "calf_r"],
      };

      const bones = [];
      this.modelRoot?.traverse((node) => {
        if (node.isBone) bones.push(node);
      });

      for (const [semantic, candidates] of Object.entries(aliases)) {
        const hit = bones.find((bone) => {
          const normalized = String(bone.name || "").toLowerCase().replace(/[^a-z0-9]/g, "");
          return candidates.some((candidate) =>
            normalized.includes(candidate.toLowerCase().replace(/[^a-z0-9]/g, "")),
          );
        });
        if (hit) this.registerBone(semantic, hit);
      }
    }

    this.modelRoot?.traverse((node) => {
      if (node.isMesh && node.morphTargetDictionary && node.morphTargetInfluences) {
        this.morphMeshes.push(node);
      }
    });
  }

  registerBone(name, bone) {
    this.bones.set(name, bone);
    this.baseRot.set(name, bone.quaternion.clone());
    this.basePos.set(name, bone.position.clone());
  }

  fitModel() {
    if (!this.modelRoot) return;
    this.modelRoot.scale.setScalar(1);
    this.modelRoot.position.set(0, 0, 0);
    this.modelRoot.updateMatrixWorld(true);

    const box = new THREE.Box3().setFromObject(this.modelRoot);
    const size = new THREE.Vector3();
    box.getSize(size);
    this.baseScale = 2.55 / Math.max(size.y, 0.1);
    this.applyScale();

    this.modelRoot.updateMatrixWorld(true);
    const scaled = new THREE.Box3().setFromObject(this.modelRoot);
    const center = new THREE.Vector3();
    scaled.getCenter(center);

    this.modelRoot.position.x -= center.x;
    this.modelRoot.position.y -= scaled.min.y + 1.22;
    this.modelRoot.position.z -= center.z;
  }

  applyScale() {
    if (this.modelRoot) this.modelRoot.scale.setScalar(this.baseScale * this.ownerScale);
  }

  setScale(percent) {
    this.ownerScale = clamp(Number(percent || 100) / 100, 0.55, 1.8);
    this.applyScale();
  }

  setMovement(level) {
    this.movement = level === "subtle" ? 0.55 : level === "expressive" ? 1.45 : 1;
  }

  setState(next) {
    this.state = STATES.has(next) ? next : "idle";
  }

  setSpeechLevel(level) {
    this.speechLevel = clamp(Number(level || 0), 0, 1);
  }

  resetBonePositions() {
    for (const [name, base] of this.basePos.entries()) {
      const bone = this.bones.get(name);
      if (bone) bone.position.copy(base);
    }
  }

  pose(name, x = 0, y = 0, z = 0) {
    const bone = this.bones.get(name);
    const base = this.baseRot.get(name);
    if (!bone || !base) return;
    bone.quaternion.copy(base);
    const offset = new THREE.Quaternion().setFromEuler(
      new THREE.Euler(
        x * this.movement,
        y * this.movement,
        z * this.movement,
        "XYZ",
      ),
    );
    bone.quaternion.multiply(offset);
  }

  animateBody(t) {
    if (!this.modelRoot) return;
    this.resetBonePositions();

    const breathe = Math.sin(t * 1.55) * 0.018;
    const sway = Math.sin(t * 0.72) * 0.024;
    const gesture = Math.sin(t * 4.5);
    const walk = Math.sin(t * 6.0);

    this.pose("spine", breathe, 0, sway * 0.18);
    this.pose("chest", breathe * 0.8, sway * 0.15, -sway * 0.22);
    this.pose("head", -this.lookY * 0.025, this.lookX * 0.035 + sway * 0.18, sway * 0.08);

    if (this.state === "attentive" || this.state === "listening") {
      this.pose("head", -0.035, 0.02 + sway * 0.15, 0.035);
      this.pose("leftUpperArm", -0.08, 0.01, -0.10);
      this.pose("rightUpperArm", -0.08, -0.01, 0.10);
    } else if (this.state === "thinking") {
      this.pose("head", 0.055, -0.09, -0.02);
      this.pose("rightUpperArm", -0.42, 0.11, 0.32);
      this.pose("rightLowerArm", -0.56, 0.02, 0.08);
      this.pose("leftUpperArm", -0.11, 0, -0.12);
    } else if (this.state === "speaking") {
      const beat = 0.16 + gesture * 0.07;
      this.pose("rightUpperArm", -0.22, 0.05, 0.24 + beat);
      this.pose("rightLowerArm", -0.22 - beat * 0.7, 0, 0.05);
      this.pose("leftUpperArm", -0.14, -0.03, -0.17 - beat * 0.35);
      this.pose("leftLowerArm", -0.12, 0, -0.03);
      this.pose("head", gesture * 0.006, sway * 0.15, 0);
    } else if (this.state === "greeting") {
      this.pose("rightUpperArm", -0.62, 0.08, 0.82);
      this.pose("rightLowerArm", -0.44, 0, Math.sin(t * 8) * 0.24);
      this.pose("head", -0.02, 0.02, 0.025);
    } else if (this.state === "interrupted") {
      this.pose("head", -0.07, 0.08, 0);
      this.pose("leftUpperArm", -0.10, 0, -0.13);
      this.pose("rightUpperArm", -0.10, 0, 0.13);
    } else if (this.state === "urgent") {
      this.pose("head", -0.04, 0, 0);
      this.pose("leftUpperArm", -0.24, 0, -0.18);
      this.pose("rightUpperArm", -0.24, 0, 0.18);
    } else if (this.state === "walking") {
      this.pose("leftUpperLeg", walk * 0.38, 0, 0);
      this.pose("rightUpperLeg", -walk * 0.38, 0, 0);
      this.pose("leftLowerLeg", Math.max(0, -walk) * 0.44, 0, 0);
      this.pose("rightLowerLeg", Math.max(0, walk) * 0.44, 0, 0);
      this.pose("leftUpperArm", -walk * 0.22, 0, -0.06);
      this.pose("rightUpperArm", walk * 0.22, 0, 0.06);
    }

    const hips = this.bones.get("hips");
    const hipsBase = this.basePos.get("hips");
    if (hips && hipsBase) {
      hips.position.copy(hipsBase);
      hips.position.y += breathe * 0.18;
      if (this.state === "walking") hips.position.y += Math.abs(walk) * 0.02;
    }
  }

  setMorphByNames(names, value) {
    for (const mesh of this.morphMeshes) {
      for (const name of names) {
        const index = mesh.morphTargetDictionary?.[name];
        if (typeof index === "number" && mesh.morphTargetInfluences) {
          mesh.morphTargetInfluences[index] = value;
        }
      }
    }
  }

  animateFace(t) {
    const cycle = t % 4.8;
    let blink = 0;
    if (cycle > 4.48 && cycle < 4.66) {
      const p = (cycle - 4.48) / 0.18;
      blink = p < 0.5 ? p * 2 : (1 - p) * 2;
    }

    if (this.vrm?.expressionManager) {
      try { this.vrm.expressionManager.setValue("blink", blink); } catch {}
      const mouth = this.state === "speaking"
        ? clamp(this.speechLevel * 1.55, 0.035, 0.95)
        : 0;
      try { this.vrm.expressionManager.setValue("aa", mouth); } catch {}
      try {
        this.vrm.expressionManager.setValue(
          "happy",
          this.state === "greeting" ? 0.22 : this.state === "speaking" ? 0.055 : 0,
        );
      } catch {}
    }

    this.setMorphByNames(["eyeBlinkLeft", "EyeBlinkLeft"], blink);
    this.setMorphByNames(["eyeBlinkRight", "EyeBlinkRight"], blink);

    const mouth = this.state === "speaking"
      ? clamp(this.speechLevel * 1.35, 0, 1)
      : 0;
    this.setMorphByNames(["A", "mouthOpen", "jawOpen"], mouth);
  }

  resize() {
    const width = Math.max(1, this.canvas.clientWidth || 430);
    const height = Math.max(1, this.canvas.clientHeight || 800);
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
  }

  animate() {
    requestAnimationFrame(this.animate);
    const dt = Math.min(this.clock.getDelta(), 0.05);
    const t = performance.now() / 1000;
    this.animateBody(t);
    this.animateFace(t);
    if (this.vrm) this.vrm.update(dt);
    this.renderer.render(this.scene, this.camera);
  }

  dispose(root) {
    root.traverse((node) => {
      node.geometry?.dispose?.();
      const materials = Array.isArray(node.material) ? node.material : [node.material];
      for (const material of materials) {
        if (!material) continue;
        for (const value of Object.values(material)) {
          if (value?.isTexture) value.dispose?.();
        }
        material.dispose?.();
      }
    });
  }
}

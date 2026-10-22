import { expressionWeights } from "./expression-cues.mjs";
import { cameraDistanceForBounds } from "./avatar-framing.mjs";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";
import robotExpressiveUrl from "./assets/RobotExpressive.glb?url";
import godotRobotUrl from "./assets/GodotRobot.glb?url";
import femaleCC0Url from "./assets/avatars/CC0_HairSample_Female.vrm?url";
import maleCC0Url from "./assets/avatars/CC0_HairSample_Male.vrm?url";

const STATES = new Set([
  "idle", "attentive", "listening", "thinking", "speaking",
  "greeting", "interrupted", "walking", "urgent",
]);

const THEMES = {
  blue: {
    shell: 0xf5f7fb,
    shell2: 0xd9e2ef,
    accent: 0x2d8cff,
    accent2: 0x59c9ff,
    face: 0x07111d,
    glow: 0x66d8ff,
    joint: 0x26384d,
  },
  executive: {
    shell: 0x26303d,
    shell2: 0xaeb9c7,
    accent: 0x6d8cff,
    accent2: 0x9ab0ff,
    face: 0x03070d,
    glow: 0x8fb4ff,
    joint: 0x111923,
  },
  night: {
    shell: 0x101b2a,
    shell2: 0x25384f,
    accent: 0x00a9c7,
    accent2: 0x57e7ff,
    face: 0x02060b,
    glow: 0x4cecff,
    joint: 0x0b121c,
  },
};

const REST_POSE = Object.freeze({
  leftShoulder: [0.0, 0.0, 0.05],
  rightShoulder: [0.0, 0.0, -0.05],
  leftUpperArm: [0.06, 0.0, 1.10],
  rightUpperArm: [0.06, 0.0, -1.10],
  leftLowerArm: [0.10, 0.0, -0.10],
  rightLowerArm: [0.10, 0.0, 0.10],
  leftHand: [0.0, 0.0, -0.03],
  rightHand: [0.0, 0.0, 0.03],
});

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function decodeBase64(value) {
  const raw = atob(value);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
  return bytes.buffer;
}

function mat(color, metalness = 0.18, roughness = 0.34) {
  return new THREE.MeshPhysicalMaterial({
    color,
    metalness,
    roughness,
    clearcoat: 0.72,
    clearcoatRoughness: 0.16,
  });
}

function emissiveMat(color) {
  return new THREE.MeshStandardMaterial({
    color,
    emissive: color,
    emissiveIntensity: 1.65,
    metalness: 0.08,
    roughness: 0.28,
  });
}

function mesh(geometry, material, name) {
  const value = new THREE.Mesh(geometry, material);
  value.name = name;
  value.castShadow = false;
  value.receiveShadow = false;
  return value;
}

export class HumanAvatarRuntime {
  constructor(canvas, statusElement) {
    this.canvas = canvas;
    this.statusElement = statusElement;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(26, 1, 0.01, 100);
    this.camera.position.set(0, 1.15, 5.0);
    this.camera.lookAt(0, 0.75, 0);

    this.renderer = new THREE.WebGLRenderer({
      canvas,
      alpha: true,
      antialias: true,
      powerPreference: "high-performance",
    });
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.0;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x152335, 1.55));
    const key = new THREE.DirectionalLight(0xffffff, 2.0);
    key.position.set(3.0, 4.6, 4.4);
    this.scene.add(key);
    const fill = new THREE.DirectionalLight(0x9bc7ff, 1.0);
    fill.position.set(-3.0, 2.4, 2.5);
    this.scene.add(fill);
    const rim = new THREE.DirectionalLight(0x63d8ff, 0.8);
    rim.position.set(0, 3.0, -4.0);
    this.scene.add(rim);

    this.clock = new THREE.Clock();
    this.modelRoot = null;
    this.vrm = null;
    this.robot = null;
    this.expressive = false;
    this.mixer = null;
    this.actions = new Map();
    this.activeAction = null;
    this.expressiveReturnTimer = null;
    this.expressiveFace = null;
    this.currentKey = "";
    this.presentationMode = "desktop";
    this.baseScale = 1;
    this.ownerScale = 1;
    this.movement = 1;
    this.state = "idle";
    this.posture = "standing";
    this.postureAmount = 0;
    this.speechLevel = 0;
    this.lookX = 0;
    this.lookY = 0;
    this.bones = new Map();
    this.baseRot = new Map();
    this.basePos = new Map();
    this.morphMeshes = [];
    this.lastDiagnostics = {
      loaded: false,
      skinnedMeshes: 0,
      materials: 0,
      texturedMaterials: 0,
      bones: 0,
      vrm: false,
      procedural: false,
      parts: 0,
    };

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

  clearModel() {
    if (this.modelRoot) {
      this.scene.remove(this.modelRoot);
      this.dispose(this.modelRoot);
    }
    this.modelRoot = null;
    this.robot = null;
    this.expressive = false;
    if (this.expressiveReturnTimer) clearTimeout(this.expressiveReturnTimer);
    this.expressiveReturnTimer = null;
    if (this.mixer) {
      try { this.mixer.stopAllAction(); } catch {}
    }
    this.mixer = null;
    this.actions.clear();
    this.activeAction = null;
    this.expressiveFace = null;
    this.vrm = null;
    this.bones.clear();
    this.baseRot.clear();
    this.basePos.clear();
    this.morphMeshes = [];
  }

  createRobotArm(side, theme) {
    const sign = side === "left" ? 1 : -1;
    const shoulder = new THREE.Group();
    shoulder.name = `${side}Shoulder`;

    const jointMat = mat(theme.joint, 0.58, 0.22);
    const shellMat = mat(theme.shell, 0.20, 0.24);
    const shell2Mat = mat(theme.shell2, 0.28, 0.25);
    const accentMat = mat(theme.accent, 0.48, 0.20);

    const shoulderPod = mesh(
      new THREE.SphereGeometry(0.175, 28, 20),
      shell2Mat,
      `${side}ShoulderPod`,
    );
    shoulderPod.scale.set(1.0, 0.92, 0.88);
    shoulder.add(shoulderPod);

    const shoulderCore = mesh(
      new THREE.SphereGeometry(0.105, 22, 16),
      accentMat,
      `${side}ShoulderCore`,
    );
    shoulderCore.position.z = 0.085;
    shoulder.add(shoulderCore);

    const upper = mesh(
      new THREE.CapsuleGeometry(0.095, 0.28, 8, 20),
      shellMat,
      `${side}UpperArm`,
    );
    upper.position.y = -0.245;
    shoulder.add(upper);

    const elbow = mesh(
      new THREE.SphereGeometry(0.105, 22, 16),
      jointMat,
      `${side}Elbow`,
    );
    elbow.position.y = -0.46;
    shoulder.add(elbow);

    const lowerPivot = new THREE.Group();
    lowerPivot.position.y = -0.46;
    shoulder.add(lowerPivot);

    const lower = mesh(
      new THREE.CapsuleGeometry(0.083, 0.25, 8, 20),
      shellMat,
      `${side}LowerArm`,
    );
    lower.position.y = -0.205;
    lowerPivot.add(lower);

    const wristRing = mesh(
      new THREE.TorusGeometry(0.09, 0.018, 8, 24),
      accentMat,
      `${side}WristRing`,
    );
    wristRing.rotation.x = Math.PI / 2;
    wristRing.position.y = -0.39;
    lowerPivot.add(wristRing);

    const hand = mesh(
      new THREE.SphereGeometry(0.115, 22, 16),
      shell2Mat,
      `${side}Hand`,
    );
    hand.scale.set(0.90, 1.0, 0.78);
    hand.position.y = -0.47;
    lowerPivot.add(hand);

    shoulder.position.x = sign * 0.56;
    shoulder.position.y = 0.99;
    return { shoulder, lowerPivot };
  }

  createRobotLeg(side, theme) {
    const sign = side === "left" ? 1 : -1;
    const hip = new THREE.Group();
    hip.name = `${side}Hip`;
    hip.position.x = sign * 0.215;
    hip.position.y = 0.20;

    const shellMat = mat(theme.shell2, 0.26, 0.25);
    const accentMat = mat(theme.accent, 0.46, 0.20);
    const jointMat = mat(theme.joint, 0.56, 0.22);

    const hipPod = mesh(
      new THREE.SphereGeometry(0.13, 22, 16),
      accentMat,
      `${side}HipPod`,
    );
    hip.add(hipPod);

    const thigh = mesh(
      new THREE.CapsuleGeometry(0.112, 0.27, 8, 20),
      shellMat,
      `${side}Thigh`,
    );
    thigh.position.y = -0.225;
    hip.add(thigh);

    const knee = mesh(
      new THREE.SphereGeometry(0.112, 22, 16),
      accentMat,
      `${side}Knee`,
    );
    knee.position.y = -0.43;
    hip.add(knee);

    const lowerPivot = new THREE.Group();
    lowerPivot.position.y = -0.43;
    hip.add(lowerPivot);

    const shin = mesh(
      new THREE.CapsuleGeometry(0.102, 0.24, 8, 20),
      shellMat,
      `${side}Shin`,
    );
    shin.position.y = -0.20;
    lowerPivot.add(shin);

    const ankle = mesh(
      new THREE.SphereGeometry(0.084, 18, 14),
      jointMat,
      `${side}Ankle`,
    );
    ankle.position.y = -0.37;
    lowerPivot.add(ankle);

    const foot = mesh(
      new THREE.SphereGeometry(0.145, 22, 16),
      shellMat,
      `${side}Foot`,
    );
    foot.scale.set(1.0, 0.56, 1.38);
    foot.position.set(0, -0.44, 0.055);
    lowerPivot.add(foot);

    return { hip, lowerPivot };
  }

  createChestBadge(theme) {
    const canvas = document.createElement("canvas");
    canvas.width = 256;
    canvas.height = 128;
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "rgba(8,16,27,.92)";
    ctx.beginPath();
    ctx.roundRect(12, 12, 232, 104, 28);
    ctx.fill();
    ctx.font = "800 58px Segoe UI, Arial";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = `#${theme.glow.toString(16).padStart(6, "0")}`;
    ctx.fillText("AK", 128, 66);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    const material = new THREE.MeshBasicMaterial({ map: texture, transparent: true });
    const badge = mesh(new THREE.PlaneGeometry(0.50, 0.25), material, "AKBadge");
    badge.position.set(0, 0.86, 0.445);
    return badge;
  }

  expressiveColors(themeName = "blue") {
    const theme = THEMES[themeName] || THEMES.blue;
    return {
      shell: new THREE.Color(theme.shell),
      shell2: new THREE.Color(theme.shell2),
      accent: new THREE.Color(theme.accent),
      face: new THREE.Color(theme.face),
      glow: new THREE.Color(theme.glow),
    };
  }

  applyExpressiveTheme(root, themeName = "blue") {
    const colors = this.expressiveColors(themeName);
    root.traverse((node) => {
      if (!node.isMesh && !node.isSkinnedMesh) return;
      node.castShadow = false;
      node.receiveShadow = false;

      const source = Array.isArray(node.material) ? node.material : [node.material];
      const mapped = source.map((material) => {
        if (!material) return material;
        const next = material.clone();

        if (next.map) {
          next.map.colorSpace = THREE.SRGBColorSpace;
          next.map.needsUpdate = true;
        }

        if (next.color) {
          const hsl = {};
          next.color.getHSL(hsl);
          const name = String(material.name || node.name || "").toLowerCase();

          if (
            name.includes("eye") ||
            name.includes("face") ||
            name.includes("black") ||
            hsl.l < 0.18
          ) {
            next.color.copy(colors.face);
          } else if (
            name.includes("yellow") ||
            name.includes("orange") ||
            hsl.s > 0.48
          ) {
            next.color.copy(colors.accent);
          } else if (hsl.l > 0.64) {
            next.color.copy(colors.shell);
          } else {
            next.color.copy(colors.shell2);
          }
        }

        if ("metalness" in next) next.metalness = Math.max(0.18, Number(next.metalness || 0));
        if ("roughness" in next) next.roughness = Math.min(0.48, Math.max(0.22, Number(next.roughness || 0.36)));
        next.needsUpdate = true;
        return next;
      });

      node.material = Array.isArray(node.material) ? mapped : mapped[0];
    });
  }

  semanticActionName(semantic) {
    const candidates = {
      idle: ["idle", "iddle", "default", "stand"],
      walk: ["walking", "walk", "move"],
      run: ["running", "run"],
      sit: ["sitting", "sit", "crouch", "duck"],
      stand: ["standing", "stand", "idle"],
      wave: ["wave", "hello", "greet"],
    }[semantic] || [semantic];

    const names = [...this.actions.keys()];
    for (const wanted of candidates) {
      const exact = names.find((name) => String(name).toLowerCase() === wanted);
      if (exact) return exact;
    }
    for (const wanted of candidates) {
      const partial = names.find((name) =>
        String(name).toLowerCase().includes(wanted)
      );
      if (partial) return partial;
    }
    return names[0] || "";
  }

  playSemanticAction(
    semantic,
    { once = false, returnSemantic = "idle", fade = 0.18 } = {},
  ) {
    const name = this.semanticActionName(semantic);
    if (!name) return false;
    const returnTo = this.semanticActionName(returnSemantic) || name;
    return this.playExpressiveAction(name, { once, returnTo, fade });
  }

  playExpressiveAction(name, { once = false, returnTo = "Idle", fade = 0.18 } = {}) {
    if (!this.expressive || !this.mixer) return false;
    const next = this.actions.get(name);
    if (!next) return false;

    if (this.expressiveReturnTimer) clearTimeout(this.expressiveReturnTimer);
    this.expressiveReturnTimer = null;

    const previous = this.activeAction;
    if (previous && previous !== next) {
      try { previous.fadeOut(fade); } catch {}
    }

    try {
      next.reset();
      next.enabled = true;
      next.setEffectiveWeight(1);
      next.setEffectiveTimeScale(1);
      next.clampWhenFinished = once;
      next.setLoop(once ? THREE.LoopOnce : THREE.LoopRepeat, once ? 1 : Infinity);
      next.fadeIn(fade);
      next.play();
      this.activeAction = next;
    } catch {
      return false;
    }

    if (once) {
      const ms = Math.max(500, Math.round((next.getClip()?.duration || 1.2) * 1000));
      this.expressiveReturnTimer = setTimeout(() => {
        const fallback =
          this.posture === "sitting"
            ? (this.semanticActionName("sit") || returnTo)
            : (returnTo || this.semanticActionName("idle"));
        if (fallback) {
          this.playExpressiveAction(fallback, { once: false, fade: 0.20 });
        }
      }, ms + 100);
    }

    return true;
  }

  async loadGenericAnimatedRobot(
    url,
    assetKey,
    themeName = "blue",
    label = "AK Nova",
  ) {
    const key = `rigged:${assetKey}:${themeName}`;
    if (this.currentKey === key) return;

    this.status(`Loading ${label}…`);
    const loader = new GLTFLoader();
    const gltf = await loader.loadAsync(url);
    const root = gltf.scene;
    if (!root) throw new Error("Rigged robot asset contains no renderable scene.");

    this.clearModel();
    this.expressive = true;
    this.modelRoot = root;
    root.name = `AKRiggedRobot:${assetKey}`;
    this.applyExpressiveTheme(root, themeName);
    this.scene.add(root);

    let skinnedMeshes = 0;
    let materials = 0;
    let texturedMaterials = 0;

    root.traverse((node) => {
      if (node.isSkinnedMesh) skinnedMeshes += 1;
      if (!node.isMesh && !node.isSkinnedMesh) return;
      const list = Array.isArray(node.material) ? node.material : [node.material];
      for (const material of list) {
        if (!material) continue;
        materials += 1;
        if (material.map) texturedMaterials += 1;
      }
    });

    this.mixer = new THREE.AnimationMixer(root);
    this.actions.clear();
    for (const clip of gltf.animations || []) {
      this.actions.set(clip.name, this.mixer.clipAction(clip));
    }

    if (!this.actions.size) {
      throw new Error("Rigged robot asset contains no animation clips.");
    }

    this.fitModel();
    this.currentKey = key;
    this.posture = "standing";
    this.playSemanticAction("idle", { fade: 0 });

    this.lastDiagnostics = {
      loaded: true,
      skinnedMeshes,
      materials,
      texturedMaterials,
      bones: 0,
      vrm: false,
      procedural: false,
      expressive: true,
      animations: this.actions.size,
      parts: 0,
      assetKey,
    };
    this.status("", "ready");
  }

  async loadRobotAsset(assetKey = "expressive", themeName = "blue", label = "AK Nova") {
    if (assetKey === "godot") {
      return this.loadGenericAnimatedRobot(
        godotRobotUrl,
        "godot",
        themeName,
        label,
      );
    }
    return this.loadProceduralRobot(themeName, label);
  }

  async loadProceduralRobot(themeName = "blue", label = "AK Expressive") {
    const key = `expressive:${themeName}`;
    if (this.currentKey === key) return;

    this.status(`Loading ${label}…`);
    const loader = new GLTFLoader();
    const gltf = await loader.loadAsync(robotExpressiveUrl);
    const root = gltf.scene;
    if (!root) throw new Error("Rigged robot asset contains no renderable scene.");

    this.clearModel();
    this.expressive = true;
    this.modelRoot = root;
    root.name = "AKRiggedExpressiveRobot";
    this.applyExpressiveTheme(root, themeName);
    this.scene.add(root);

    let skinnedMeshes = 0;
    let materials = 0;
    let texturedMaterials = 0;

    root.traverse((node) => {
      if (node.isSkinnedMesh) skinnedMeshes += 1;
      if (!node.isMesh && !node.isSkinnedMesh) return;

      const list = Array.isArray(node.material) ? node.material : [node.material];
      for (const material of list) {
        if (!material) continue;
        materials += 1;
        if (material.map) texturedMaterials += 1;
      }

      if (node.name === "Head_4" && node.morphTargetInfluences) {
        this.expressiveFace = node;
      }
    });

    this.mixer = new THREE.AnimationMixer(root);
    this.actions.clear();

    for (const clip of gltf.animations || []) {
      const action = this.mixer.clipAction(clip);
      this.actions.set(clip.name, action);
    }

    const required = ["Idle", "Walking", "Sitting", "Standing", "Wave"];
    for (const name of required) {
      if (!this.actions.has(name)) {
        throw new Error(`Rigged robot is missing required animation: ${name}`);
      }
    }

    this.fitModel();
    this.currentKey = key;
    this.posture = "standing";
    this.playSemanticAction("idle", { once: false, fade: 0 });

    this.lastDiagnostics = {
      loaded: true,
      skinnedMeshes,
      materials,
      texturedMaterials,
      bones: 0,
      vrm: false,
      procedural: false,
      expressive: true,
      animations: this.actions.size,
      parts: 0,
    };

    this.status("", "ready");
  }

  async loadUrl(url, key, label) {
    if (!url || this.currentKey === key) return;
    this.status(`Loading ${label || "avatar"}…`);
    const response = await fetch(url);
    if (!response.ok) throw new Error(`Avatar asset failed to load (${response.status}).`);
    await this.loadBuffer(await response.arrayBuffer(), key, label);
  }

  async loadBundledHuman(presentation = "female") {
    const gender = presentation === "male" ? "male" : "female";
    const url = gender === "male" ? maleCC0Url : femaleCC0Url;
    const key = `cc0-vroid-hair-sample:${gender}`;
    if (this.currentKey === key) return;
    this.status(`Loading licensed ${gender} VRM avatar…`);
    const response = await fetch(url);
    if (!response.ok) throw new Error("Bundled CC0 avatar could not be loaded.");
    await this.loadBuffer(await response.arrayBuffer(), key, `VRoid CC0 ${gender} preset`);
    const diagnostics = this.diagnostics();
    if (diagnostics.loaded !== true || diagnostics.inView !== true ||
        diagnostics.bones < 10 || diagnostics.texturedMaterials < 1) {
      this.clearModel();
      throw new Error(`CC0 human avatar failed skeleton, texture or visibility validation: ${JSON.stringify(diagnostics)}`);
    }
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
    const gltf = await new Promise((resolve, reject) => loader.parse(buffer, "", resolve, reject));
    const vrm = gltf.userData?.vrm ?? null;
    const root = vrm?.scene ?? gltf.scene;
    if (!root) throw new Error("Avatar contains no renderable 3D scene.");

    this.clearModel();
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

    let skinnedMeshes = 0;
    let materials = 0;
    let texturedMaterials = 0;
    root.traverse((node) => {
      if (node.isSkinnedMesh) {
        // Bind-pose bounds can hide animated sleeves/hands in separate skinned meshes.
        node.frustumCulled = false;
        if (node.skeleton?.bones?.length > 8) skinnedMeshes += 1;
      }
      if (!node.isMesh && !node.isSkinnedMesh) return;
      const list = Array.isArray(node.material) ? node.material : [node.material];
      for (const material of list) {
        if (!material) continue;
        materials += 1;
        // Keep authored face culling, including VRM outline materials.
        // Forcing both sides can expose coincident interior/outline surfaces.
        if (material.map) {
          material.map.colorSpace = THREE.SRGBColorSpace;
          material.map.needsUpdate = true;
          texturedMaterials += 1;
        }
        material.needsUpdate = true;
      }
    });

    this.lastDiagnostics = {
      loaded: true, skinnedMeshes, materials, texturedMaterials,
      bones: this.bones.size, vrm: Boolean(vrm), procedural: false, parts: 0,
    };
    if (skinnedMeshes < 1 || this.bones.size < 10) throw new Error("Avatar loaded without a usable humanoid skeleton.");
    if (!vrm) this.status(`${label} loaded. VRM is recommended for face/lip expressions.`, "warning");
    else this.status("", "ready");
  }

  captureRig() {
    this.bones.clear();
    this.baseRot.clear();
    this.basePos.clear();
    this.morphMeshes = [];
    const names = [
      "hips", "spine", "chest", "upperChest", "neck", "head",
      "leftShoulder", "rightShoulder", "leftUpperArm", "rightUpperArm",
      "leftLowerArm", "rightLowerArm", "leftHand", "rightHand",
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
        spine: ["spine", "spine0"],
        chest: ["spine1", "chest"],
        upperChest: ["spine2", "upperchest"],
        neck: ["neck"],
        head: ["head"],
        leftShoulder: ["leftshoulder", "shoulder_l", "lshoulder"],
        rightShoulder: ["rightshoulder", "shoulder_r", "rshoulder"],
        leftUpperArm: ["leftarm", "leftupperarm", "upperarm_l", "lupperarm"],
        rightUpperArm: ["rightarm", "rightupperarm", "upperarm_r", "rupperarm"],
        leftLowerArm: ["leftforearm", "leftlowerarm", "lowerarm_l", "lforearm"],
        rightLowerArm: ["rightforearm", "rightlowerarm", "lowerarm_r", "rforearm"],
        leftHand: ["lefthand", "hand_l", "lhand"],
        rightHand: ["righthand", "hand_r", "rhand"],
        leftUpperLeg: ["leftupleg", "leftupperleg", "thigh_l", "lthigh"],
        rightUpperLeg: ["rightupleg", "rightupperleg", "thigh_r", "rthigh"],
        leftLowerLeg: ["leftleg", "leftlowerleg", "calf_l", "lcalf"],
        rightLowerLeg: ["rightleg", "rightlowerleg", "calf_r", "rcalf"],
        leftFoot: ["leftfoot", "foot_l", "lfoot"],
        rightFoot: ["rightfoot", "foot_r", "rfoot"],
      };

      const bonesByName = [];
      this.modelRoot?.traverse((node) => {
        if (node.isBone) {
          const normalized = String(node.name || "")
            .toLowerCase()
            .replace(/[^a-z0-9]/g, "");
          bonesByName.push([normalized, node]);
        }
      });

      for (const [canonical, wanted] of Object.entries(aliases)) {
        const match = bonesByName.find(([normalized]) =>
          wanted.some((alias) => {
            const clean = alias.replace(/[^a-z0-9]/g, "");
            return normalized === clean || normalized.endsWith(clean);
          })
        );
        if (match) this.registerBone(canonical, match[1]);
      }
    }

    this.modelRoot?.traverse((node) => {
      if (node.isMesh && node.morphTargetDictionary && node.morphTargetInfluences) this.morphMeshes.push(node);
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
  }

  applyScale() {
    if (!this.modelRoot) return;
    const scale = this.baseScale * this.ownerScale;
    this.modelRoot.scale.setScalar(scale);

    if (this.robot) {
      this.modelRoot.position.set(0, 0.12, 0);
      return;
    }

    // Rigged GLB/VRM assets arrive with different origins. Centering by the
    // scaled world bounds keeps both dashboard preview and floating companion
    // inside the same camera frustum instead of pushing the model below view.
    this.modelRoot.position.set(0, 0, 0);
    this.modelRoot.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(this.modelRoot);
    const center = new THREE.Vector3();
    box.getCenter(center);
    const targetY = this.presentationMode === "dashboard" ? 0.78 : 0.72;
    this.modelRoot.position.set(-center.x, targetY - center.y, -center.z);
    this.modelRoot.updateMatrixWorld(true);
    if (this.expressive) this.modelRoot.userData.akGroundY = this.modelRoot.position.y;
    const framed = new THREE.Box3().setFromObject(this.modelRoot);
    const extent = framed.getSize(new THREE.Vector3());
    const distance = cameraDistanceForBounds(extent.x, extent.y, extent.z, this.camera.fov, this.camera.aspect);
    this.camera.position.set(0, targetY, distance);
    this.camera.lookAt(0, targetY, 0);
    this.camera.updateMatrixWorld(true);
  }

  setPresentationMode(mode) {
    this.presentationMode = mode === "dashboard" ? "dashboard" : "desktop";
    this.applyScale();
  }

  setScale(percent) {
    this.ownerScale = clamp(Number(percent || 100) / 100, 0.20, 1.8);
    this.applyScale();
  }

  setMovement(level) {
    this.movement = level === "subtle" ? 0.55 : level === "expressive" ? 1.45 : 1;
  }

  setConversationTone(next) {
    this.conversationTone=["celebrate","concern","calm"].includes(next)?next:"neutral";
  }

  setState(next) {
    this.state = STATES.has(next) ? next : "idle";
    if(!["speaking","greeting"].includes(this.state))this.conversationTone="neutral";

    if (this.expressive) {
      if (this.state === "walking") {
        this.playSemanticAction("walk");
      } else if (this.state === "greeting") {
        this.playSemanticAction("wave", { once: true, returnSemantic: "idle" });
      } else if (this.state === "urgent") {
        this.playSemanticAction("run");
      } else if (this.posture === "sitting") {
        this.playSemanticAction("sit");
      } else {
        this.playSemanticAction("idle");
      }
    }
  }

  setPosture(next) {
    this.posture = next === "sitting" ? "sitting" : "standing";

    if (this.expressive) {
      if (this.posture === "sitting") {
        this.playSemanticAction("sit");
      } else {
        this.playSemanticAction("stand", {
          once: true,
          returnSemantic: this.state === "walking" ? "walk" : "idle",
        });
      }
    }
  }

  setSpeechLevel(level) {
    this.speechLevel = clamp(Number(level || 0), 0, 1);
  }

  setSpeechViseme(weights) {
    const names = ["aa", "ih", "ou", "ee", "oh"];
    this.speechViseme = weights && typeof weights === "object"
      ? Object.fromEntries(names.map((name) => {
        const value = Number(weights[name] || 0);
        return [name, Number.isFinite(value) ? clamp(value, 0, 1) : 0];
      })) : null;
    // Audio cues and Stop must reach the actual VRM expressions immediately.
    // A hidden/occluded desktop window may not receive an animation frame yet.
    if (this.vrm?.expressionManager) {
      for (const name of names) {
        try { this.vrm.expressionManager.setValue(name, this.speechViseme?.[name] || 0); } catch {}
      }
      this.vrm.expressionManager.update();
    }
  }

  poseQuaternion(x = 0, y = 0, z = 0) {
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(x, y, z, "XYZ"));
    return [q.x, q.y, q.z, q.w];
  }

  normalizedPoseForState(t) {
    const breathe = Math.sin(t * 1.55) * 0.018;
    const sway = Math.sin(t * 0.72) * 0.024;
    const gesture = Math.sin(t * 4.5);
    const walk = Math.sin(t * 6.0);
    const values = new Map();
    const set = (name, x = 0, y = 0, z = 0) => {
      const rest = REST_POSE[name] || [0, 0, 0];
      values.set(name, [rest[0] + x * this.movement, rest[1] + y * this.movement, rest[2] + z * this.movement]);
    };
    for (const name of Object.keys(REST_POSE)) set(name);
    set("spine", breathe, 0, sway * 0.18);
    set("chest", breathe * 0.8, sway * 0.15, -sway * 0.22);
    set("head", -this.lookY * 0.025, this.lookX * 0.035 + sway * 0.18, sway * 0.08);
    if (this.state === "idle" || this.state === "attentive" || this.state === "listening") {
      const shift = Math.sin(t * 0.65) * 0.035;
      set("leftUpperArm", 0, shift * 0.3, shift);
      set("rightUpperArm", 0, -shift * 0.3, -shift);
      set("leftLowerArm", shift * 0.5, 0, 0);
      set("rightLowerArm", -shift * 0.5, 0, 0);
      set("head", -this.lookY * 0.025 + Math.sin(t * 0.9) * 0.012, this.lookX * 0.035 + sway * 0.3, sway * 0.12);
    }
    if (this.state === "speaking") {
      const amplitude=this.conversationTone==="calm"?.55:this.conversationTone==="concern"?.65:this.conversationTone==="celebrate"?1.15:1;
      const beat = (0.12 + Math.sin(t*3.7)*0.04 + gesture*0.025)*amplitude;
      set("head",-this.lookY*.025+Math.sin(t*1.4)*.018*amplitude,this.lookX*.035+sway*.18,this.conversationTone==="concern"?.025:sway*.08);
      set("rightUpperArm", 0.06, 0.02, 0.08 + beat * 0.3);
      set("rightLowerArm", 0.18 + beat * 0.25, 0, -0.04);
    } else if (this.state === "greeting") {
      set("rightUpperArm", 0.10, 0.04, 0.50);
      set("rightLowerArm", 0.25, 0, -0.12 + Math.sin(t * 8) * 0.10);
    } else if (this.state === "walking") {
      set("leftUpperLeg", walk * 0.38, 0, 0);
      set("rightUpperLeg", -walk * 0.38, 0, 0);
      set("leftLowerLeg", Math.max(0, -walk) * 0.44, 0, 0);
      set("rightLowerLeg", Math.max(0, walk) * 0.44, 0, 0);
      set("leftUpperArm", -walk * 0.18, 0, 0.02);
      set("rightUpperArm", walk * 0.18, 0, -0.02);
    }
    const pose = {};
    for (const [name, [x, y, z]] of values.entries()) pose[name] = { rotation: this.poseQuaternion(x, y, z) };
    return pose;
  }

  animateRobot(t) {
    const r = this.robot;
    if (!r) return;

    const motion = this.movement;
    const breathe = Math.sin(t * 1.65) * 0.022 * motion;
    const sway = Math.sin(t * 0.72) * 0.032 * motion;
    const microLook = Math.sin(t * 0.31) * 0.055 * motion;
    const walk = Math.sin(t * 7.0) * motion;
    const beat = Math.sin(t * 4.4) * motion;

    const targetSit = this.posture === "sitting" ? 1 : 0;
    this.postureAmount += (targetSit - this.postureAmount) * 0.085;
    const sit = this.postureAmount;

    r.root.position.y = breathe - sit * 0.24;
    r.root.rotation.z = sway * 0.15;
    r.body.rotation.y = sway * 0.22;

    r.headPivot.rotation.set(
      -this.lookY * 0.05 + Math.sin(t * 0.43) * 0.016,
      this.lookX * 0.085 + sway * 0.22 + microLook,
      Math.sin(t * 0.55) * 0.012,
    );

    r.leftShoulder.rotation.set(-sit * 0.32, 0, 0.11 + sway * 0.27 + sit * 0.16);
    r.rightShoulder.rotation.set(-sit * 0.32, 0, -0.11 - sway * 0.27 - sit * 0.16);

    r.leftElbow.rotation.set(0, 0, 0.07 + sit * 0.42);
    r.rightElbow.rotation.set(0, 0, -0.07 - sit * 0.42);

    r.leftHip.rotation.set(-sit * 1.02, 0, 0);
    r.rightHip.rotation.set(-sit * 1.02, 0, 0);
    r.leftKnee.rotation.set(sit * 1.24, 0, 0);
    r.rightKnee.rotation.set(sit * 1.24, 0, 0);

    if (this.state === "listening" || this.state === "attentive") {
      r.headPivot.rotation.x -= 0.07;
      r.headPivot.rotation.z += 0.035;
      r.leftShoulder.rotation.z += 0.055;
      r.rightShoulder.rotation.z -= 0.055;
    } else if (this.state === "thinking") {
      r.headPivot.rotation.y -= 0.20;
      r.headPivot.rotation.z -= 0.055;
      r.rightShoulder.rotation.z = -0.45;
      r.rightShoulder.rotation.x = -0.15;
      r.rightElbow.rotation.z = -0.62;
    } else if (this.state === "speaking") {
      r.rightShoulder.rotation.z = -0.21 - beat * 0.15;
      r.rightElbow.rotation.z = -0.20 - Math.max(0, beat) * 0.30;
      r.leftShoulder.rotation.z = 0.15 + beat * 0.06;
      r.headPivot.rotation.y += beat * 0.022;
    } else if (this.state === "greeting") {
      r.rightShoulder.rotation.z = -1.08;
      r.rightShoulder.rotation.x = -0.17;
      r.rightElbow.rotation.z = -0.48 + Math.sin(t * 8) * 0.25;
      r.headPivot.rotation.z += 0.045;
    } else if (this.state === "walking" && sit < 0.2) {
      r.leftHip.rotation.x = walk * 0.44;
      r.rightHip.rotation.x = -walk * 0.44;
      r.leftKnee.rotation.x = Math.max(0, -walk) * 0.40;
      r.rightKnee.rotation.x = Math.max(0, walk) * 0.40;
      r.leftShoulder.rotation.x = -walk * 0.31;
      r.rightShoulder.rotation.x = walk * 0.31;
      r.root.position.y += Math.abs(walk) * 0.032;
    } else if (this.state === "urgent") {
      r.headPivot.rotation.x -= 0.07;
      r.leftShoulder.rotation.z = 0.29;
      r.rightShoulder.rotation.z = -0.29;
    } else if (this.state === "idle" && sit < 0.2) {
      const idleCycle = t % 11.0;
      if (idleCycle > 7.2 && idleCycle < 9.2) {
        const gesture = Math.sin((idleCycle - 7.2) * Math.PI / 2);
        r.leftShoulder.rotation.z += gesture * 0.09;
        r.headPivot.rotation.y += gesture * 0.035;
      }
    }

    const blinkCycle = t % 4.7;
    const blink =
      blinkCycle > 4.47 && blinkCycle < 4.64
        ? Math.abs(Math.sin(((blinkCycle - 4.47) / 0.17) * Math.PI))
        : 0;

    const eyeY = Math.max(0.12, 1 - blink * 0.88);
    r.eyeLeft.scale.y = eyeY * 0.58;
    r.eyeRight.scale.y = eyeY * 0.58;

    const talk =
      this.state === "speaking" || this.state === "greeting"
        ? clamp(this.speechLevel * 1.5, 0.16, 1)
        : 0.18;

    r.mouth.scale.y = talk;
    r.mouth.scale.x =
      this.state === "speaking" || this.state === "greeting"
        ? 1 + talk * 0.24
        : 1;

    r.antenna.rotation.z = Math.sin(t * 2.0) * 0.035;
  }

  animateExpressive(t) {
    if (!this.modelRoot || !this.expressive) return;

    const sway = Math.sin(t * 0.68) * 0.010 * this.movement;
    const breathe = Math.sin(t * 1.45) * 0.006 * this.movement;

    if (this.state !== "walking" && this.state !== "urgent") {
      this.modelRoot.rotation.z = sway;
      const baseY = Number(this.modelRoot.userData.akGroundY ?? this.modelRoot.position.y);
      this.modelRoot.userData.akGroundY = baseY;
      this.modelRoot.position.y = baseY + breathe;
    }

    if (
      this.expressiveFace?.morphTargetInfluences &&
      this.state === "speaking"
    ) {
      const level = clamp(this.speechLevel, 0, 1);
      const influences = this.expressiveFace.morphTargetInfluences;
      if (influences.length > 2) {
        influences[1] = level * 0.18;
        influences[2] = Math.max(influences[2] || 0, level * 0.08);
      }
    }
  }

  animateHuman(t) {
    if (!this.modelRoot || this.robot) return;
    if (this.vrm?.humanoid?.setNormalizedPose) {
      this.vrm.humanoid.setNormalizedPose(this.normalizedPoseForState(t));
    }
    const cycle = t % 4.8;
    let blink = 0;
    if (cycle > 4.48 && cycle < 4.66) {
      const p = (cycle - 4.48) / 0.18;
      blink = p < 0.5 ? p * 2 : (1 - p) * 2;
    }
    if (this.vrm?.expressionManager) {
      try { this.vrm.expressionManager.setValue("blink", blink); } catch {}
      const mouth = this.speechViseme ? Number(this.speechViseme.aa || 0) :
        this.state === "speaking" ? clamp(this.speechLevel * 1.55, 0.035, 0.95) : 0;
      try { this.vrm.expressionManager.setValue("aa", mouth); } catch {}
      // Audio-derived phonetic timing takes priority. Without a valid track,
      // preserve the explicitly approximate amplitude fallback.
      const moving = this.state === "speaking" && this.speechLevel > 0.05;
      const cadence = Math.sin(t * 13.5);
      const shape = moving ? Math.max(0, Math.min(0.42, this.speechLevel * (0.42 + cadence * 0.20))) : 0;
      for (const name of ["ih", "ou", "ee", "oh"]) {
        let value = 0;
        if (name === "ih") value = shape * Math.max(0, cadence);
        if (name === "ou") value = shape * Math.max(0, -cadence);
        if (name === "ee") value = shape * Math.max(0, Math.sin(t * 8.7)) * 0.6;
        if (name === "oh") value = shape * Math.max(0, Math.sin(t * 6.2)) * 0.6;
        if (this.speechViseme) value = Number(this.speechViseme[name] || 0);
        try { this.vrm.expressionManager.setValue(name, value); } catch {}
      }
      const approachable = this.state === "greeting" ? 0.30 :
        this.state === "attentive" ? 0.08 : this.state === "speaking" ? 0.10 : 0;
      const tone=expressionWeights(this.conversationTone);
      try { this.vrm.expressionManager.setValue("happy",this.conversationTone==="concern"?0:Math.max(approachable,tone.happy)); } catch {}
      try { this.vrm.expressionManager.setValue("sad",tone.sad); } catch {}
      try { this.vrm.expressionManager.setValue("relaxed",tone.relaxed); } catch {}
      try { this.vrm.expressionManager.setValue("surprised", this.state === "interrupted" ? 0.2 : 0); } catch {}
    }
  }

  diagnostics() {
    let inView = false;
    let fullyInView = false;
    let boundsHeight = 0;
    let boundsWidth = 0;
    if (this.modelRoot) {
      this.modelRoot.updateMatrixWorld(true);
      this.camera.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(this.modelRoot);
      const size = new THREE.Vector3();
      box.getSize(size);
      boundsHeight = Number(size.y.toFixed(4));
      boundsWidth = Number(size.x.toFixed(4));
      const matrix = new THREE.Matrix4().multiplyMatrices(
        this.camera.projectionMatrix,
        this.camera.matrixWorldInverse,
      );
      const frustum = new THREE.Frustum().setFromProjectionMatrix(matrix);
      inView = frustum.intersectsBox(box);
      fullyInView = [box.min.x, box.max.x].every(x =>
        [box.min.y, box.max.y].every(y => [box.min.z, box.max.z].every(z =>
          frustum.containsPoint(new THREE.Vector3(x, y, z)))));
    }

    let handsClearOfTorso = null;
    if (this.vrm?.humanoid) {
      const projected = name => {
        const bone = this.vrm.humanoid.getRawBoneNode(name);
        return bone ? bone.getWorldPosition(new THREE.Vector3()).project(this.camera) : null;
      };
      const chest = projected("chest") || projected("spine");
      const left = projected("leftUpperArm"), right = projected("rightUpperArm");
      const wrists = [projected("leftHand"), projected("rightHand")];
      if (chest && left && right && wrists.every(Boolean)) {
        const shoulderSpan = Math.abs(left.x - right.x);
        handsClearOfTorso = shoulderSpan > 0.001 && wrists.every(wrist =>
          Number.isFinite(wrist.x) && Number.isFinite(wrist.y) &&
          Math.abs(wrist.x) < 1 && Math.abs(wrist.y) < 1 &&
          Math.abs(wrist.x - chest.x) > shoulderSpan * 0.28);
      }
    }
    return {
      ...this.lastDiagnostics,
      handsClearOfTorso,
      state: this.state,
      phoneticMouthWeight: Number(this.vrm?.expressionManager?.getValue?.("aa") || 0),
      currentKey: this.currentKey,
      hasModelRoot: Boolean(this.modelRoot),
      expressive: this.expressive === true,
      animations: this.actions.size,
      relaxedPose: this.robot || this.expressive ? true : Boolean(this.modelRoot),
      presentationMode: this.presentationMode,
      inView,
      fullyInView,
      boundsHeight,
      boundsWidth,
    };
  }

  resize() {
    const width = Math.max(1, this.canvas.clientWidth || 430);
    const height = Math.max(1, this.canvas.clientHeight || 800);
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.applyScale();
  }

  animate() {
    requestAnimationFrame(this.animate);
    const dt = Math.min(this.clock.getDelta(), 0.05);
    const t = performance.now() / 1000;
    if (this.robot) this.animateRobot(t);
    else if (this.expressive) this.animateExpressive(t);
    else this.animateHuman(t);

    if (this.mixer) this.mixer.update(dt);
    if (this.vrm) this.vrm.update(dt);
    this.renderer.render(this.scene, this.camera);
  }

  dispose(root) {
    root.traverse((node) => {
      if (node.geometry) node.geometry.dispose?.();
      const list = Array.isArray(node.material) ? node.material : node.material ? [node.material] : [];
      for (const material of list) {
        material.map?.dispose?.();
        material.emissiveMap?.dispose?.();
        material.dispose?.();
      }
    });
  }
}




import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";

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
  leftUpperArm: [0.06, 0.0, 1.12],
  rightUpperArm: [0.06, 0.0, -1.12],
  leftLowerArm: [-0.10, 0.0, -0.10],
  rightLowerArm: [-0.10, 0.0, 0.10],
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

function mat(color, metalness = 0.18, roughness = 0.46) {
  return new THREE.MeshStandardMaterial({ color, metalness, roughness });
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

    const jointMat = mat(theme.joint, 0.45, 0.32);
    const shellMat = mat(theme.shell, 0.22, 0.38);
    const accentMat = mat(theme.accent, 0.42, 0.30);

    const shoulderBall = mesh(new THREE.SphereGeometry(0.19, 24, 18), accentMat, `${side}ShoulderBall`);
    shoulder.add(shoulderBall);

    const upper = mesh(new THREE.CapsuleGeometry(0.12, 0.40, 6, 18), shellMat, `${side}UpperArm`);
    upper.rotation.z = 0;
    upper.position.y = -0.30;
    shoulder.add(upper);

    const elbow = mesh(new THREE.SphereGeometry(0.13, 20, 14), jointMat, `${side}Elbow`);
    elbow.position.y = -0.58;
    shoulder.add(elbow);

    const lowerPivot = new THREE.Group();
    lowerPivot.position.y = -0.58;
    shoulder.add(lowerPivot);

    const lower = mesh(new THREE.CapsuleGeometry(0.105, 0.36, 6, 18), shellMat, `${side}LowerArm`);
    lower.position.y = -0.27;
    lowerPivot.add(lower);

    const hand = mesh(new THREE.SphereGeometry(0.14, 20, 14), accentMat, `${side}Hand`);
    hand.scale.set(0.82, 1.0, 0.75);
    hand.position.y = -0.53;
    lowerPivot.add(hand);

    shoulder.position.x = sign * 0.62;
    shoulder.position.y = 1.20;
    return { shoulder, lowerPivot };
  }

  createRobotLeg(side, theme) {
    const sign = side === "left" ? 1 : -1;
    const hip = new THREE.Group();
    hip.name = `${side}Hip`;
    hip.position.x = sign * 0.26;
    hip.position.y = 0.24;

    const shellMat = mat(theme.shell2, 0.28, 0.38);
    const accentMat = mat(theme.accent, 0.42, 0.30);
    const jointMat = mat(theme.joint, 0.45, 0.32);

    const thigh = mesh(new THREE.CapsuleGeometry(0.145, 0.42, 6, 18), shellMat, `${side}Thigh`);
    thigh.position.y = -0.31;
    hip.add(thigh);

    const knee = mesh(new THREE.SphereGeometry(0.14, 20, 14), accentMat, `${side}Knee`);
    knee.position.y = -0.62;
    hip.add(knee);

    const lowerPivot = new THREE.Group();
    lowerPivot.position.y = -0.62;
    hip.add(lowerPivot);

    const shin = mesh(new THREE.CapsuleGeometry(0.13, 0.36, 6, 18), shellMat, `${side}Shin`);
    shin.position.y = -0.27;
    lowerPivot.add(shin);

    const ankle = mesh(new THREE.SphereGeometry(0.105, 18, 12), jointMat, `${side}Ankle`);
    ankle.position.y = -0.50;
    lowerPivot.add(ankle);

    const foot = mesh(new THREE.SphereGeometry(0.17, 20, 14), shellMat, `${side}Foot`);
    foot.scale.set(1.0, 0.58, 1.38);
    foot.position.set(0, -0.58, 0.055);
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

  async loadProceduralRobot(themeName = "blue", label = "AK Bot") {
    const key = `robot:${themeName}`;
    if (this.currentKey === key) return;
    this.status(`Loading ${label}…`);
    this.clearModel();

    const theme = THEMES[themeName] || THEMES.blue;
    const root = new THREE.Group();
    root.name = "AKProceduralRobot";

    const shellMat = mat(theme.shell, 0.22, 0.34);
    const shell2Mat = mat(theme.shell2, 0.30, 0.34);
    const accentMat = mat(theme.accent, 0.40, 0.28);
    const faceMat = mat(theme.face, 0.10, 0.24);
    const glowMat = emissiveMat(theme.glow);
    const jointMat = mat(theme.joint, 0.52, 0.30);

    const pelvis = mesh(new THREE.SphereGeometry(0.48, 32, 22), shell2Mat, "Pelvis");
    pelvis.scale.set(1.0, 0.72, 0.78);
    pelvis.position.y = 0.34;
    root.add(pelvis);

    const body = mesh(new THREE.SphereGeometry(0.66, 36, 26), shellMat, "Body");
    body.scale.set(1.0, 1.08, 0.72);
    body.position.y = 0.89;
    root.add(body);

    const chestAccent = mesh(new THREE.SphereGeometry(0.59, 32, 22), accentMat, "ChestAccent");
    chestAccent.scale.set(0.88, 0.54, 0.70);
    chestAccent.position.set(0, 0.76, 0.19);
    root.add(chestAccent);
    root.add(this.createChestBadge(theme));

    const neck = mesh(new THREE.CylinderGeometry(0.14, 0.16, 0.20, 20), jointMat, "Neck");
    neck.position.y = 1.48;
    root.add(neck);

    const headPivot = new THREE.Group();
    headPivot.position.y = 1.82;
    root.add(headPivot);

    const head = mesh(new THREE.SphereGeometry(0.60, 40, 28), shellMat, "Head");
    head.scale.set(1.12, 0.86, 0.84);
    headPivot.add(head);

    const face = mesh(new THREE.SphereGeometry(0.52, 40, 28), faceMat, "FacePanel");
    face.scale.set(1.02, 0.69, 0.74);
    face.position.z = 0.24;
    headPivot.add(face);

    const eyeLeft = mesh(new THREE.SphereGeometry(0.074, 20, 14), glowMat, "EyeLeft");
    eyeLeft.scale.set(1.35, 0.62, 0.55);
    eyeLeft.position.set(0.20, 0.09, 0.65);
    headPivot.add(eyeLeft);
    const eyeRight = eyeLeft.clone();
    eyeRight.name = "EyeRight";
    eyeRight.position.x = -0.20;
    headPivot.add(eyeRight);

    const mouth = mesh(new THREE.CapsuleGeometry(0.027, 0.22, 4, 14), glowMat, "Mouth");
    mouth.rotation.z = Math.PI / 2;
    mouth.position.set(0, -0.15, 0.67);
    headPivot.add(mouth);

    const earLeft = mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.18, 22), accentMat, "EarLeft");
    earLeft.rotation.z = Math.PI / 2;
    earLeft.position.set(0.64, 0, 0);
    headPivot.add(earLeft);
    const earRight = earLeft.clone();
    earRight.name = "EarRight";
    earRight.position.x = -0.64;
    headPivot.add(earRight);

    const antenna = new THREE.Group();
    antenna.position.set(0.28, 0.47, 0);
    headPivot.add(antenna);
    const antennaStem = mesh(new THREE.CylinderGeometry(0.022, 0.026, 0.27, 12), jointMat, "AntennaStem");
    antennaStem.rotation.z = -0.20;
    antennaStem.position.y = 0.10;
    antenna.add(antennaStem);
    const antennaTip = mesh(new THREE.SphereGeometry(0.06, 16, 12), glowMat, "AntennaTip");
    antennaTip.position.set(0.026, 0.25, 0);
    antenna.add(antennaTip);

    const leftArm = this.createRobotArm("left", theme);
    const rightArm = this.createRobotArm("right", theme);
    root.add(leftArm.shoulder, rightArm.shoulder);

    const leftLeg = this.createRobotLeg("left", theme);
    const rightLeg = this.createRobotLeg("right", theme);
    root.add(leftLeg.hip, rightLeg.hip);

    this.modelRoot = root;
    this.robot = {
      root, body, pelvis, headPivot, eyeLeft, eyeRight, mouth, antenna,
      leftShoulder: leftArm.shoulder,
      rightShoulder: rightArm.shoulder,
      leftElbow: leftArm.lowerPivot,
      rightElbow: rightArm.lowerPivot,
      leftHip: leftLeg.hip,
      rightHip: rightLeg.hip,
      leftKnee: leftLeg.lowerPivot,
      rightKnee: rightLeg.lowerPivot,
    };
    this.scene.add(root);
    this.baseScale = 0.72;
    this.currentKey = key;
    this.applyScale();
    this.lastDiagnostics = {
      loaded: true,
      skinnedMeshes: 0,
      materials: 7,
      texturedMaterials: 1,
      bones: 0,
      vrm: false,
      procedural: true,
      parts: 22,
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
      if (node.isSkinnedMesh && node.skeleton?.bones?.length > 8) skinnedMeshes += 1;
      if (!node.isMesh && !node.isSkinnedMesh) return;
      const list = Array.isArray(node.material) ? node.material : [node.material];
      for (const material of list) {
        if (!material) continue;
        materials += 1;
        material.side = THREE.DoubleSide;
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
    this.modelRoot.position.set(0, this.robot ? 0.12 : 0, 0);
    if (!this.robot) {
      this.modelRoot.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(this.modelRoot);
      const center = new THREE.Vector3();
      box.getCenter(center);
      this.modelRoot.position.set(-center.x, -box.min.y - 1.22, -center.z);
    }
  }

  setScale(percent) {
    this.ownerScale = clamp(Number(percent || 100) / 100, 0.20, 1.8);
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
    if (this.state === "speaking") {
      const beat = 0.12 + gesture * 0.06;
      set("rightUpperArm", -0.16, 0.05, -0.18 + beat * 0.3);
      set("rightLowerArm", -0.34 - beat * 0.45, 0, -0.06);
    } else if (this.state === "greeting") {
      set("rightUpperArm", -0.24, 0.08, -0.42);
      set("rightLowerArm", -0.52, 0, -0.18 + Math.sin(t * 8) * 0.16);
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
    const breathe = Math.sin(t * 1.8) * 0.025 * motion;
    const sway = Math.sin(t * 0.8) * 0.035 * motion;
    const walk = Math.sin(t * 7.0) * motion;
    const beat = Math.sin(t * 4.4) * motion;

    r.root.position.y = breathe;
    r.root.rotation.z = sway * 0.18;
    r.body.rotation.y = sway * 0.22;
    r.headPivot.rotation.set(-this.lookY * 0.055, this.lookX * 0.09 + sway * 0.25, 0);
    r.leftShoulder.rotation.set(0, 0, 0.12 + sway * 0.35);
    r.rightShoulder.rotation.set(0, 0, -0.12 - sway * 0.35);
    r.leftElbow.rotation.set(0, 0, 0.08);
    r.rightElbow.rotation.set(0, 0, -0.08);
    r.leftHip.rotation.set(0, 0, 0);
    r.rightHip.rotation.set(0, 0, 0);
    r.leftKnee.rotation.set(0, 0, 0);
    r.rightKnee.rotation.set(0, 0, 0);

    if (this.state === "listening" || this.state === "attentive") {
      r.headPivot.rotation.x = -0.08;
      r.headPivot.rotation.z = 0.045;
      r.leftShoulder.rotation.z += 0.08;
      r.rightShoulder.rotation.z -= 0.08;
    } else if (this.state === "thinking") {
      r.headPivot.rotation.y = -0.23;
      r.headPivot.rotation.z = -0.07;
      r.rightShoulder.rotation.z = -0.52;
      r.rightShoulder.rotation.x = -0.18;
      r.rightElbow.rotation.z = -0.68;
    } else if (this.state === "speaking") {
      r.rightShoulder.rotation.z = -0.24 - beat * 0.18;
      r.rightElbow.rotation.z = -0.22 - Math.max(0, beat) * 0.34;
      r.leftShoulder.rotation.z = 0.18 + beat * 0.08;
      r.headPivot.rotation.y += beat * 0.025;
    } else if (this.state === "greeting") {
      r.rightShoulder.rotation.z = -1.18;
      r.rightShoulder.rotation.x = -0.18;
      r.rightElbow.rotation.z = -0.55 + Math.sin(t * 8) * 0.28;
      r.headPivot.rotation.z = 0.05;
    } else if (this.state === "walking") {
      r.leftHip.rotation.x = walk * 0.46;
      r.rightHip.rotation.x = -walk * 0.46;
      r.leftKnee.rotation.x = Math.max(0, -walk) * 0.42;
      r.rightKnee.rotation.x = Math.max(0, walk) * 0.42;
      r.leftShoulder.rotation.x = -walk * 0.34;
      r.rightShoulder.rotation.x = walk * 0.34;
      r.root.position.y += Math.abs(walk) * 0.035;
    } else if (this.state === "urgent") {
      r.headPivot.rotation.x = -0.08;
      r.leftShoulder.rotation.z = 0.34;
      r.rightShoulder.rotation.z = -0.34;
    }

    const blinkCycle = t % 4.6;
    const blink = blinkCycle > 4.38 && blinkCycle < 4.56
      ? Math.abs(Math.sin(((blinkCycle - 4.38) / 0.18) * Math.PI))
      : 0;
    const eyeY = Math.max(0.12, 1 - blink * 0.88);
    r.eyeLeft.scale.y = eyeY * 0.62;
    r.eyeRight.scale.y = eyeY * 0.62;
    const talk = this.state === "speaking" ? clamp(this.speechLevel * 1.5, 0.15, 1) : 0.18;
    r.mouth.scale.y = talk;
    r.mouth.scale.x = this.state === "speaking" ? 1 + talk * 0.25 : 1;
    r.antenna.rotation.z = Math.sin(t * 2.2) * 0.04;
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
      const mouth = this.state === "speaking" ? clamp(this.speechLevel * 1.55, 0.035, 0.95) : 0;
      try { this.vrm.expressionManager.setValue("aa", mouth); } catch {}
      try { this.vrm.expressionManager.setValue("happy", this.state === "greeting" ? 0.22 : 0); } catch {}
    }
  }

  diagnostics() {
    return {
      ...this.lastDiagnostics,
      state: this.state,
      currentKey: this.currentKey,
      hasModelRoot: Boolean(this.modelRoot),
      relaxedPose: this.robot ? true : Boolean(this.modelRoot),
    };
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
    if (this.robot) this.animateRobot(t);
    else this.animateHuman(t);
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

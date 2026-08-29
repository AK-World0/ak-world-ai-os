"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { ArrowUp } from "@phosphor-icons/react/ArrowUp";
import { Buildings } from "@phosphor-icons/react/Buildings";
import { CaretDown } from "@phosphor-icons/react/CaretDown";
import { ChatsCircle } from "@phosphor-icons/react/ChatsCircle";
import { CheckCircle } from "@phosphor-icons/react/CheckCircle";
import { Code } from "@phosphor-icons/react/Code";
import { FileText } from "@phosphor-icons/react/FileText";
import { Briefcase } from "@phosphor-icons/react/Briefcase";
import { List } from "@phosphor-icons/react/List";
import { MagnifyingGlass } from "@phosphor-icons/react/MagnifyingGlass";
import { Microphone } from "@phosphor-icons/react/Microphone";
import { PaintBrush } from "@phosphor-icons/react/PaintBrush";
import { PencilSimple } from "@phosphor-icons/react/PencilSimple";
import { Paperclip } from "@phosphor-icons/react/Paperclip";
import { Plus } from "@phosphor-icons/react/Plus";
import { Sparkle } from "@phosphor-icons/react/Sparkle";
import { StopCircle } from "@phosphor-icons/react/StopCircle";
import { User } from "@phosphor-icons/react/User";
import { Waveform } from "@phosphor-icons/react/Waveform";
import { X } from "@phosphor-icons/react/X";
import type { SessionResponse, WorkspaceSummary } from "../../lib/api-types";
import { AstraMessage } from "./astra-message";
import styles from "./astra-chat.module.css";

type AstraPlan = {
  code: string;
  name: string;
  description: string;
  display_price: string;
  credits_label: string;
  features: string[];
  upgrade_available: boolean;
};

type PayPalSdkConfigRead = {
  enabled: boolean;
  environment: "sandbox" | "live";
  client_id: string;
  currency: string;
  merchant_label: string;
};

type PayPalCheckoutPrepareRead = {
  plan_code: string;
  plan_name: string;
  billing_cycle: "monthly" | "annual";
  provider_plan_id: string;
  checkout_token: string;
  custom_id: string;
  price_cents: number;
  currency: string;
  environment: "sandbox" | "live";
};

type PayPalCheckoutStatusRead = {
  provider_subscription_id: string;
  subscription_status: string;
  entitlement_verified: boolean;
  plan_code: string | null;
  message: string;
};

type PayPalButtonActions = {
  subscription: {
    create: (payload: Record<string, unknown>) => Promise<string>;
  };
};

type PayPalButtonsInstance = {
  isEligible: () => boolean;
  render: (target: HTMLElement | string) => Promise<void>;
  close?: () => Promise<void>;
};

type PayPalNamespace = {
  FUNDING?: { PAYPAL?: string; CARD?: string };
  Buttons: (options: {
    fundingSource?: string;
    style?: Record<string, string | number | boolean>;
    createSubscription: (data: unknown, actions: PayPalButtonActions) => Promise<string>;
    onApprove: (data: { subscriptionID?: string }) => Promise<void> | void;
    onCancel?: () => void;
    onError?: (error: unknown) => void;
  }) => PayPalButtonsInstance;
};

declare global {
  interface Window {
    paypal?: PayPalNamespace;
  }
}

type TurnstileApi = {
  render: (container: HTMLElement, options: {
    sitekey: string;
    theme?: "auto" | "light" | "dark";
    callback: (token: string) => void;
    "expired-callback": () => void;
    "error-callback": () => void;
  }) => string;
  reset: (widgetId?: string) => void;
  remove: (widgetId: string) => void;
};

type AstraConfig = {
  product_name: string;
  guest_free_responses: number;
  registered_free_credits: number;
  credits_per_standard_response: number;
  free_daily_requests: number;
  free_full_quality_requests: number;
  free_soft_upgrade_after: number;
  free_strong_upgrade_after: number;
  free_daily_website_analyses: number;
  free_daily_file_analyses: number;
  free_daily_image_generations: number;
  google_sign_in_enabled: boolean;
  password_registration_enabled: boolean;
  google_identity_required_for_free: boolean;
  turnstile_enabled: boolean;
  turnstile_site_key: string;
  google_drive_enabled: boolean;
  google_drive_client_id: string;
  google_drive_picker_api_key: string;
  google_drive_app_id: string;
  realtime_enabled: boolean;
  realtime_model_label: string;
  realtime_voice: string;
  business_os_base_url: string;
  plans: AstraPlan[];
};

type ConversationSummary = {
  id: string;
  title: string;
  mode: string;
  status: string;
  metadata: Record<string, unknown>;
  message_count: number;
  created_at: string;
  updated_at: string;
};

type PersistedMessage = {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  execution_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
};

type TurnRead = {
  conversation: ConversationSummary;
  user_message: PersistedMessage;
  assistant_message: PersistedMessage;
  execution_id: string;
  provider_key: string;
  model_key: string;
  cost_microusd: number;
  total_tokens: number;
};

type UiMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  metadata?: Record<string, unknown>;
  truncated?: boolean;
  attachments?: AstraAttachment[];
};

type AstraWebSource = {
  title: string;
  url: string;
  source_type: string;
  checked_at?: string;
  official?: boolean;
};

type GuestTranscript = { prompt: string; answer: string };

type AstraAttachmentPolicy = {
  plan_code: string;
  max_files_per_message: number;
  image_max_bytes: number;
  document_max_bytes: number;
  ttl_minutes: number;
  allowed_content_types: string[];
};

type AstraAttachment = {
  id: string;
  original_filename: string;
  content_type: string;
  attachment_kind: "image" | "document";
  byte_size: number;
  status: string;
  expires_at: string;
  created_at: string;
};

type SpeechRecognitionEventLike = {
  resultIndex: number;
  results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>;
};

type SpeechRecognitionLike = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onend: (() => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike;

type MicrophoneAction = "dictation" | "live";
type MicrophoneNotice = {
  action: MicrophoneAction;
  title: string;
  body: string;
};

type UpgradeToast = {
  title: string;
  body: string;
  tier: "first" | "soft" | "strong" | "limit" | "power";
};

type AstraPrimaryMode = "smart" | "smart_fast" | "smart_think" | "smart_pro";
type AstraSpecialistMode =
  | "research"
  | "research_deep"
  | "coding"
  | "coding_quick_fix"
  | "coding_build"
  | "coding_debug"
  | "coding_architect"
  | "files_analyze"
  | "business";
type AstraAgentMode = AstraPrimaryMode | AstraSpecialistMode;

type AstraModeOption<T extends AstraAgentMode = AstraAgentMode> = {
  key: T;
  label: string;
  description: string;
  premium?: boolean;
};

const ASTRA_PRIMARY_MODES: AstraModeOption<AstraPrimaryMode>[] = [
  { key: "smart", label: "Astra Smart", description: "Automatically choose the right approach" },
  { key: "smart_fast", label: "Fast", description: "Quick, concise everyday answers" },
  { key: "smart_think", label: "Think", description: "Deeper reasoning when the task needs it" },
  { key: "smart_pro", label: "Pro", description: "Strongest paid-quality workflow", premium: true },
];

const ASTRA_SPECIALIST_GROUPS: Array<{ label: string; options: AstraModeOption<AstraSpecialistMode>[] }> = [
  {
    label: "Research",
    options: [
      { key: "research", label: "Research Agent", description: "Evidence-aware research · useful Free preview" },
      { key: "research_deep", label: "Deep Research", description: "Paid · verified multi-source research · Astra Pro+", premium: true },
    ],
  },
  {
    label: "Coding",
    options: [
      { key: "coding", label: "Coding Agent", description: "Complete coding help and technical work" },
      { key: "coding_quick_fix", label: "Quick Fix", description: "Focused diagnosis and repair" },
      { key: "coding_build", label: "Build", description: "Complete runnable implementation" },
      { key: "coding_debug", label: "Debug & Review", description: "Root-cause analysis and code review" },
      { key: "coding_architect", label: "Architect", description: "Complex system architecture", premium: true },
    ],
  },
  {
    label: "Files & Business",
    options: [
      { key: "files_analyze", label: "Analyze Files", description: "Route uploaded files to the right specialist" },
      { key: "business", label: "Business Agent", description: "Operations, growth and decisions" },
    ],
  },
];

type GeneratedAsset = {
  id: string;
  filename: string;
  content_type: string;
  asset_kind?: string;
  width?: number;
  height?: number;
  model?: string;
  file_count?: number;
  source_url?: string;
  preview_path?: string;
  download_path?: string;
  expires_at?: string;
};

class AstraRequestError extends Error {
  status: number;
  code: string | null;
  resetAt: string | null;
  usage: AstraUsage | null;

  constructor(message: string, options: {
    status: number;
    code?: string | null;
    resetAt?: string | null;
    usage?: AstraUsage | null;
  }) {
    super(message);
    this.name = "AstraRequestError";
    this.status = options.status;
    this.code = options.code ?? null;
    this.resetAt = options.resetAt ?? null;
    this.usage = options.usage ?? null;
  }
}

type AstraRunEvent = {
  code: string;
  label: string;
  category: string;
  detail?: string | null;
  at: string;
};

type AstraRunRead = {
  run_id: string;
  status: string;
  cancel_requested: boolean;
  plan_code?: string | null;
  mode: string;
  conversation_id?: string | null;
  client_turn_id?: string | null;
  events: AstraRunEvent[];
  partial_text: string;
};

type RealtimeCallRead = {
  sdp: string;
  execution_id: string;
  model: string;
  voice: string;
};

type RealtimeServerEvent = {
  type?: string;
  item_id?: string;
  response_id?: string;
  delta?: string;
  transcript?: string;
  error?: { message?: string };
};

type AstraUsage = {
  plan_code: string;
  window_started_at: string;
  reset_at: string;
  text_used: number;
  text_limit: number | null;
  text_remaining: number | null;
  text_full_quality_limit: number | null;
  text_full_quality_remaining: number | null;
  lite_active: boolean;
  website_used: number;
  website_limit: number | null;
  website_remaining: number | null;
  file_used: number;
  file_limit: number | null;
  file_remaining: number | null;
  image_used: number;
  image_limit: number | null;
  image_remaining: number | null;
};

type AstraAccount = {
  workspace: WorkspaceSummary;
  businessWorkspaces: WorkspaceSummary[];
  usage: AstraUsage | null;
};

type AstraProject = {
  id: string;
  project_key: string;
  name: string;
  description: string;
  status: string;
  priority: string;
  progress: number;
  metadata: Record<string, unknown>;
  task_count: number;
  completed_task_count: number;
  created_at: string;
  updated_at: string;
};

type ActiveAstraProject = Pick<AstraProject, "id" | "name">;

const GUEST_TRANSCRIPT_KEY = "astra-ai-guest-transcript-v1";
const GUEST_KEY = "astra-ai-guest-key-v1";
const PENDING_MESSAGE_KEY = "astra-ai-pending-message-v1";
const UPGRADE_REMINDER_SESSION_KEY = "astra-ai-upgrade-reminder-v1";
const DEVICE_ID_KEY = "astra-ai-device-id-v1";
const GOOGLE_DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file";
const GOOGLE_PICKER_MIME_TYPES = [
  "image/jpeg", "image/png", "image/webp", "application/pdf", "text/plain", "text/markdown", "text/csv", "application/json",
  "application/vnd.google-apps.document", "application/vnd.google-apps.spreadsheet", "application/vnd.google-apps.presentation", "application/vnd.google-apps.drawing",
].join(",");
const externalScriptLoads = new Map<string, Promise<void>>();

function loadExternalScript(id: string, source: string): Promise<void> {
  const existing = externalScriptLoads.get(id);
  if (existing) return existing;
  const promise = new Promise<void>((resolve, reject) => {
    const current = document.getElementById(id) as HTMLScriptElement | null;
    if (current?.dataset.loaded === "true") { resolve(); return; }
    const script = current ?? document.createElement("script");
    script.id = id;
    script.src = source;
    script.async = true;
    script.defer = true;
    script.onload = () => { script.dataset.loaded = "true"; resolve(); };
    script.onerror = () => {
      externalScriptLoads.delete(id);
      if (!current) script.remove();
      reject(new Error(id.startsWith("paypal-") ? "PayPal checkout could not load." : "External service could not load."));
    };
    if (!current) document.head.appendChild(script);
  });
  externalScriptLoads.set(id, promise);
  return promise;
}


function getDeviceId(): string {
  if (typeof window === "undefined") return "";
  const existing = window.localStorage.getItem(DEVICE_ID_KEY);
  if (existing) return existing;
  const created = crypto.randomUUID();
  window.localStorage.setItem(DEVICE_ID_KEY, created);
  return created;
}

function turnstileApi(): TurnstileApi | null {
  if (typeof window === "undefined") return null;
  return (window as typeof window & { turnstile?: TurnstileApi }).turnstile ?? null;
}

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${Math.round(value / 1024)} KB`;
  return `${(value / (1024 * 1024)).toFixed(value >= 10 * 1024 * 1024 ? 0 : 1)} MB`;
}

const uploadExtensionTypes: Record<string, string> = {
  pdf: "application/pdf", docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", zip: "application/zip",
  md: "text/markdown", markdown: "text/markdown", csv: "text/csv", json: "application/json",
  xml: "application/xml", html: "text/html", htm: "text/html", css: "text/css",
  js: "application/javascript", jsx: "text/javascript", txt: "text/plain", log: "text/plain",
  py: "text/plain", ts: "text/plain", tsx: "text/plain", yml: "text/plain", yaml: "text/plain",
  sql: "text/plain", sh: "text/plain",
};

function effectiveUploadType(file: File): string {
  const declared = file.type.split(";", 1)[0].toLowerCase();
  const aliases: Record<string, string> = {
    "text/x-python": "text/plain",
    "application/x-python-code": "text/plain",
    "application/x-sh": "text/plain",
    "text/x-shellscript": "text/plain",
    "application/x-javascript": "application/javascript",
  };
  if (aliases[declared]) return aliases[declared];
  if (declared && declared !== "application/octet-stream") return declared;
  const name = file.name.toLowerCase();
  if (["dockerfile", "makefile", "readme", ".env"].includes(name)) return "text/plain";
  const suffix = name.includes(".") ? name.slice(name.lastIndexOf(".") + 1) : "";
  return uploadExtensionTypes[suffix] ?? "application/octet-stream";
}

function recognitionConstructor(): SpeechRecognitionConstructor | null {
  if (typeof window === "undefined") return null;
  const speechWindow = window as typeof window & {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  };
  return speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition ?? null;
}

function microphoneErrorMessage(error: unknown): { title: string; body: string } {
  const name = error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") {
    return {
      title: "Microphone permission is blocked",
      body: "Allow microphone access for astraai.pro in your browser, then press Retry. Astra asks only after you click a voice control.",
    };
  }
  if (name === "NotFoundError") {
    return {
      title: "No microphone was found",
      body: "Connect or enable a microphone, then press Retry.",
    };
  }
  if (name === "NotReadableError" || name === "AbortError") {
    return {
      title: "Microphone is busy",
      body: "Close other apps using the microphone, then press Retry.",
    };
  }
  return {
    title: "Microphone could not start",
    body: "Check browser and system microphone permissions, then press Retry.",
  };
}

function localResetLabel(value: string | null): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

function quotaNotice(error: AstraRequestError, language: string): UpgradeToast {
  const reset = localResetLabel(error.resetAt);
  const isImage = error.code === "ASTRA_FREE_IMAGE_LIMIT";
  const isFile = error.code === "ASTRA_FREE_FILE_LIMIT";
  const isWebsite = error.code === "ASTRA_FREE_WEBSITE_LIMIT";
  const englishTitle = isImage
    ? "Free poster allowance used"
    : isFile
      ? "Free file analysis used"
      : isWebsite
        ? "Free website analysis used"
        : "Free chat allowance complete";
  const title = language === "roman_ur"
    ? isImage
      ? "Free poster allowance use ho chuki hai"
      : isFile
        ? "Free file analysis use ho chuki hai"
        : isWebsite
          ? "Free website analysis use ho chuki hai"
          : "Free chat allowance complete hai"
    : englishTitle;
  if (language === "roman_ur") {
    return {
      title,
      body: `${error.message}${reset ? ` Reset aapke local time ke mutabiq ${reset} par hoga.` : ""}`,
      tier: "limit",
    };
  }
  return {
    title,
    body: `${error.message}${reset ? ` Access resets at ${reset} in your local time.` : ""}`,
    tier: "limit",
  };
}

function generatedAsset(metadata?: Record<string, unknown>): GeneratedAsset | null {
  const raw = metadata?.generated_asset;
  if (!raw || typeof raw !== "object") return null;
  const value = raw as Record<string, unknown>;
  const id = typeof value.id === "string" ? value.id : "";
  if (!id) return null;
  return {
    id,
    filename: typeof value.filename === "string" ? value.filename : "astra-generated-asset",
    content_type: typeof value.content_type === "string" ? value.content_type : "application/octet-stream",
    asset_kind: typeof value.asset_kind === "string" ? value.asset_kind : undefined,
    width: typeof value.width === "number" ? value.width : undefined,
    height: typeof value.height === "number" ? value.height : undefined,
    model: typeof value.model === "string" ? value.model : undefined,
    file_count: typeof value.file_count === "number" ? value.file_count : undefined,
    source_url: typeof value.source_url === "string" ? value.source_url : undefined,
    preview_path: typeof value.preview_path === "string" ? value.preview_path : undefined,
    download_path: typeof value.download_path === "string" ? value.download_path : undefined,
    expires_at: typeof value.expires_at === "string" ? value.expires_at : undefined,
  };
}

function AstraGeneratedAsset({
  metadata,
  workspaceSlug,
}: {
  metadata?: Record<string, unknown>;
  workspaceSlug?: string;
}) {
  const asset = generatedAsset(metadata);
  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    if (!asset?.expires_at || asset.content_type.startsWith("image/")) return;
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [asset?.expires_at, asset?.content_type]);
  if (!asset || !workspaceSlug) return null;
  const base = `/api/backend/api/v1/astra/workspaces/${encodeURIComponent(workspaceSlug)}`;
  const download = `${base}/${asset.download_path ?? `generated-assets/${asset.id}?download=1`}`;
  const isImage = asset.content_type.startsWith("image/");
  if (!isImage) {
    const expiresMs = asset.expires_at ? Date.parse(asset.expires_at) : Number.NaN;
    const remainingSeconds = Number.isFinite(expiresMs) ? Math.max(0, Math.ceil((expiresMs - nowMs) / 1000)) : null;
    const expired = remainingSeconds === 0;
    const expiryLabel = remainingSeconds == null
      ? "Temporary download"
      : expired
        ? "Expired — regenerate to download again"
        : `Expires in ${Math.floor(remainingSeconds / 60)}:${String(remainingSeconds % 60).padStart(2, "0")}`;
    return (
      <figure className={`${styles.generatedAsset} ${styles.generatedFileAsset}`}>
        <div className={styles.generatedFileIcon}><FileText size={34} weight="duotone" /></div>
        <figcaption>
          <div>
            <strong>{asset.filename}</strong>
            <small>{asset.file_count ? `${asset.file_count} editable files · ` : ""}{asset.asset_kind === "source_code_zip" ? "Source project ZIP" : "Website source ZIP"} · {expiryLabel}</small>
          </div>
          {expired ? <span className={styles.generatedAssetExpired}>Expired</span> : <a href={download} download={asset.filename}>Download ZIP</a>}
        </figcaption>
      </figure>
    );
  }
  const preview = `${base}/${asset.preview_path ?? `generated-assets/${asset.id}`}`;
  return (
    <figure className={styles.generatedAsset}>
      <img
        src={preview}
        alt="Astra generated poster"
        width={asset.width ?? 1024}
        height={asset.height ?? 1024}
        loading="lazy"
      />
      <figcaption>
        <div>
          <strong>{asset.filename}</strong>
          <small>{asset.width ?? 1024} × {asset.height ?? 1024} PNG</small>
        </div>
        <a href={download} download={asset.filename}>Download PNG</a>
      </figcaption>
    </figure>
  );
}

function friendlyRequestError(error: unknown): string {
  const message = error instanceof Error ? error.message : "Astra could not finish that response.";
  if (/backend api is unavailable|backend service|failed to fetch|networkerror/i.test(message)) {
    return "The connection dropped before Astra finished. Your message is still here—try again.";
  }
  if (/timed out/i.test(message)) {
    return "That answer was interrupted before it finished. Your message is still here—try again.";
  }
  if (/provider|api key|legacy response|traceback|internal server|execution id|model key|approved ai models|governed ai/i.test(message)) {
    return "Astra hit a temporary problem before the answer finished. Your message is still here—try again.";
  }
  // Never pass arbitrary backend/infrastructure wording into the customer chat.
  return "Astra hit a temporary problem before the answer finished. Your message is still here—try again.";
}

function messageTruncated(metadata?: Record<string, unknown>): boolean {
  return metadata?.manual_continuation_required === true;
}

function responseLooksComplete(value: string): boolean {
  const text = value.trim();
  if (!text || isInternalControlText(text)) return false;
  const fences = text.match(/```/g)?.length ?? 0;
  if (fences % 2 !== 0) return false;
  return /(?:[.!?)]|```)$/.test(text);
}

function isInternalControlText(value: string): boolean {
  // Internal orchestration tokens have a structural machine-marker shape.
  // This is deliberately not a dictionary of customer phrases/languages.
  return /^\[[A-Z][A-Z0-9_:-]{2,80}\]$/.test(value.trim());
}

function normalizeRealtimeSdp(value: string): string {
  const cleaned = value.replace(/^\uFEFF/, "").replace(/\u0000/g, "").trim();
  const lines = cleaned.replace(/\r\n/g, "\n").replace(/\r/g, "\n")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  if (lines[0] !== "v=0" || !lines.some((line) => line.startsWith("m=audio"))) {
    throw new Error("Astra Live Voice received an invalid WebRTC answer.");
  }
  if (lines.some((line) => !/^[a-z]=/.test(line))) {
    throw new Error("Astra Live Voice received a malformed WebRTC answer.");
  }
  return `${lines.join("\r\n")}\r\n`;
}

function messageAttachments(metadata?: Record<string, unknown>): AstraAttachment[] {
  const raw = metadata?.attachments;
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((item) => {
    if (!item || typeof item !== "object") return [];
    const value = item as Record<string, unknown>;
    const id = typeof value.id === "string" ? value.id : "";
    const filename = typeof value.filename === "string" ? value.filename : "Attachment";
    if (!id) return [];
    return [{
      id,
      original_filename: filename,
      content_type: typeof value.content_type === "string" ? value.content_type : "application/octet-stream",
      attachment_kind: value.kind === "image" ? "image" : "document",
      byte_size: typeof value.byte_size === "number" ? value.byte_size : 0,
      status: "consumed",
      expires_at: typeof value.expires_at === "string" ? value.expires_at : "",
      created_at: "",
    }];
  });
}


function messageWebSources(metadata?: Record<string, unknown>): AstraWebSource[] {
  const raw = metadata?.web_sources;
  if (!Array.isArray(raw)) return [];
  const seen = new Set<string>();
  return raw.flatMap((item) => {
    if (!item || typeof item !== "object") return [];
    const value = item as Record<string, unknown>;
    const url = typeof value.url === "string" ? value.url.trim() : "";
    if (!url || seen.has(url)) return [];
    try {
      const parsed = new URL(url);
      if (!["http:", "https:"].includes(parsed.protocol)) return [];
      seen.add(url);
      return [{
        title: typeof value.title === "string" && value.title.trim() ? value.title.trim() : parsed.hostname,
        url,
        source_type: typeof value.source_type === "string" ? value.source_type : "web",
        checked_at: typeof value.checked_at === "string" ? value.checked_at : undefined,
        official: value.official === true,
      }];
    } catch {
      return [];
    }
  });
}

function AstraWebSources({ metadata }: { metadata?: Record<string, unknown> }) {
  const sources = messageWebSources(metadata);
  if (!sources.length) return null;
  return (
    <section className={styles.webSources} aria-label="Web sources">
      <header><MagnifyingGlass size={14} /><strong>Web sources</strong></header>
      <div>
        {sources.slice(0, 12).map((source, index) => {
          const hostname = new URL(source.url).hostname.replace(/^www\./, "");
          return (
            <a key={`${source.url}-${index}`} href={source.url} target="_blank" rel="noreferrer">
              <span>{index + 1}</span>
              <div><strong>{source.title}</strong><small>{hostname}{source.official ? " · Official" : ""}{source.checked_at ? ` · checked ${new Date(source.checked_at).toLocaleDateString()}` : ""}</small></div>
            </a>
          );
        })}
      </div>
    </section>
  );
}

function responseDetail(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object" || !("detail" in payload)) return fallback;
  const detail = (payload as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (detail && typeof detail === "object" && "message" in detail) {
    const message = (detail as { message?: unknown }).message;
    if (typeof message === "string" && message.trim()) return message;
  }
  return fallback;
}

async function readJson<T>(response: Response): Promise<T> {
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload && typeof payload === "object"
      ? (payload as { detail?: unknown }).detail
      : null;
    const structuredDetail = detail && typeof detail === "object"
      ? detail as Record<string, unknown>
      : null;
    throw new AstraRequestError(
      responseDetail(payload, `Request failed (${response.status})`),
      {
        status: response.status,
        code: typeof structuredDetail?.code === "string" ? structuredDetail.code : null,
        resetAt: typeof structuredDetail?.reset_at === "string" ? structuredDetail.reset_at : null,
        usage: structuredDetail?.usage && typeof structuredDetail.usage === "object"
          ? structuredDetail.usage as AstraUsage
          : null,
      },
    );
  }
  return payload as T;
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...(init?.headers ?? {})
    },
    cache: "no-store"
  });
  return readJson<T>(response);
}

function getGuestKey(): string {
  if (typeof window === "undefined") return "";
  const current = window.localStorage.getItem(GUEST_KEY);
  if (current && current.length >= 16) return current;
  const value = `${crypto.randomUUID()}-${crypto.randomUUID()}`;
  window.localStorage.setItem(GUEST_KEY, value);
  return value;
}

function getStoredGuestTranscript(): GuestTranscript | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(GUEST_TRANSCRIPT_KEY);
    if (!raw) return null;
    const value = JSON.parse(raw) as Partial<GuestTranscript>;
    if (!value.prompt || !value.answer) return null;
    return value as GuestTranscript;
  } catch {
    return null;
  }
}

function storeGuestTranscript(value: GuestTranscript) {
  window.localStorage.setItem(GUEST_TRANSCRIPT_KEY, JSON.stringify(value));
}

function initials(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return parts.length ? parts.slice(0, 2).map((part) => part[0]?.toUpperCase()).join("") : "A";
}

function personalWorkspace(workspaces: WorkspaceSummary[]) {
  return workspaces.find((workspace) => workspace.plan_code?.startsWith("astra_")) ?? null;
}

function companyWorkspaces(workspaces: WorkspaceSummary[]) {
  return workspaces.filter((workspace) => !workspace.plan_code?.startsWith("astra_"));
}

function detectUiLanguage(value: string): string {
  const text = value.trim().toLowerCase();
  if (/[\u0600-\u06ff]/.test(text)) return "ur";
  if (/[\u0900-\u097f]/.test(text)) return "hi";
  const romanWords = new Set(["mujhe", "aap", "ap", "hai", "hain", "karo", "karna", "kaise", "kya", "batao", "nahi", "chahiye", "hamara"]);
  const tokens = text.match(/[a-z]+/g) ?? [];
  if (tokens.filter((token) => romanWords.has(token)).length >= 2) return "roman_ur";
  return "en";
}

function isQuickUiTurn(value: string): boolean {
  const text = value.trim();
  if (!text) return false;
  const words = text.match(/\S+/g)?.length ?? 0;
  // UI pacing is based on request shape, not a vocabulary list. Domain words
  // such as website/code/business do not automatically make a short question heavy.
  return text.length <= 220 && words <= 36;
}

function upgradeToastTitle(language: string, tier: UpgradeToast["tier"]): string {
  const key = language === "roman_ur" ? "roman_ur" : language === "ur" ? "ur" : language === "hi" ? "hi" : "en";
  const titles = {
    en: { first: "Discover Premium Power", soft: "More power is ready", strong: "Keep your work moving", limit: "Free allowance complete", power: "Build the full professional version" },
    roman_ur: { first: "Premium Power discover karein", soft: "Mazeed power ready hai", strong: "Apna kaam bina rukawat jari rakhein", limit: "Free allowance complete ho gayi", power: "Complete professional version banayein" },
    ur: { first: "پریمیم پاور دریافت کریں", soft: "مزید طاقت تیار ہے", strong: "اپنا کام بلا رکاوٹ جاری رکھیں", limit: "فری حد مکمل ہو گئی", power: "مکمل پروفیشنل ورژن بنائیں" },
    hi: { first: "Premium Power देखें", soft: "अधिक पावर तैयार है", strong: "अपना काम बिना रुकावट जारी रखें", limit: "फ्री सीमा पूरी हो गई", power: "पूर्ण प्रोफेशनल वर्ज़न बनाएं" },
  } as const;
  return titles[key][tier];
}

export function AstraChat() {
  const [sessionStatus, setSessionStatus] = useState<"loading" | "guest" | "authenticated">("loading");
  const [session, setSession] = useState<SessionResponse | null>(null);
  const [account, setAccount] = useState<AstraAccount | null>(null);
  const [config, setConfig] = useState<AstraConfig | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [composer, setComposer] = useState("");
  // AK_WORLD_MOBILE_WELCOME_INTERACTION_SAFE_V2
  const [showWelcomeBrand, setShowWelcomeBrand] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [guestUsed, setGuestUsed] = useState(false);
  const [authOpen, setAuthOpen] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const [authName, setAuthName] = useState("");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [pricingOpen, setPricingOpen] = useState(false);
  const [checkoutBusy, setCheckoutBusy] = useState<string | null>(null);
  const [checkoutPlan, setCheckoutPlan] = useState<AstraPlan | null>(null);
  const [paypalSdkConfig, setPaypalSdkConfig] = useState<PayPalSdkConfigRead | null>(null);
  const [paypalPrepared, setPaypalPrepared] = useState<PayPalCheckoutPrepareRead | null>(null);
  const [checkoutMessage, setCheckoutMessage] = useState("");
  const [cardCheckoutEligible, setCardCheckoutEligible] = useState<boolean | null>(null);
  const [securityToken, setSecurityToken] = useState("");
  const [projectsOpen, setProjectsOpen] = useState(false);
  const [projects, setProjects] = useState<AstraProject[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(false);
  const [projectName, setProjectName] = useState("");
  const [projectDescription, setProjectDescription] = useState("");
  const [projectSaving, setProjectSaving] = useState(false);
  const [projectError, setProjectError] = useState<string | null>(null);
  const [activeProject, setActiveProject] = useState<ActiveAstraProject | null>(null);
  const [featureNotice, setFeatureNotice] = useState<{ title: string; body: string; premium?: boolean } | null>(null);
  const [upgradeToast, setUpgradeToast] = useState<UpgradeToast | null>(null);
  const [modelMenu, setModelMenu] = useState(false);
  const [specialistToolsOpen, setSpecialistToolsOpen] = useState(false);
  const [agentMode, setAgentMode] = useState<AstraPrimaryMode>("smart");
  const [specialistMode, setSpecialistMode] = useState<AstraSpecialistMode | null>(null);
  const [mobileMenu, setMobileMenu] = useState(false);
  const [attachmentPolicy, setAttachmentPolicy] = useState<AstraAttachmentPolicy | null>(null);
  const [attachments, setAttachments] = useState<AstraAttachment[]>([]);
  const [uploadingAttachment, setUploadingAttachment] = useState(false);
  const [dictating, setDictating] = useState(false);
  const [liveVoice, setLiveVoice] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState<"idle" | "listening" | "thinking" | "speaking">("idle");
  const [microphoneNotice, setMicrophoneNotice] = useState<MicrophoneNotice | null>(null);
  const [sourceMenuOpen, setSourceMenuOpen] = useState(false);
  const [companyBrainSelected, setCompanyBrainSelected] = useState(false);
  const [runEvents, setRunEvents] = useState<AstraRunEvent[]>([]);
  const [streamingText, setStreamingText] = useState("");
  const [stoppingGeneration, setStoppingGeneration] = useState(false);
  const [responseFinalized, setResponseFinalized] = useState(false);
  const [showGenerationIndicator, setShowGenerationIndicator] = useState(false);
  const [lightweightTurnActive, setLightweightTurnActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const turnstileContainerRef = useRef<HTMLDivElement | null>(null);
  const turnstileWidgetRef = useRef<string | null>(null);
  const paypalWalletRef = useRef<HTMLDivElement | null>(null);
  const paypalCardRef = useRef<HTMLDivElement | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);
  const dictationRequestedRef = useRef(false);
  const dictationRestartTimerRef = useRef<number | null>(null);
  const liveVoiceRef = useRef(false);
  const liveDisconnectTimerRef = useRef<number | null>(null);
  const dictationBaseRef = useRef("");
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const activeAbortRef = useRef<AbortController | null>(null);
  const activeRunIdRef = useRef<string | null>(null);
  const activeTurnKeyRef = useRef<string | null>(null);
  const runPollRef = useRef<number | null>(null);
  const generationIndicatorTimerRef = useRef<number | null>(null);
  const streamingTextRef = useRef("");
  const responseFinalizedRef = useRef(false);
  const conversationIdRef = useRef<string | null>(null);
  const peerConnectionRef = useRef<RTCPeerConnection | null>(null);
  const dataChannelRef = useRef<RTCDataChannel | null>(null);
  const liveMediaRef = useRef<MediaStream | null>(null);
  const remoteAudioRef = useRef<HTMLAudioElement | null>(null);
  const liveUserTranscriptRef = useRef("");
  const liveAssistantTranscriptRef = useRef("");
  const liveUserMessageIdRef = useRef<string | null>(null);
  const liveAssistantMessageIdRef = useRef<string | null>(null);
  const liveTurnPersistedRef = useRef(false);
  const liveExecutionIdRef = useRef<string | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(
      () => setShowWelcomeBrand(false),
      5_000
    );

    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    if (!upgradeToast) return;
    const timer = window.setTimeout(() => setUpgradeToast(null), 8_000);
    return () => window.clearTimeout(timer);
  }, [upgradeToast]);

  const loadConversations = useCallback(async (workspaceSlug: string) => {
    const items = await fetchJson<ConversationSummary[]>(
      `/api/backend/api/v1/workspaces/${encodeURIComponent(workspaceSlug)}/intelligence/workspace/conversations?limit=50`
    );
    setConversations(items);
    return items;
  }, []);

  const loadUsage = useCallback(async (workspaceSlug: string): Promise<AstraUsage | null> => {
    try {
      return await fetchJson<AstraUsage>(
        `/api/backend/api/v1/astra/workspaces/${encodeURIComponent(workspaceSlug)}/usage`
      );
    } catch {
      return null;
    }
  }, []);

  const buildAccount = useCallback(async (payload: SessionResponse): Promise<AstraAccount | null> => {
    const workspace = personalWorkspace(payload.workspaces);
    if (!workspace) return null;
    return {
      workspace,
      businessWorkspaces: companyWorkspaces(payload.workspaces),
      usage: await loadUsage(workspace.slug),
    };
  }, [loadUsage]);

  const importGuestIfNeeded = useCallback(async (nextAccount: AstraAccount) => {
    const guest = getStoredGuestTranscript();
    if (!guest) return;
    const imported = await fetchJson<{ conversation_id: string }>("/api/astra/import-guest", {
      method: "POST",
      body: JSON.stringify({
        workspace: nextAccount.workspace.slug,
        prompt: guest.prompt,
        answer: guest.answer,
        metadata: { surface: "astra-ai", preserved_after_sign_in: true }
      })
    });
    window.localStorage.removeItem(GUEST_TRANSCRIPT_KEY);
    setConversationId(imported.conversation_id);
    setMessages([
      { id: `guest-user-${imported.conversation_id}`, role: "user", text: guest.prompt },
      { id: `guest-assistant-${imported.conversation_id}`, role: "assistant", text: guest.answer }
    ]);
  }, []);

  const establishAuthenticatedAccount = useCallback(async () => {
    const ensured = await fetchJson<SessionResponse>("/api/astra/ensure-workspace", { method: "POST" });
    setSession(ensured);
    const nextAccount = await buildAccount(ensured);
    if (!nextAccount) throw new Error("Astra AI personal workspace could not be created.");
    setAccount(nextAccount);
    await importGuestIfNeeded(nextAccount);
    await loadConversations(nextAccount.workspace.slug);
    try {
      const policy = await fetchJson<AstraAttachmentPolicy>(
        `/api/backend/api/v1/astra/workspaces/${encodeURIComponent(nextAccount.workspace.slug)}/attachment-policy`
      );
      setAttachmentPolicy(policy);
    } catch {
      setAttachmentPolicy(null);
    }
    return nextAccount;
  }, [buildAccount, importGuestIfNeeded, loadConversations]);

  const refreshIdentity = useCallback(async () => {
    setSessionStatus("loading");
    try {
      const response = await fetch("/api/session/me", { cache: "no-store" });
      if (response.status === 401) {
        setSession(null);
        setAccount(null);
        setSessionStatus("guest");
        const guest = getStoredGuestTranscript();
        if (guest) {
          setGuestUsed(true);
          setMessages([
            { id: "guest-user", role: "user", text: guest.prompt },
            { id: "guest-assistant", role: "assistant", text: guest.answer }
          ]);
        }
        return;
      }
      const payload = await readJson<SessionResponse>(response);
      setSession(payload);
      setSessionStatus("authenticated");
      await establishAuthenticatedAccount();
    } catch (caught) {
      setSessionStatus("guest");
      setError(caught instanceof Error ? caught.message : "Unable to load Astra AI.");
    }
  }, [establishAuthenticatedAccount]);

  useEffect(() => {
    void fetchJson<AstraConfig>("/api/astra/config").then(setConfig).catch((caught) => {
      setError(caught instanceof Error ? caught.message : "Unable to load Astra configuration.");
    });
    void refreshIdentity();
    const params = new URLSearchParams(window.location.search);
    const authError = params.get("auth_error");
    if (authError) setError(authError);
  }, [refreshIdentity]);

  useEffect(() => {
    if (!sourceMenuOpen) return;
    const closeSourceMenu = (event: MouseEvent) => {
      const target = event.target instanceof Element ? event.target : null;
      if (!target?.closest(`.${styles.sourceMenuWrap}`)) setSourceMenuOpen(false);
    };
    document.addEventListener("mousedown", closeSourceMenu);
    return () => document.removeEventListener("mousedown", closeSourceMenu);
  }, [sourceMenuOpen]);

  useEffect(() => {
    conversationIdRef.current = conversationId;
  }, [conversationId]);

  useEffect(() => {
    if (sessionStatus !== "authenticated" || !account) return;
    const pending = window.localStorage.getItem(PENDING_MESSAGE_KEY);
    if (!pending) return;
    window.localStorage.removeItem(PENDING_MESSAGE_KEY);
    setComposer(pending);
  }, [account, sessionStatus]);

  const openConversation = useCallback(async (conversation: ConversationSummary) => {
    if (!account) return;
    setError(null);
    try {
      const items = await fetchJson<PersistedMessage[]>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(account.workspace.slug)}/intelligence/workspace/conversations/${encodeURIComponent(conversation.id)}/messages?limit=200`
      );
      conversationIdRef.current = conversation.id;
      setConversationId(conversation.id);
      updateStreamingText("");
      setRunEvents([]);

      const boundProjectId = typeof conversation.metadata?.astra_project_id === "string"
        ? String(conversation.metadata.astra_project_id)
        : "";
      const boundProjectName = typeof conversation.metadata?.astra_project_name === "string"
        ? String(conversation.metadata.astra_project_name)
        : "Astra Project";
      setActiveProject(boundProjectId ? { id: boundProjectId, name: boundProjectName } : null);
      setMessages(items
        .filter((item) =>
          item.metadata?.ui_hidden !== true
          && !(item.role === "assistant" && isInternalControlText(item.content))
        )
        .map((item) => ({
          id: item.id,
          role: item.role,
          text: item.content,
          metadata: item.metadata,
          truncated: messageTruncated(item.metadata),
          attachments: messageAttachments(item.metadata),
        })));
      setMobileMenu(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to open this chat.");
    }
  }, [account]);

  function newChat() {
    conversationIdRef.current = null;
    setConversationId(null);
    setMessages([]);
    setComposer("");
    setAttachments([]);
    setSpecialistMode(null);
    updateStreamingText("");
    setRunEvents([]);
    setError(null);
    setMobileMenu(false);
  }

  function requireAuth(message?: string) {
    if (message?.trim()) {
      window.localStorage.setItem(PENDING_MESSAGE_KEY, message.trim());
    }
    setAuthMode("login");
    setAuthError(null);
    setAuthOpen(true);
  }

  function updateStreamingText(value: string) {
    streamingTextRef.current = value;
    setStreamingText(value);
  }

  function stopRunPolling() {
    if (runPollRef.current != null) {
      window.clearInterval(runPollRef.current);
      runPollRef.current = null;
    }
  }

  function startRunPolling(runId: string, workspaceSlug: string, clientTurnKey: string) {
    stopRunPolling();
    const poll = async () => {
      try {
        const run = await fetchJson<AstraRunRead>(
          `/api/backend/api/v1/workspaces/${encodeURIComponent(workspaceSlug)}/intelligence/workspace/runs/${encodeURIComponent(runId)}`,
        );
        // Run polling is supplemental. A durable assistant response, recovered
        // partial, or explicit Stop is the single terminal authority. This ref
        // blocks stale in-flight polls before they can repopulate partial text.
        if (
          responseFinalizedRef.current
          || activeRunIdRef.current !== runId
          || activeTurnKeyRef.current !== clientTurnKey
          || (run.client_turn_id != null && run.client_turn_id !== clientTurnKey)
        ) {
          return;
        }

        setRunEvents(run.events ?? []);
        if (typeof run.partial_text === "string" && run.partial_text !== streamingTextRef.current) {
          updateStreamingText(run.partial_text);
        }
        if (["completed", "cancelled", "failed"].includes(run.status)) stopRunPolling();
      } catch {
        // Progress is supplemental; the primary response request remains authoritative.
      }
    };
    runPollRef.current = window.setTimeout(() => {
      void poll();
      runPollRef.current = window.setInterval(() => void poll(), 350);
    }, 120);
  }

  const ensureConversation = useCallback(async (input: string, signal?: AbortSignal): Promise<string> => {
    if (!account) throw new Error("Sign in to continue.");
    const existing = conversationIdRef.current;
    if (existing) return existing;
    const intelligenceBase = `/api/backend/api/v1/workspaces/${encodeURIComponent(account.workspace.slug)}/intelligence`;
    const created = await fetchJson<ConversationSummary>(`${intelligenceBase}/workspace/conversations`, {
      method: "POST",
      signal,
      body: JSON.stringify({
        title: input.length > 72 ? `${input.slice(0, 69)}...` : input,
        mode: "chat",
        project_id: activeProject?.id ?? null,
        metadata: { surface: "astra-ai", persistent_history: true, external_actions_requested: false }
      })
    });
    conversationIdRef.current = created.id;
    setConversationId(created.id);
    return created.id;
  }, [account, activeProject?.id]);

  const showUpgradeReminder = useCallback((
    body: string,
    usage: AstraUsage | null | undefined,
    language: string,
    options: { blueprint?: boolean; forceLimit?: boolean } = {},
  ) => {
    if (!body || account?.workspace.plan_code !== "astra_free") return;
    const used = usage?.text_used ?? 0;
    const tier: UpgradeToast["tier"] | null = options.forceLimit
      ? "limit"
      : options.blueprint
        ? "power"
        : used === 1
          ? "first"
          : null;
    if (!tier) return;
    const windowKey = usage?.window_started_at ?? "current";
    const reminderKey = `${windowKey}:${tier}`;
    try {
      const previous = window.sessionStorage.getItem(UPGRADE_REMINDER_SESSION_KEY);
      if (!options.forceLimit && previous?.split("|").includes(reminderKey)) return;
      const next = previous ? `${previous}|${reminderKey}` : reminderKey;
      window.sessionStorage.setItem(UPGRADE_REMINDER_SESSION_KEY, next);
    } catch {
      // The reminder remains non-blocking even when session storage is unavailable.
    }
    setUpgradeToast({ title: upgradeToastTitle(language, tier), body, tier });
  }, [account?.workspace.plan_code]);

  const effectiveAgentMode: AstraAgentMode = specialistMode ?? agentMode;

  const sendAuthenticated = useCallback(async (
    input: string,
    selectedAttachments: AstraAttachment[] = [],
    extraMetadata: Record<string, unknown> = {},
    signal?: AbortSignal,
    runId?: string,
    clientTurnKey?: string,
  ): Promise<UiMessage> => {
    if (!account) {
      requireAuth(input);
      throw new Error("Sign in to continue.");
    }
    const intelligenceBase = `/api/backend/api/v1/workspaces/${encodeURIComponent(account.workspace.slug)}/intelligence`;
    const activeConversationId = await ensureConversation(input, signal);
    const turn = await fetchJson<TurnRead>(
      `${intelligenceBase}/workspace/conversations/${encodeURIComponent(activeConversationId)}/messages`,
      {
        method: "POST",
        signal,
        body: JSON.stringify({
          content: input,
          use_company_brain: companyBrainSelected,
          brain_limit: 5,
          idempotency_key: `astra-chat-${clientTurnKey ?? crypto.randomUUID()}`,
          attachment_ids: selectedAttachments.map((item) => item.id),
          metadata: {
            surface: "astra-ai",
            external_actions_requested: false,
            conversational_mode: true,
            agent_mode: effectiveAgentMode,
            ...(clientTurnKey ? { client_turn_id: clientTurnKey } : {}),
            ...(runId ? { astra_run_id: runId } : {}),
            ...extraMetadata,
          }
        })
      }
    );
    const assistant: UiMessage = {
      id: turn.assistant_message.id,
      role: "assistant",
      text: turn.assistant_message.content,
      metadata: turn.assistant_message.metadata,
      truncated: messageTruncated(turn.assistant_message.metadata),
      attachments: messageAttachments(turn.assistant_message.metadata),
    };
    if (clientTurnKey && activeTurnKeyRef.current !== clientTurnKey) return assistant;
    responseFinalizedRef.current = true;
    setResponseFinalized(true);
    stopRunPolling();
    updateStreamingText("");
    setMessages((current) => {
      const reconciled = current.map((item) => item.id === `user-${clientTurnKey}`
        ? { ...item, id: turn.user_message.id }
        : item);
      return reconciled.some((item) => item.id === assistant.id) ? reconciled : [...reconciled, assistant];
    });
    // The answer is committed at this point. Usage/sidebar refreshes are
    // supplemental and must never turn a successful answer into a generation error.
    const metadataUsage = turn.assistant_message.metadata?.free_usage as AstraUsage | undefined;
    void (async () => {
      try {
        const refreshedUsage = metadataUsage ?? await loadUsage(account.workspace.slug);
        setAccount((current) => current ? { ...current, usage: refreshedUsage } : current);
        const nudge = typeof turn.assistant_message.metadata?.upgrade_nudge === "string"
          ? String(turn.assistant_message.metadata.upgrade_nudge)
          : "";
        if (nudge) {
          showUpgradeReminder(
            nudge,
            refreshedUsage,
            typeof turn.assistant_message.metadata?.astra_language === "string" ? String(turn.assistant_message.metadata.astra_language) : "en",
            {
              blueprint:
                turn.assistant_message.metadata?.free_blueprint_only === true
                || turn.assistant_message.metadata?.free_project_milestone === true,
            },
          );
        }
      } catch {
        // Usage refresh is non-blocking after the answer has been committed.
      }
      try {
        await loadConversations(account.workspace.slug);
      } catch {
        // Recent-chat refresh is non-blocking after the answer has been committed.
      }
    })();
    return assistant;
  }, [account, companyBrainSelected, effectiveAgentMode, ensureConversation, loadConversations, loadUsage, showUpgradeReminder]);

  const sendPrompt = useCallback(async (
    rawInput: string,
    options: {
      hiddenUser?: boolean;
      internalContinuation?: boolean;
      regenerate?: boolean;
      replaceAssistantId?: string;
    } = {},
  ): Promise<UiMessage | null> => {
    const input = rawInput.trim();
    if (!input || sending) return null;
    if (sessionStatus === "guest" && attachments.length) {
      requireAuth(input);
      return null;
    }
    if (sessionStatus === "guest" && (guestUsed || getStoredGuestTranscript())) {
      requireAuth(input);
      return null;
    }
    const selectedAttachments = [...attachments];
    const clientTurnKey = crypto.randomUUID();
    activeTurnKeyRef.current = clientTurnKey;
    if (!options.hiddenUser) {
      setMessages((current) => [...current, {
        id: `user-${clientTurnKey}`,
        role: "user",
        text: input,
        attachments: selectedAttachments,
      }]);
    }
    setComposer("");
    const lightweightUiTurn = isQuickUiTurn(input);
    const fastUiMode = (
      specialistMode == null
      && (
        agentMode === "smart"
        || agentMode === "smart_fast"
      )
    );

    setLightweightTurnActive(lightweightUiTurn);
    setShowGenerationIndicator(false);
    if (generationIndicatorTimerRef.current != null) window.clearTimeout(generationIndicatorTimerRef.current);
    generationIndicatorTimerRef.current = window.setTimeout(
      () => setShowGenerationIndicator(true),
      fastUiMode
        ? (lightweightUiTurn ? 900 : 650)
        : (lightweightUiTurn ? 450 : 140),
    );
    setSending(true);
    setStoppingGeneration(false);
    responseFinalizedRef.current = false;
    setResponseFinalized(false);
    setRunEvents([]);
    updateStreamingText("");
    setError(null);
    setSourceMenuOpen(false);
    const controller = new AbortController();
    activeAbortRef.current = controller;
    const runId = sessionStatus === "authenticated" ? crypto.randomUUID() : null;
    activeRunIdRef.current = runId;
    if (runId && account) startRunPolling(runId, account.workspace.slug, clientTurnKey);
    try {
      let assistant: UiMessage;
      if (sessionStatus === "guest") {
            const result = await fetchJson<{
          answer: string;
          guest_responses_remaining: number;
          credits_used: number;
          truncated: boolean;
        }>("/api/astra/guest", {
          method: "POST",
          signal: controller.signal,
          body: JSON.stringify({ prompt: input, guest_key: getGuestKey() })
        });
            assistant = {
          id: `assistant-${clientTurnKey}`,
          role: "assistant",
          text: result.answer,
          truncated: result.truncated,
        };
        responseFinalizedRef.current = true;
        setResponseFinalized(true);
        stopRunPolling();
        updateStreamingText("");
        setMessages((current) => current.some((item) => item.id === assistant.id) ? current : [...current, assistant]);
        setGuestUsed(true);
        storeGuestTranscript({ prompt: input, answer: result.answer });
      } else {
        if (
          options.regenerate
          && options.replaceAssistantId
        ) {
          setMessages((current) =>
            current.filter(
              (item) =>
                item.id
                !== options.replaceAssistantId
            )
          );
        }

        assistant = await sendAuthenticated(
          input,
          selectedAttachments,
          {
            ui_hidden: options.hiddenUser === true,
            internal_continuation: options.internalContinuation === true,
            regenerate: options.regenerate === true,
          },
          controller.signal,
          runId ?? undefined,
          clientTurnKey,
        );
      }
      setAttachments([]);
      return assistant;
    } catch (caught) {
      if (controller.signal.aborted || (caught instanceof DOMException && caught.name === "AbortError")) return null;
      const partial = streamingTextRef.current.trim();
      if (partial) {
        const complete = responseLooksComplete(partial);
        const recovered: UiMessage = {
          id: `assistant-partial-${clientTurnKey}`,
          role: "assistant",
          text: partial,
          metadata: {
            partial_recovery: true,
            surface: "astra-ai",
            manual_continuation_required: false,
          },
          truncated: false,
        };
        responseFinalizedRef.current = true;
        setResponseFinalized(true);
        stopRunPolling();
        setMessages((current) => current.some((item) => item.id === recovered.id) ? current : [...current, recovered]);
        updateStreamingText("");
        if (complete) return recovered;
      }
      if (
        caught instanceof AstraRequestError
        && caught.status === 403
        && caught.code === "ASTRA_FREE_PROJECT_COMPLETION_REQUIRES_UPGRADE"
      ) {
        setError(null);
        setUpgradeToast({
          title: detectUiLanguage(input) === "roman_ur"
            ? "Project milestone complete hai"
            : "Project milestone complete",
          body: caught.message,
          tier: "power",
        });
        if (caught.usage) {
          setAccount((current) => current ? { ...current, usage: caught.usage } : current);
        }
        return null;
      }
      if (
        caught instanceof AstraRequestError
        && caught.status === 429
        && caught.code?.startsWith("ASTRA_FREE_")
      ) {
        setError(null);
        setUpgradeToast(quotaNotice(caught, detectUiLanguage(input)));
        if (caught.usage) {
          setAccount((current) => current ? { ...current, usage: caught.usage } : current);
        }
        return null;
      }
      const message = friendlyRequestError(caught);
      setError(null);
      if (!partial) {
        const inlineMessage = /temporary|connection|server|provider|response|finish/i.test(message)
          ? "Astra couldn’t finish that response. Please try again."
          : message;
        setMessages((current) => {
          const next = [...current];

          // Try Again must not create a vertical stack of identical terminal
          // failure cards. Replace the most recent recoverable error instead.
          if (
            options.regenerate
            && next.length
            && next[next.length - 1]?.role === "assistant"
            && next[next.length - 1]?.metadata?.recoverable_error
          ) {
            next.pop();
          }

          next.push({
            id: `assistant-error-${clientTurnKey}`,
            role: "assistant",
            text: inlineMessage,
            metadata: {
              recoverable_error: true,
              surface: "astra-ai",
            },
            truncated: false,
          });

          return next;
        });
      }
      if (/sign in|free guest/i.test(message) && sessionStatus === "guest") requireAuth(input);
      return null;
    } finally {
      if (activeAbortRef.current === controller) activeAbortRef.current = null;
      if (activeTurnKeyRef.current === clientTurnKey) activeTurnKeyRef.current = null;
      activeRunIdRef.current = null;
      stopRunPolling();
      if (generationIndicatorTimerRef.current != null) {
        window.clearTimeout(generationIndicatorTimerRef.current);
        generationIndicatorTimerRef.current = null;
      }
      setShowGenerationIndicator(false);
      setLightweightTurnActive(false);
      setSending(false);
      setStoppingGeneration(false);
      // Terminal authority stays latched until the next user turn begins.
      // Resetting it here can reopen a race with an already in-flight run poll.
    }
  }, [account, agentMode, attachments, guestUsed, sending, sessionStatus, sendAuthenticated, showUpgradeReminder, specialistMode]);

  async function stopGeneration() {
    if (!sending) return;
    setStoppingGeneration(true);
    const runId = activeRunIdRef.current;
    if (runId && account) {
      const cancel = fetchJson<AstraRunRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(account.workspace.slug)}/intelligence/workspace/runs/${encodeURIComponent(runId)}/cancel`,
        { method: "POST", body: "{}" },
      ).catch(() => null);
      await Promise.race([cancel, new Promise((resolve) => window.setTimeout(resolve, 700))]);
    }
    const activeTurnKey = activeTurnKeyRef.current;

    // Stop is terminal for this UI turn even while provider work is unwinding.
    responseFinalizedRef.current = true;
    setResponseFinalized(true);
    stopRunPolling();

    const partial = streamingTextRef.current.trim();
    if (partial) {
      const stoppedId = `assistant-stopped-${activeTurnKey ?? "current"}`;
      setMessages((current) => current.some((item) => item.id === stoppedId) ? current : [...current, {
        id: stoppedId,
        role: "assistant",
        text: partial,
        metadata: { stopped_by_user: true, surface: "astra-ai" },
        truncated: true,
      }]);
      updateStreamingText("");
    }
    activeTurnKeyRef.current = null;
    activeAbortRef.current?.abort();
    stopRunPolling();
    setSending(false);
    setStoppingGeneration(false);
  }

  async function sendMessage() {
    if (sending) {
      await stopGeneration();
      return;
    }

    if (
      specialistMode === "files_analyze"
      && attachments.length === 0
    ) {
      setError(
        "Analyze Files needs an uploaded file. Choose a file, then send your request.",
      );
      fileInputRef.current?.click();
      return;
    }

    const input = composer.trim() || (attachments.length ? "Analyze the attached file carefully and explain the important findings." : "");
    await sendPrompt(input);
  }

  async function uploadFiles(fileList: FileList | null) {
    if (!fileList?.length) return;
    if (sessionStatus !== "authenticated" || !account) {
      requireAuth(composer);
      return;
    }
    if (!attachmentPolicy) {
      setError("Attachment limits are temporarily unavailable. Refresh the page and try again.");
      return;
    }
    const incoming = Array.from(fileList);
    if (attachments.length + incoming.length > attachmentPolicy.max_files_per_message) {
      setError(`${account.workspace.plan_name} allows ${attachmentPolicy.max_files_per_message} attachment(s) per message.`);
      return;
    }
    setUploadingAttachment(true);
    setError(null);
    try {
      const uploaded: AstraAttachment[] = [];
      for (const file of incoming) {
        const effectiveType = effectiveUploadType(file);
        if (!attachmentPolicy.allowed_content_types.includes(effectiveType)) {
          throw new Error(`${file.name}: unsupported file type.`);
        }
        const image = effectiveType.startsWith("image/");
        const maxBytes = image ? attachmentPolicy.image_max_bytes : attachmentPolicy.document_max_bytes;
        if (file.size > maxBytes) {
          throw new Error(`${file.name} is ${formatBytes(file.size)}. Your plan limit is ${formatBytes(maxBytes)}.`);
        }
        const form = new FormData();
        form.append("file", file);
        const response = await fetch(
          `/api/astra/upload/${encodeURIComponent(account.workspace.slug)}`,
          { method: "POST", body: form, cache: "no-store", credentials: "same-origin" },
        );
        uploaded.push(await readJson<AstraAttachment>(response));
      }
      setAttachments((current) => [...current, ...uploaded]);
    } catch (caught) {
      if (caught instanceof AstraRequestError && caught.status === 401) {
        await refreshIdentity();
      }
      setError(caught instanceof Error ? caught.message : "Unable to upload this attachment.");
    } finally {
      setUploadingAttachment(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function removePendingAttachment(item: AstraAttachment) {
    setAttachments((current) => current.filter((candidate) => candidate.id !== item.id));
    if (!account) return;
    try {
      await fetch(
        `/api/backend/api/v1/astra/workspaces/${encodeURIComponent(account.workspace.slug)}/attachments/${encodeURIComponent(item.id)}`,
        { method: "DELETE", cache: "no-store" },
      );
    } catch {
      // The server-side TTL worker still removes the temporary binary.
    }
  }

  function openAttachmentPicker() {
    setSourceMenuOpen(false);
    if (sessionStatus !== "authenticated" || !account) {
      requireAuth(composer);
      return;
    }
    if (!attachmentPolicy) {
      setError("Attachment limits are temporarily unavailable. Refresh the page and try again.");
      return;
    }
    fileInputRef.current?.click();
  }

  const canUseCompanyBrain = Boolean(
    account?.workspace.allowed_modules.includes("company_brain")
    && account.workspace.permissions.includes("brain.retrieve")
  );

  function toggleCompanyBrainSource() {
    setSourceMenuOpen(false);
    if (!account || sessionStatus !== "authenticated") {
      requireAuth(composer);
      return;
    }
    if (!canUseCompanyBrain) {
      setPricingOpen(true);
      showControlledFeature("Company Brain", "Company Brain is available on eligible paid Astra and Business OS plans. Upgrade access is required before private company knowledge can be used in chat.");
      return;
    }
    setCompanyBrainSelected((value) => !value);
  }

  async function loadGooglePickerRuntime() {
    await Promise.all([
      loadExternalScript("astra-google-gis", "https://accounts.google.com/gsi/client"),
      loadExternalScript("astra-google-picker", "https://apis.google.com/js/api.js"),
    ]);
    if (!window.gapi || !window.google?.accounts?.oauth2) throw new Error("Google Drive authorization is unavailable in this browser.");
    await new Promise<void>((resolve) => window.gapi?.load("picker", resolve));
    if (!window.google?.picker) throw new Error("Google Drive picker did not initialize.");
  }

  async function requestGoogleDriveAccessToken(): Promise<string> {
    if (!config?.google_drive_client_id) throw new Error("Google Drive is not configured.");
    await loadGooglePickerRuntime();
    return new Promise<string>((resolve, reject) => {
      const client = window.google?.accounts.oauth2.initTokenClient({
        client_id: config.google_drive_client_id,
        scope: GOOGLE_DRIVE_SCOPE,
        callback: (response) => {
          if (response.error || !response.access_token) {
            reject(new Error(response.error_description || "Google Drive permission was not granted."));
            return;
          }
          resolve(response.access_token);
        },
        error_callback: () => reject(new Error("Google Drive authorization was cancelled or blocked.")),
      });
      if (!client) { reject(new Error("Google Drive authorization could not start.")); return; }
      client.requestAccessToken({ prompt: "" });
    });
  }

  async function importGoogleDriveDocuments(token: string, documents: GooglePickerDocument[]) {
    if (!account || !attachmentPolicy) return;
    const remaining = Math.max(0, attachmentPolicy.max_files_per_message - attachments.length);
    if (!remaining) throw new Error(`Your ${account.workspace.plan_name} plan attachment limit is already reached.`);
    const selected = documents.slice(0, remaining);
    const uploaded: AstraAttachment[] = [];
    for (const document of selected) {
      const item = await fetchJson<AstraAttachment>(
        `/api/backend/api/v1/astra/workspaces/${encodeURIComponent(account.workspace.slug)}/attachments/google-drive`,
        {
          method: "POST",
          headers: { "X-Astra-Google-Drive-Token": token },
          body: JSON.stringify({
            file_id: document.id,
            name: document.name,
            mime_type: document.mimeType,
            resource_key: document.resourceKey ?? null,
          }),
        },
      );
      uploaded.push(item);
    }
    setAttachments((current) => [...current, ...uploaded]);
  }

  async function openGoogleDrivePicker() {
    setSourceMenuOpen(false);
    if (sessionStatus !== "authenticated" || !account) { requireAuth(composer); return; }
    if (!attachmentPolicy) { setError("Attachment limits are temporarily unavailable. Refresh and try again."); return; }
    if (!config?.google_drive_enabled) { setError("Google Drive is not enabled yet."); return; }
    const remaining = attachmentPolicy.max_files_per_message - attachments.length;
    if (remaining < 1) { setError(`Your ${account.workspace.plan_name} plan attachment limit is already reached.`); return; }
    setUploadingAttachment(true);
    setError(null);
    try {
      const token = await requestGoogleDriveAccessToken();
      const google = window.google;
      if (!google?.picker) throw new Error("Google Drive picker did not initialize.");
      await new Promise<void>((resolve, reject) => {
        const view = new google.picker.DocsView(google.picker.ViewId.DOCS)
          .setIncludeFolders(false)
          .setSelectFolderEnabled(false);
        let builder = new google.picker.PickerBuilder()
          .addView(view)
          .setOAuthToken(token)
          .setDeveloperKey(config.google_drive_picker_api_key)
          .setAppId(config.google_drive_app_id)
          .setOrigin(window.location.origin)
          .setMaxItems(remaining)
          .setSelectableMimeTypes(GOOGLE_PICKER_MIME_TYPES)
          .enableFeature(google.picker.Feature.SUPPORT_DRIVES)
          .setCallback((data) => {
            if (data.action === google.picker.Action.PICKED) {
              void importGoogleDriveDocuments(token, data.docs ?? []).then(resolve).catch(reject);
            } else if (data.action === google.picker.Action.CANCEL) {
              resolve();
            } else if (data.action === google.picker.Action.ERROR) {
              reject(new Error("Google Drive picker returned an error."));
            }
          });
        if (remaining > 1) builder = builder.enableFeature(google.picker.Feature.MULTISELECT_ENABLED);
        builder.build().setVisible(true);
      });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Google Drive file import failed.");
    } finally {
      setUploadingAttachment(false);
    }
  }

  async function ensureMicrophonePermission(action: MicrophoneAction): Promise<boolean> {
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setMicrophoneNotice({
        action,
        title: "Microphone access is not supported",
        body: "Use a current version of Chrome, Edge, or Safari over HTTPS.",
      });
      return false;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      stream.getTracks().forEach((track) => track.stop());
      setMicrophoneNotice(null);
      return true;
    } catch (caught) {
      const detail = microphoneErrorMessage(caught);
      setMicrophoneNotice({ action, ...detail });
      return false;
    }
  }

  function clearDictationRestartTimer() {
    if (dictationRestartTimerRef.current !== null) {
      window.clearTimeout(dictationRestartTimerRef.current);
      dictationRestartTimerRef.current = null;
    }
  }

  function stopRecognition() {
    dictationRequestedRef.current = false;
    clearDictationRestartTimer();
    const recognition = recognitionRef.current;
    recognitionRef.current = null;
    recognition?.abort();
    setDictating(false);
  }

  function createAndStartRecognition(): void {
    const Constructor = recognitionConstructor();
    if (!Constructor || !dictationRequestedRef.current) return;
    const recognition = new Constructor();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = navigator.language || "en-US";
    recognition.onresult = (event) => {
      let finalText = "";
      let interimText = "";
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        const result = event.results[index];
        if (result.isFinal) finalText += result[0].transcript;
        else interimText += result[0].transcript;
      }
      const base = dictationBaseRef.current;
      const combined = [base, finalText.trim(), interimText.trim()].filter(Boolean).join(" ");
      setComposer(combined);
      if (finalText.trim()) dictationBaseRef.current = [base, finalText.trim()].filter(Boolean).join(" ");
    };
    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        dictationRequestedRef.current = false;
        setMicrophoneNotice({
          action: "dictation",
          title: "Microphone permission is blocked",
          body: "Allow microphone access for astraai.pro in your browser, then press Retry.",
        });
      } else if (!["aborted", "no-speech", "network"].includes(event.error)) {
        setError("Voice typing stopped unexpectedly. Check your microphone and try again.");
      }
    };
    recognition.onend = () => {
      if (recognitionRef.current === recognition) recognitionRef.current = null;
      if (!dictationRequestedRef.current) {
        setDictating(false);
        return;
      }
      clearDictationRestartTimer();
      dictationRestartTimerRef.current = window.setTimeout(() => {
        dictationRestartTimerRef.current = null;
        if (!dictationRequestedRef.current || recognitionRef.current) return;
        try {
          createAndStartRecognition();
        } catch {
          dictationRequestedRef.current = false;
          setDictating(false);
          setError("Voice typing could not reconnect. Press the microphone button to try again.");
        }
      }, 300);
    };
    recognitionRef.current = recognition;
    setDictating(true);
    try {
      recognition.start();
    } catch {
      recognitionRef.current = null;
      throw new Error("Voice typing could not start.");
    }
  }

  async function startDictation(permissionGranted = false) {
    if (dictationRequestedRef.current || dictating) {
      stopRecognition();
      return;
    }
    if (!permissionGranted && !(await ensureMicrophonePermission("dictation"))) return;
    if (!recognitionConstructor()) {
      setError("Voice typing is not supported in this browser. Use current Chrome, Edge, or Safari.");
      return;
    }
    setError(null);
    dictationBaseRef.current = composer.trim();
    dictationRequestedRef.current = true;
    try {
      createAndStartRecognition();
    } catch (caught) {
      dictationRequestedRef.current = false;
      setDictating(false);
      setError(caught instanceof Error ? caught.message : "Voice typing could not start.");
    }
  }

  function stopLiveVoice() {
    liveVoiceRef.current = false;
    if (liveDisconnectTimerRef.current !== null) {
      window.clearTimeout(liveDisconnectTimerRef.current);
      liveDisconnectTimerRef.current = null;
    }
    setLiveVoice(false);
    setVoiceStatus("idle");
    dataChannelRef.current?.close();
    dataChannelRef.current = null;
    peerConnectionRef.current?.close();
    peerConnectionRef.current = null;
    liveMediaRef.current?.getTracks().forEach((track) => track.stop());
    liveMediaRef.current = null;
    if (remoteAudioRef.current) {
      remoteAudioRef.current.srcObject = null;
      remoteAudioRef.current.remove();
      remoteAudioRef.current = null;
    }
    liveUserTranscriptRef.current = "";
    liveAssistantTranscriptRef.current = "";
    liveUserMessageIdRef.current = null;
    liveAssistantMessageIdRef.current = null;
    liveTurnPersistedRef.current = false;
    liveExecutionIdRef.current = null;
  }

  function upsertVoiceMessage(id: string, role: "user" | "assistant", text: string) {
    if (!text.trim()) return;
    setMessages((current) => {
      const index = current.findIndex((item) => item.id === id);
      const next: UiMessage = { id, role, text: text.trim(), metadata: { realtime: true, surface: "astra-live-voice" } };
      if (index < 0) return [...current, next];
      return current.map((item, itemIndex) => itemIndex === index ? next : item);
    });
  }

  async function persistRealtimeTurn() {
    if (liveTurnPersistedRef.current || !account) return;
    const activeConversationId = conversationIdRef.current;
    const userText = liveUserTranscriptRef.current.trim();
    const assistantText = liveAssistantTranscriptRef.current.trim();
    if (!activeConversationId || !userText || !assistantText) return;
    liveTurnPersistedRef.current = true;
    try {
      await fetchJson<PersistedMessage[]>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(account.workspace.slug)}/intelligence/workspace/conversations/${encodeURIComponent(activeConversationId)}/voice-transcript`,
        {
          method: "POST",
          body: JSON.stringify({
            user_text: userText,
            assistant_text: assistantText,
            metadata: {
              realtime_model: config?.realtime_model_label ?? "Astra Live",
              realtime_voice: config?.realtime_voice ?? "",
            },
          }),
        },
      );
      await loadConversations(account.workspace.slug);
    } catch {
      liveTurnPersistedRef.current = false;
    }
  }

  function handleRealtimeEvent(event: RealtimeServerEvent) {
    const type = event.type ?? "";
    if (type === "session.created" || type === "session.updated") {
      setVoiceStatus("listening");
      return;
    }
    if (type === "input_audio_buffer.speech_started") {
      setVoiceStatus("listening");
      liveUserTranscriptRef.current = "";
      liveAssistantTranscriptRef.current = "";
      liveUserMessageIdRef.current = null;
      liveAssistantMessageIdRef.current = null;
      liveTurnPersistedRef.current = false;
      return;
    }
    if (type === "input_audio_buffer.speech_stopped") {
      setVoiceStatus("thinking");
      return;
    }
    if (type === "conversation.item.input_audio_transcription.completed") {
      const transcript = (event.transcript ?? "").trim();
      if (!transcript) return;
      liveUserTranscriptRef.current = transcript;
      const id = liveUserMessageIdRef.current ?? `voice-user-${event.item_id ?? crypto.randomUUID()}`;
      liveUserMessageIdRef.current = id;
      upsertVoiceMessage(id, "user", transcript);
      void persistRealtimeTurn();
      return;
    }
    if (type === "response.output_audio_transcript.delta") {
      const delta = event.delta ?? "";
      if (!delta) return;
      setVoiceStatus("speaking");
      liveAssistantTranscriptRef.current += delta;
      const id = liveAssistantMessageIdRef.current ?? `voice-assistant-${event.item_id ?? event.response_id ?? crypto.randomUUID()}`;
      liveAssistantMessageIdRef.current = id;
      upsertVoiceMessage(id, "assistant", liveAssistantTranscriptRef.current);
      return;
    }
    if (type === "response.output_audio_transcript.done") {
      const transcript = (event.transcript ?? liveAssistantTranscriptRef.current).trim();
      if (transcript) {
        liveAssistantTranscriptRef.current = transcript;
        const id = liveAssistantMessageIdRef.current ?? `voice-assistant-${event.item_id ?? event.response_id ?? crypto.randomUUID()}`;
        liveAssistantMessageIdRef.current = id;
        upsertVoiceMessage(id, "assistant", transcript);
      }
      void persistRealtimeTurn();
      return;
    }
    if (type === "response.done") {
      setVoiceStatus("listening");
      void persistRealtimeTurn();
      return;
    }
    if (type === "error") {
      setError(event.error?.message || "Astra Live Voice encountered a realtime error.");
      stopLiveVoice();
    }
  }

  async function finalizeRealtimeSession(
    executionId: string,
    status: "connected" | "failed",
    detail?: string,
  ) {
    if (!account) return;
    await fetchJson<{ status: string }>(
      `/api/backend/api/v1/astra/workspaces/${encodeURIComponent(account.workspace.slug)}/realtime/sessions/${encodeURIComponent(executionId)}`,
      {
        method: "POST",
        body: JSON.stringify({ status, detail: detail?.slice(0, 500) || null }),
      },
    );
  }

  async function startLiveVoice(_permissionGranted = false) {
    if (sessionStatus !== "authenticated" || !account) {
      requireAuth(composer);
      return;
    }
    if (account.workspace.plan_code === "astra_free") {
      setFeatureNotice({
        title: "Premium Live Voice",
        body: "Realtime voice conversation uses premium speech models. Upgrade your plan to talk naturally with Astra in live voice. Voice typing remains available on Free.",
        premium: true,
      });
      return;
    }
    if (!config?.realtime_enabled) {
      setError("Astra Live Voice is not enabled on the server yet.");
      return;
    }
    if (typeof RTCPeerConnection === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setError("Live Voice requires a current WebRTC-capable browser over HTTPS.");
      return;
    }
    stopRecognition();
    setError(null);
    setVoiceStatus("thinking");
    try {
      const activeConversationId = await ensureConversation("Astra Live Voice conversation");
      conversationIdRef.current = activeConversationId;
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      liveMediaRef.current = stream;

      const peer = new RTCPeerConnection();
      peerConnectionRef.current = peer;
      const audio = document.createElement("audio");
      audio.autoplay = true;
      audio.setAttribute("aria-hidden", "true");
      document.body.appendChild(audio);
      remoteAudioRef.current = audio;
      peer.ontrack = (event) => {
        audio.srcObject = event.streams[0] ?? new MediaStream([event.track]);
        void audio.play().catch(() => undefined);
      };
      stream.getAudioTracks().forEach((track) => peer.addTrack(track, stream));
      const channel = peer.createDataChannel("oai-events");
      dataChannelRef.current = channel;
      channel.addEventListener("open", () => setVoiceStatus("listening"));
      channel.addEventListener("message", (message) => {
        try {
          handleRealtimeEvent(JSON.parse(String(message.data)) as RealtimeServerEvent);
        } catch {
          // Ignore malformed supplemental events; WebRTC audio remains authoritative.
        }
      });
      const clearLiveDisconnectGrace = () => {
        if (liveDisconnectTimerRef.current !== null) {
          window.clearTimeout(liveDisconnectTimerRef.current);
          liveDisconnectTimerRef.current = null;
        }
      };
      const endLiveVoiceWithError = () => {
        if (!liveVoiceRef.current) return;
        setError("Astra Live Voice connection ended. Start Live Voice again to reconnect.");
        stopLiveVoice();
      };
      channel.addEventListener("open", clearLiveDisconnectGrace);
      channel.addEventListener("close", () => {
        if (!liveVoiceRef.current) return;
        clearLiveDisconnectGrace();
        liveDisconnectTimerRef.current = window.setTimeout(() => {
          liveDisconnectTimerRef.current = null;
          if (liveVoiceRef.current && channel.readyState === "closed") endLiveVoiceWithError();
        }, 8_000);
      });
      peer.addEventListener("connectionstatechange", () => {
        if (!liveVoiceRef.current) return;
        if (["connected", "connecting", "new"].includes(peer.connectionState)) {
          clearLiveDisconnectGrace();
          return;
        }
        if (peer.connectionState === "disconnected") {
          clearLiveDisconnectGrace();
          liveDisconnectTimerRef.current = window.setTimeout(() => {
            liveDisconnectTimerRef.current = null;
            if (liveVoiceRef.current && peer.connectionState === "disconnected") endLiveVoiceWithError();
          }, 10_000);
          return;
        }
        if (["failed", "closed"].includes(peer.connectionState)) endLiveVoiceWithError();
      });

      const offer = await peer.createOffer();
      await peer.setLocalDescription(offer);
      const call = await fetchJson<RealtimeCallRead>(
        `/api/backend/api/v1/astra/workspaces/${encodeURIComponent(account.workspace.slug)}/realtime/call`,
        {
          method: "POST",
          body: offer.sdp ?? "",
          headers: { "Content-Type": "application/sdp" },
        },
      );
      liveExecutionIdRef.current = call.execution_id;
      const answerSdp = normalizeRealtimeSdp(call.sdp);
      await peer.setRemoteDescription({ type: "answer", sdp: answerSdp });

      await new Promise<void>((resolve, reject) => {
        if (channel.readyState === "open") {
          resolve();
          return;
        }
        const timer = window.setTimeout(() => {
          cleanup();
          reject(new Error("Astra Live Voice connection timed out before audio became ready."));
        }, 15_000);
        const onOpen = () => {
          cleanup();
          resolve();
        };
        const onClose = () => {
          cleanup();
          reject(new Error("Astra Live Voice connection closed before it became ready."));
        };
        const cleanup = () => {
          window.clearTimeout(timer);
          channel.removeEventListener("open", onOpen);
          channel.removeEventListener("close", onClose);
        };
        channel.addEventListener("open", onOpen);
        channel.addEventListener("close", onClose);
      });

      await finalizeRealtimeSession(call.execution_id, "connected");
      liveExecutionIdRef.current = null;
      liveVoiceRef.current = true;
      setLiveVoice(true);
      setVoiceStatus("listening");
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "Astra Live Voice could not start.";
      const executionId = liveExecutionIdRef.current;
      if (executionId) {
        await finalizeRealtimeSession(executionId, "failed", detail).catch(() => undefined);
        liveExecutionIdRef.current = null;
      }
      const microphoneDetail = microphoneErrorMessage(caught);
      if (caught instanceof DOMException && ["NotAllowedError", "SecurityError", "NotFoundError", "NotReadableError"].includes(caught.name)) {
        setMicrophoneNotice({ action: "live", ...microphoneDetail });
      } else {
        setError(detail);
      }
      stopLiveVoice();
    }
  }

  async function toggleLiveVoice() {
    if (liveVoice) {
      stopLiveVoice();
      return;
    }
    await startLiveVoice();
  }

  async function retryMicrophonePermission() {
    const action = microphoneNotice?.action;
    if (!action) return;
    setMicrophoneNotice(null);
    if (action === "dictation") await startDictation();
    else await startLiveVoice();
  }

  function editUserMessage(index: number) {
    const message = messages[index];
    if (!message || message.role !== "user") return;
    if (sending) void stopGeneration();
    setComposer(message.text);
    window.setTimeout(() => {
      composerRef.current?.focus();
      composerRef.current?.setSelectionRange(message.text.length, message.text.length);
    }, 0);
  }

  function regenerateMessage(index: number) {
    for (let cursor = index - 1; cursor >= 0; cursor -= 1) {
      if (messages[cursor].role === "user") {
        void sendPrompt(
          messages[cursor].text,
          {
            hiddenUser: true,
            regenerate: true,
            replaceAssistantId: messages[index].id,
          },
        );
        return;
      }
    }
  }

  function continueMessage(index: number) {
    // A manual recovery retries the original human request and replaces the
    // incomplete assistant card. It must not inject an English orchestration
    // prompt that can be reclassified as a new coding/builder task.
    regenerateMessage(index);
  }

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: streamingText ? "auto" : "smooth",
      block: "end",
    });
  }, [messages, sending, streamingText]);

  useEffect(() => () => {
    stopRecognition();
    activeAbortRef.current?.abort();
    stopRunPolling();
    stopLiveVoice();
  }, []);

  useEffect(() => {
    if (!config?.turnstile_enabled || !config.turnstile_site_key || (!authOpen && !pricingOpen)) {
      setSecurityToken("");
      return;
    }
    let disposed = false;
    setSecurityToken("");
    void loadExternalScript(
      "astra-cloudflare-turnstile",
      "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit",
    ).then(() => {
      if (disposed || !turnstileContainerRef.current) return;
      const api = turnstileApi();
      if (!api) {
        setAuthError("Security challenge could not initialize.");
        return;
      }
      if (turnstileWidgetRef.current) {
        api.remove(turnstileWidgetRef.current);
        turnstileWidgetRef.current = null;
      }
      turnstileWidgetRef.current = api.render(turnstileContainerRef.current, {
        sitekey: config.turnstile_site_key,
        theme: "auto",
        callback: (token) => setSecurityToken(token),
        "expired-callback": () => setSecurityToken(""),
        "error-callback": () => {
          setSecurityToken("");
          setAuthError("Security challenge failed. Please retry.");
        },
      });
    }).catch(() => setAuthError("Security challenge could not load."));

    return () => {
      disposed = true;
      const api = turnstileApi();
      if (api && turnstileWidgetRef.current) {
        api.remove(turnstileWidgetRef.current);
        turnstileWidgetRef.current = null;
      }
    };
  }, [authOpen, pricingOpen, config?.turnstile_enabled, config?.turnstile_site_key]);

  function resetSecurityChallenge() {
    setSecurityToken("");
    turnstileApi()?.reset(turnstileWidgetRef.current ?? undefined);
  }

  async function submitAuth(event: FormEvent) {
    event.preventDefault();
    setAuthBusy(true);
    setAuthError(null);
    try {
      if (authMode === "register" && config?.turnstile_enabled && !securityToken) {
        throw new Error("Complete the security check before creating an account.");
      }
      const endpoint = authMode === "login" ? "/api/session/login" : "/api/session/register";
      const payload = authMode === "login"
        ? { email: authEmail, password: authPassword }
        : {
            full_name: authName,
            email: authEmail,
            password: authPassword,
            device_id: getDeviceId(),
            turnstile_token: securityToken,
          };
      await fetchJson(endpoint, { method: "POST", body: JSON.stringify(payload) });
      setAuthOpen(false);
      setAuthPassword("");
      await refreshIdentity();
    } catch (caught) {
      setAuthError(caught instanceof Error ? caught.message : "Unable to continue.");
      if (authMode === "register" && config?.turnstile_enabled) resetSecurityChallenge();
    } finally {
      setAuthBusy(false);
    }
  }

  async function continueWithGoogle() {
    if (!config?.google_sign_in_enabled) return;
    setAuthBusy(true);
    setAuthError(null);
    try {
      if (config.turnstile_enabled && !securityToken) {
        throw new Error("Complete the security check before continuing with Google.");
      }
      if (composer.trim()) window.localStorage.setItem(PENDING_MESSAGE_KEY, composer.trim());
      const value = await fetchJson<{ authorization_url: string }>("/api/astra/google/start", {
        method: "POST",
        body: JSON.stringify({
          turnstile_token: securityToken,
          device_id: getDeviceId(),
        }),
      });
      window.location.assign(value.authorization_url);
    } catch (caught) {
      setAuthError(caught instanceof Error ? caught.message : "Unable to start Google sign-in.");
      if (config.turnstile_enabled) resetSecurityChallenge();
    } finally {
      setAuthBusy(false);
    }
  }

  const waitForVerifiedPayPalEntitlement = useCallback(async (workspaceSlug: string) => {
    for (let attempt = 0; attempt < 30; attempt += 1) {
      const statusRow = await fetchJson<PayPalCheckoutStatusRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(workspaceSlug)}/billing/checkout/paypal/status`
      );
      setCheckoutMessage(statusRow.message);
      if (statusRow.entitlement_verified) {
        await refreshIdentity();
        return true;
      }
      await new Promise((resolve) => window.setTimeout(resolve, 2000));
    }
    return false;
  }, [refreshIdentity]);

  const completePayPalBrowserApproval = useCallback(async (subscriptionID: string) => {
    if (!account || !paypalPrepared) return;
    setCheckoutBusy(paypalPrepared.plan_code);
    setCheckoutMessage("Payment approved. Verifying the secure PayPal payment event...");
    try {
      const statusRow = await fetchJson<PayPalCheckoutStatusRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(account.workspace.slug)}/billing/checkout/paypal/approved`,
        {
          method: "POST",
          body: JSON.stringify({
            provider_subscription_id: subscriptionID,
            checkout_token: paypalPrepared.checkout_token,
          }),
        },
      );
      setCheckoutMessage(statusRow.message);
      const verified = await waitForVerifiedPayPalEntitlement(account.workspace.slug);
      if (verified) {
        setCheckoutMessage("Subscription activated. Your paid plan is ready.");
        window.setTimeout(() => {
          setPricingOpen(false);
          setCheckoutPlan(null);
          setPaypalPrepared(null);
          setPaypalSdkConfig(null);
        }, 1300);
      } else {
        setCheckoutMessage("Payment approval was received. Access will activate automatically when PayPal confirms the completed payment.");
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to verify the approved subscription.");
    } finally {
      setCheckoutBusy(null);
    }
  }, [account, paypalPrepared, waitForVerifiedPayPalEntitlement]);

  async function startPayPalCheckout(plan: AstraPlan) {
    if (plan.code === "astra_free") return;
    if (sessionStatus !== "authenticated" || !account) {
      setPricingOpen(false);
      requireAuth();
      return;
    }
    if (!plan.upgrade_available) {
      setError("Secure checkout is temporarily unavailable for this plan. Please try again shortly.");
      return;
    }
    if (config?.turnstile_enabled && !securityToken) {
      setError("Complete the security check before opening checkout.");
      return;
    }
    setCheckoutBusy(plan.code);
    setCheckoutPlan(null);
    setPaypalPrepared(null);
    setPaypalSdkConfig(null);
    setCheckoutMessage("Preparing secure subscription checkout...");
    setCardCheckoutEligible(null);
    setError(null);
    try {
      const sdkConfig = await fetchJson<PayPalSdkConfigRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(account.workspace.slug)}/billing/checkout/paypal/sdk-config`
      );
      if (!sdkConfig.enabled || !sdkConfig.client_id) {
        throw new Error("Secure checkout is temporarily unavailable.");
      }
      const prepared = await fetchJson<PayPalCheckoutPrepareRead>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(account.workspace.slug)}/billing/checkout/paypal/prepare`,
        {
          method: "POST",
          headers: { "X-Astra-Device-ID": getDeviceId() },
          body: JSON.stringify({
            plan_code: plan.code,
            billing_cycle: "monthly",
            device_id: getDeviceId(),
            turnstile_token: securityToken,
          }),
        },
      );
      setPaypalSdkConfig(sdkConfig);
      setPaypalPrepared(prepared);
      setCheckoutPlan(plan);
      setCheckoutMessage("Choose PayPal or an eligible debit/credit card.");
      if (config?.turnstile_enabled) resetSecurityChallenge();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to prepare secure checkout.");
      if (config?.turnstile_enabled) resetSecurityChallenge();
    } finally {
      setCheckoutBusy(null);
    }
  }


  useEffect(() => {
    if (!pricingOpen || !checkoutPlan || !paypalPrepared || !paypalSdkConfig?.client_id) return;
    let cancelled = false;
    const renderButtons = async () => {
      try {
        const scriptId = `paypal-subscriptions-${paypalSdkConfig.environment}-${paypalSdkConfig.client_id.slice(-10)}`;
        const params = new URLSearchParams({
          "client-id": paypalSdkConfig.client_id,
          components: "buttons,funding-eligibility",
          vault: "true",
          intent: "subscription",
          currency: paypalSdkConfig.currency,
          locale: "en_US",
        });
        await loadExternalScript(scriptId, `https://www.paypal.com/sdk/js?${params.toString()}`);
        if (cancelled) return;
        const paypal = window.paypal;
        if (!paypal || !paypalWalletRef.current || !paypalCardRef.current) {
          throw new Error("PayPal checkout could not be loaded.");
        }
        paypalWalletRef.current.replaceChildren();
        paypalCardRef.current.replaceChildren();
        const shared = {
          style: { layout: "vertical", shape: "rect", height: 46, label: "subscribe" },
          createSubscription: (_data: unknown, actions: PayPalButtonActions) => actions.subscription.create({
            plan_id: paypalPrepared.provider_plan_id,
            custom_id: paypalPrepared.custom_id,
          }),
          onApprove: async (data: { subscriptionID?: string }) => {
            if (!data.subscriptionID) throw new Error("PayPal did not return a subscription ID.");
            await completePayPalBrowserApproval(data.subscriptionID);
          },
          onCancel: () => setCheckoutMessage("Checkout was cancelled. No subscription was activated."),
          onError: (checkoutError: unknown) => {
            setError(checkoutError instanceof Error ? checkoutError.message : "PayPal checkout could not be completed.");
          },
        };
        const walletButton = paypal.Buttons({
          ...shared,
          fundingSource: paypal.FUNDING?.PAYPAL ?? "paypal",
        });
        if (walletButton.isEligible()) await walletButton.render(paypalWalletRef.current);

        const cardButton = paypal.Buttons({
          ...shared,
          fundingSource: paypal.FUNDING?.CARD ?? "card",
          style: { layout: "vertical", shape: "rect", height: 46, label: "pay" },
        });
        const cardEligible = cardButton.isEligible();
        setCardCheckoutEligible(cardEligible);
        if (cardEligible) await cardButton.render(paypalCardRef.current);
      } catch (caught) {
        if (!cancelled) setError(caught instanceof Error ? caught.message : "Unable to render PayPal checkout.");
      }
    };
    void renderButtons();
    return () => { cancelled = true; };
  }, [pricingOpen, checkoutPlan, paypalPrepared, paypalSdkConfig, completePayPalBrowserApproval]);

  async function openProjects() {
    if (sessionStatus === "guest" || !account) {
      requireAuth();
      return;
    }
    setProjectsOpen(true);
    setMobileMenu(false);
    setProjectsLoading(true);
    setProjectError(null);
    try {
      const items = await fetchJson<AstraProject[]>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(account.workspace.slug)}/projects`
      );
      setProjects(items);
    } catch (caught) {
      setProjectError(caught instanceof Error ? caught.message : "Unable to load projects.");
    } finally {
      setProjectsLoading(false);
    }
  }

  function startProjectChat(project: AstraProject) {
    setActiveProject({ id: project.id, name: project.name });
    setConversationId(null);
    conversationIdRef.current = null;
    setMessages([]);
    setComposer("");
    setAttachments([]);
    updateStreamingText("");
    setError(null);
    setProjectsOpen(false);
    setMobileMenu(false);
  }

  function leaveProject() {
    setActiveProject(null);
    setConversationId(null);
    conversationIdRef.current = null;
    setMessages([]);
    setComposer("");
    setAttachments([]);
    updateStreamingText("");
    setError(null);
  }

  async function createProject(event: FormEvent) {
    event.preventDefault();
    if (!account || !projectName.trim() || projectSaving) return;
    setProjectSaving(true);
    setProjectError(null);
    try {
      const base = projectName
        .trim()
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "")
        .slice(0, 90) || "astra-project";
      const created = await fetchJson<AstraProject>(
        `/api/backend/api/v1/workspaces/${encodeURIComponent(account.workspace.slug)}/projects`,
        {
          method: "POST",
          body: JSON.stringify({
            project_key: `${base}-${Date.now().toString().slice(-8)}`,
            name: projectName.trim(),
            description: projectDescription.trim(),
            status: "planned",
            priority: "P3",
            progress: 0,
            owner_type: "human",
            metadata: { surface: "astra-ai", external_action: false }
          })
        }
      );
      setProjects((current) => [created, ...current]);
      setProjectName("");
      setProjectDescription("");
    } catch (caught) {
      setProjectError(caught instanceof Error ? caught.message : "Unable to create this project.");
    } finally {
      setProjectSaving(false);
    }
  }

  function showControlledFeature(title: string, body: string) {
    setMobileMenu(false);
    setFeatureNotice({ title, body });
  }

  async function openBusinessOs() {
    if (!account?.businessWorkspaces.length) {
      setPricingOpen(true);
      return;
    }
    try {
      const target = account.businessWorkspaces[0];
      const value = await fetchJson<{ destination: string }>("/api/astra/sso", {
        method: "POST",
        body: JSON.stringify({ target_workspace: target.slug })
      });
      window.location.assign(value.destination);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to open Business OS.");
    }
  }

  const greeting = useMemo(() => {
    if (!session?.user.full_name) return "How can I help you today?";
    return `Hello, ${session.user.full_name.trim().split(/\s+/)[0]}`;
  }, [session]);

  const planLabel = account?.workspace.plan_name ?? "Free";
  const agentLabel = ASTRA_PRIMARY_MODES.find((item) => item.key === agentMode)?.label ?? "Astra Smart";
  const specialistLabel = ASTRA_SPECIALIST_GROUPS.flatMap((group) => group.options).find((item) => item.key === specialistMode)?.label ?? null;
  const showDetailedProgress =
    specialistMode === "research"
    || specialistMode === "research_deep";

  const publicProgressEvents = showDetailedProgress
    ? runEvents
        .filter((event) => (
          event.category === "research"
          || event.category === "quality"
        ))
        .slice(-4)
    : [];

  const generationStatusLabel =
    specialistMode === "research"
    || specialistMode === "research_deep"
      ? "Researching…"
      : agentMode === "smart_think"
        || agentMode === "smart_pro"
        ? "Thinking…"
        : "Responding…";

  function selectPrimaryMode(option: AstraModeOption<AstraPrimaryMode>) {
    if (option.key === "smart_pro" && account?.workspace.plan_code === "astra_free") {
      setModelMenu(false);
      setPricingOpen(true);
      return;
    }
    setAgentMode(option.key);
    setSpecialistMode(null);
    setModelMenu(false);
  }

  function selectSpecialistMode(option: AstraModeOption<AstraSpecialistMode>) {
    if (option.premium && account?.workspace.plan_code === "astra_free") {
      setSpecialistToolsOpen(false);
      setPricingOpen(true);
      return;
    }
    setSpecialistMode(option.key);
    setSpecialistToolsOpen(false);
    setModelMenu(false);

    if (
      option.key === "files_analyze"
      && attachments.length === 0
    ) {
      setError(
        "Choose a file for Analyze Files.",
      );
      fileInputRef.current?.click();
    }
  }

  return (
    <main className={styles.shell}>
      <input
        ref={fileInputRef}
        className={styles.hiddenFileInput}
        type="file"
        multiple
        accept={attachmentPolicy ? [...new Set([...attachmentPolicy.allowed_content_types, ...Object.keys(uploadExtensionTypes).map((extension) => `.${extension}`), ".env"])].join(",") : undefined}
        onChange={(event) => void uploadFiles(event.target.files)}
      />
      <button type="button" className={styles.mobileMenuButton} onClick={() => setMobileMenu(true)} aria-label="Open menu">
        <List size={21} />
      </button>

      <aside className={`${styles.sidebar} ${mobileMenu ? styles.sidebarOpen : ""}`}>
        <div className={styles.sidebarHeader}>
          <div className={styles.brand}><span className={styles.brandMark}><Sparkle size={19} weight="fill" /></span><strong>Astra AI</strong></div>
          <div className={styles.headerTools}><MagnifyingGlass size={18} /><button type="button" className={styles.mobileClose} onClick={() => setMobileMenu(false)}><X size={18} /></button></div>
        </div>

        <nav className={styles.primaryNav}>
          <button type="button" onClick={newChat}><span><Plus size={18} /></span> New chat</button>
          <button type="button" className={styles.activeNav} onClick={() => setMobileMenu(false)}><span><ChatsCircle size={18} /></span> Chats</button>
          <button type="button" onClick={() => void openProjects()}><span><Briefcase size={18} /></span> Projects</button>
          <button type="button" onClick={() => showControlledFeature("Artifacts", "Artifact storage will be enabled only when the existing governed file-storage pipeline is connected to Astra AI. No fake uploads or generated files are shown here.")}><span><FileText size={18} /></span> Artifacts</button>
          <button type="button" onClick={() => sessionStatus === "guest" ? requireAuth() : setSpecialistToolsOpen(true)}><span><Code size={18} /></span> AI Tools</button>
          <button type="button" onClick={() => sessionStatus === "guest" ? requireAuth() : setSpecialistToolsOpen(true)}><span><MagnifyingGlass size={18} /></span> Research <em className={styles.premiumBadge}><Sparkle size={10} weight="fill" /> Pro</em></button>
          <button type="button" onClick={() => showControlledFeature("Design", `Free includes up to ${config?.free_daily_image_generations ?? 2} poster/image generations in each rolling 24-hour allowance when the governed creative runtime is active. Premium Power unlocks higher limits and stronger creative models.`)}><span><PaintBrush size={18} /></span> Design <em className={styles.premiumBadge}><Sparkle size={10} weight="fill" /> Power</em></button>
          <button type="button" onClick={() => void openBusinessOs()}><span><Buildings size={18} /></span> Business OS</button>
        </nav>

        <div className={styles.recentSection}>
          <div className={styles.sectionLabel}>Recents</div>
          {sessionStatus === "authenticated" && conversations.length ? conversations.slice(0, 12).map((item) => (
            <button type="button" key={item.id} className={conversationId === item.id ? styles.recentActive : ""} onClick={() => void openConversation(item)}>{item.title}</button>
          )) : <div className={styles.recentEmpty}><ChatsCircle size={16} /><span>{sessionStatus === "guest" ? "Sign in to keep your chats." : "Start a new chat — it will appear here."}</span></div>}
        </div>

        <div className={styles.sidebarFooter}>
          <button type="button" className={styles.profileButton} onClick={() => sessionStatus === "guest" ? requireAuth() : setPricingOpen(true)}>
            <span className={styles.avatar}>{session?.user ? initials(session.user.full_name) : <User size={24} />}</span>
            <span><strong>{session?.user.full_name ?? "Guest"}</strong><small>{sessionStatus === "authenticated" ? `${planLabel} plan` : "Free preview"}</small></span>
            <CaretDown size={14} />
          </button>
        </div>
      </aside>

      <section className={styles.stage}>
        <header className={styles.topbar}>
          <div />
          <button
            type="button"
            className={`${styles.planPill} ${sessionStatus === "authenticated" && account?.workspace.plan_code === "astra_free" ? styles.planPillUpgrade : ""}`}
            onClick={() => setPricingOpen(true)}
            aria-label={sessionStatus === "authenticated" && account?.workspace.plan_code === "astra_free" ? "Upgrade Astra plan" : "View Astra plans"}
          >
            {sessionStatus === "authenticated" && account?.workspace.plan_code === "astra_free"
              ? <><Sparkle size={14} weight="fill" /><strong>Upgrade</strong></>
              : sessionStatus === "authenticated"
                ? `${planLabel} plan`
                : "Explore plans"}
          </button>
          <div className={styles.topbarRight}>
            {sessionStatus === "guest"
              ? <button type="button" onClick={() => requireAuth()} className={styles.signInButton}>Sign in</button>
              : account?.workspace.plan_code === "astra_free"
                ? null
                : <span className={styles.creditPill}>Standard access active</span>}
          </div>
        </header>

        {showWelcomeBrand && !messages.length && !composer.trim() ? (
          <section className={styles.welcomeBrandCard} aria-label="About Astra AI" role="status">
            <span className={styles.welcomeBrandMark}><Sparkle size={18} weight="fill" /></span>
            <div>
              <strong>Welcome to Astra AI</strong>
              <p>Your intelligent World Service Assistant by <b>AK World Company</b> — research, create, plan and get work done with AI.</p>
              <a className={styles.welcomeBrandLink} href="https://akworldservice.com/" target="_blank" rel="noreferrer">Visit AK World Company</a>
            </div>
          </section>
        ) : null}

        <div className={`${styles.chatArea} ${messages.length ? styles.chatAreaActive : ""}`}>
          {!messages.length ? (
            <div className={styles.welcome}>
              <h1><span><Sparkle size={34} weight="fill" /></span>{greeting}</h1>
              <div className={styles.composerCard}>
                <textarea ref={composerRef} rows={3} value={composer} onFocus={() => setShowWelcomeBrand(false)} onChange={(event) => { setShowWelcomeBrand(false); setComposer(event.target.value); }} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void sendMessage(); } }} placeholder="How can I help you today?" aria-label="Message Astra AI" />
                {specialistLabel ? <button type="button" className={styles.specialistModeChip} onClick={() => setSpecialistMode(null)}>Specialist: {specialistLabel}<span>Auto</span></button> : null}
                {companyBrainSelected ? <div className={styles.sourceActive}><Buildings size={14} /> Company Brain active</div> : null}
                {activeProject ? <div className={`${styles.sourceActive} ${styles.projectContextPill}`}><Briefcase size={14} /> Project: {activeProject.name}<button type="button" onClick={leaveProject}>Leave</button></div> : null}
                {attachments.length ? <div className={styles.attachmentTray}>{attachments.map((item) => <div className={styles.attachmentChip} key={item.id}><FileText size={15} /><span><strong>{item.original_filename}</strong><small>{formatBytes(item.byte_size)} · deletes in {attachmentPolicy?.ttl_minutes ?? 20} min</small></span><button type="button" onClick={() => void removePendingAttachment(item)} aria-label={`Remove ${item.original_filename}`}><X size={13} /></button></div>)}</div> : null}
                <div className={styles.composerToolbar}>
                  <div className={styles.composerLeftTools}>
                    <div className={styles.sourceMenuWrap}>
                      <button type="button" className={styles.circleTool} title="Add files and sources" onClick={() => setSourceMenuOpen((value) => !value)} disabled={uploadingAttachment}><Plus size={20} /></button>
                      {sourceMenuOpen ? <div className={styles.sourceMenu} role="menu">
                        <button type="button" onClick={openAttachmentPicker}><Paperclip size={17} /><span><strong>Upload from computer</strong><small>PDF, Word, Excel, ZIP, image, data or code</small></span><em>Available</em></button>
                        <button type="button" onClick={() => void openGoogleDrivePicker()} disabled={!config?.google_drive_enabled || uploadingAttachment}><FileText size={17} /><span><strong>Google Drive</strong><small>Select files securely with Google Picker</small></span><em>{config?.google_drive_enabled ? "Available" : "Setup required"}</em></button>
                        <button type="button" onClick={toggleCompanyBrainSource}><Buildings size={17} /><span><strong>Company Brain</strong><small>Use approved private business knowledge</small></span><em>{companyBrainSelected ? "Active" : canUseCompanyBrain ? "Available" : "Premium"}</em></button>
                      </div> : null}
                    </div>
                    <button type="button" className={`${styles.circleTool} ${dictating ? styles.toolActive : ""}`} title={dictating ? "Stop voice typing" : "Voice typing"} onClick={() => void startDictation()}>{dictating ? <StopCircle size={20} weight="fill" /> : <Microphone size={20} />}</button>
                    <button type="button" className={`${styles.liveVoiceButton} ${account?.workspace.plan_code === "astra_free" ? styles.premiumTool : ""} ${liveVoice ? styles.liveVoiceActive : ""}`} onClick={() => void toggleLiveVoice()}>{liveVoice ? <StopCircle size={18} weight="fill" /> : <Waveform size={18} />}<span>{liveVoice ? "End live" : "Live"}</span>{account?.workspace.plan_code === "astra_free" ? <Sparkle className={styles.toolStar} size={10} weight="fill" /> : null}</button>
                  </div>
                  <div className={styles.toolbarRight}>
                    <div className={styles.modelWrap}>
                      <button type="button" className={styles.modelButton} onClick={() => setModelMenu((value) => !value)}>{agentLabel} <span>Active</span> <CaretDown size={13} /></button>
                      {modelMenu ? <div className={styles.modelMenu}>
                        <div className={styles.modelMenuGroup}>
                          <div className={styles.modelMenuGroupLabel}>Chat mode</div>
                          {ASTRA_PRIMARY_MODES.map((option) => <button type="button" key={option.key} onClick={() => selectPrimaryMode(option)}><span><strong>{option.label}{option.premium && account?.workspace.plan_code === "astra_free" ? " ★" : ""}</strong><small>{option.description}</small></span>{agentMode === option.key && !specialistMode ? <CheckCircle size={16} /> : null}</button>)}
                        </div>
                        <button type="button" onClick={() => { setModelMenu(false); setSpecialistToolsOpen(true); }}><span><strong>Specialist tools</strong><small>Research, coding, file analysis and business workflows</small></span></button>
                      </div> : null}
                    </div>
                    <button type="button" className={`${styles.sendButton} ${sending ? styles.stopButton : ""}`} disabled={sending ? stoppingGeneration : ((!composer.trim() && !attachments.length) || uploadingAttachment)} onClick={() => void sendMessage()} aria-label={sending ? "Stop generating" : "Send message"} title={sending ? "Stop generating" : "Send message"}>{sending ? <StopCircle size={19} weight="fill" /> : <ArrowUp size={19} weight="bold" />}</button>
                  </div>
                </div>
              </div>
              {liveVoice ? <div className={styles.voiceStatus}><span className={styles.voicePulse} /><strong>{voiceStatus === "listening" ? "Listening…" : voiceStatus === "thinking" ? "Astra is thinking…" : voiceStatus === "speaking" ? "Astra is speaking…" : "Live voice ready"}</strong><small>Realtime speech-to-speech · transcript saved · raw audio is not stored by Astra.</small></div> : null}
              <div className={styles.quickActions}>{[
                ["Write", "Help me write something clear and professional."],
                ["Learn", "Teach me a topic step by step."],
                ["Code", "Help me plan or debug code carefully."],
                ["Research", "Help me structure a research question and compare evidence."]
              ].map(([label, prompt]) => <button type="button" key={label} onClick={() => { setShowWelcomeBrand(false); setComposer(prompt); }}>{label}</button>)}</div>
              {sessionStatus === "guest" ? <p className={styles.guestNote}>Your first real AI reply is free. Sign in to keep the conversation and receive a fresh daily Free AI allowance.</p> : null}
            </div>
          ) : (
            <div className={styles.thread}>
              <div className={styles.threadMessages}>
                {messages
                  .filter((message) =>
                    message.metadata?.ui_hidden !== true
                    && !(message.role === "assistant" && isInternalControlText(message.text))
                  )
                  .map((message, index) => <article key={message.id} className={message.role === "user" ? styles.userMessage : styles.assistantMessage}>
                  {message.role === "assistant" ? <span className={styles.assistantIcon}><Sparkle size={16} weight="fill" /></span> : null}
                  <div>{message.role === "assistant" ? <span className={styles.assistantLabel}>Astra AI</span> : null}
                    {message.attachments?.length ? <div className={styles.messageAttachments}>{message.attachments.map((item) => <span key={item.id}><Paperclip size={13} />{item.original_filename}</span>)}</div> : null}
                    {message.role === "assistant" ? <><AstraMessage text={message.text} truncated={message.truncated} onRegenerate={() => regenerateMessage(index)} onContinue={() => continueMessage(index)} /><AstraGeneratedAsset metadata={message.metadata} workspaceSlug={account?.workspace.slug} /><AstraWebSources metadata={message.metadata} />{message.metadata?.free_blueprint_only && typeof message.metadata?.upgrade_nudge === "string" && message.metadata.upgrade_nudge ? <aside className={styles.upgradeNudge}><span><Sparkle size={15} weight="fill" /></span><div><strong>This project is ready for Premium Power</strong><p>{String(message.metadata.upgrade_nudge)}</p></div><button type="button" onClick={() => setPricingOpen(true)}>View plans</button></aside> : null}</> : <><p>{message.text}</p><button type="button" className={styles.editMessageButton} onClick={() => editUserMessage(index)}><PencilSimple size={13} /> Edit & resend</button></>}
                  </div>
                </article>)}
                {sending && !responseFinalized && showGenerationIndicator ? <article className={styles.assistantMessage}>
                  <span className={styles.assistantIcon}><Sparkle size={16} weight="fill" /></span>
                  <div>
                    <span className={styles.assistantLabel}>Astra AI</span>
                    {!streamingText ? <div className={styles.generationProgress}><span className={styles.generationPulse} /><div><b>{generationStatusLabel}</b></div></div> : null}
                    {showDetailedProgress && !streamingText && publicProgressEvents.length ? <div className={styles.activityTimeline}>{publicProgressEvents.map((event, eventIndex) => <div key={`${event.code}-${event.at}`} className={eventIndex === publicProgressEvents.length - 1 ? styles.activityCurrent : ""}><span /><div><b>{event.label || "Working…"}</b></div></div>)}</div> : null}
                    {streamingText ? <div className={styles.streamingAnswer} aria-live="polite"><AstraMessage text={streamingText} /><span className={styles.streamingCursor} aria-hidden="true" /></div> : null}
                  </div>
                </article> : null}
                <div ref={messagesEndRef} />
              </div>
              <div className={styles.threadComposer}><div className={styles.threadComposerInner}>
                <textarea ref={composerRef} rows={2} value={composer} onFocus={() => setShowWelcomeBrand(false)} onChange={(event) => { setShowWelcomeBrand(false); setComposer(event.target.value); }} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void sendMessage(); } }} placeholder={liveVoice ? "Live voice transcript appears here…" : "Reply to Astra AI..."} />
                {specialistLabel ? <button type="button" className={styles.specialistModeChip} onClick={() => setSpecialistMode(null)}>Specialist: {specialistLabel}<span>Auto</span></button> : null}
                {companyBrainSelected ? <div className={styles.sourceActive}><Buildings size={14} /> Company Brain active</div> : null}
                {activeProject ? <div className={`${styles.sourceActive} ${styles.projectContextPill}`}><Briefcase size={14} /> Project: {activeProject.name}<button type="button" onClick={leaveProject}>Leave</button></div> : null}
                {attachments.length ? <div className={styles.attachmentTray}>{attachments.map((item) => <div className={styles.attachmentChip} key={item.id}><FileText size={15} /><span><strong>{item.original_filename}</strong><small>{formatBytes(item.byte_size)}</small></span><button type="button" onClick={() => void removePendingAttachment(item)}><X size={13} /></button></div>)}</div> : null}
                <div className={styles.threadTools}>
                  <div className={styles.sourceMenuWrap}>
                    <button type="button" title="Add files and sources" onClick={() => setSourceMenuOpen((value) => !value)} disabled={uploadingAttachment}><Paperclip size={18} /></button>
                    {sourceMenuOpen ? <div className={`${styles.sourceMenu} ${styles.threadSourceMenu}`} role="menu">
                      <button type="button" onClick={openAttachmentPicker}><Paperclip size={17} /><span><strong>Upload from computer</strong><small>PDF, Word, Excel, ZIP, image, data or code</small></span><em>Available</em></button>
                      <button type="button" onClick={() => void openGoogleDrivePicker()} disabled={!config?.google_drive_enabled || uploadingAttachment}><FileText size={17} /><span><strong>Google Drive</strong><small>Select files securely with Google Picker</small></span><em>{config?.google_drive_enabled ? "Available" : "Setup required"}</em></button>
                      <button type="button" onClick={toggleCompanyBrainSource}><Buildings size={17} /><span><strong>Company Brain</strong><small>Use approved private business knowledge</small></span><em>{companyBrainSelected ? "Active" : canUseCompanyBrain ? "Available" : "Premium"}</em></button>
                    </div> : null}
                  </div>
                  <button type="button" className={dictating ? styles.toolActive : ""} title={dictating ? "Stop voice typing" : "Voice typing"} onClick={() => void startDictation()}>{dictating ? <StopCircle size={18} weight="fill" /> : <Microphone size={18} />}</button>
                  <button type="button" className={`${liveVoice ? styles.toolActive : ""} ${account?.workspace.plan_code === "astra_free" ? styles.premiumTool : ""}`} title={account?.workspace.plan_code === "astra_free" ? "Premium Live Voice" : liveVoice ? "End live voice" : config?.realtime_enabled ? "Start realtime live voice" : "Live voice setup required"} onClick={() => void toggleLiveVoice()}>{liveVoice ? <StopCircle size={18} weight="fill" /> : <Waveform size={18} />}{account?.workspace.plan_code === "astra_free" ? <Sparkle className={styles.toolStar} size={9} weight="fill" /> : null}</button>
                  <button type="button" className={`${styles.sendButton} ${sending ? styles.stopButton : ""}`} disabled={sending ? stoppingGeneration : ((!composer.trim() && !attachments.length) || uploadingAttachment)} onClick={() => void sendMessage()} aria-label={sending ? "Stop generating" : "Send message"} title={sending ? "Stop generating" : "Send message"}>{sending ? <StopCircle size={18} weight="fill" /> : <ArrowUp size={18} weight="bold" />}</button>
                </div>
              </div></div>
            </div>
          )}
          {error ? <div className={styles.errorBanner}><span>{error}</span><button type="button" onClick={() => setError(null)}><X size={14} /></button></div> : null}
        </div>
      </section>

      {upgradeToast ? <aside className={`${styles.upgradeToast} ${styles[`upgradeToast_${upgradeToast.tier}`] ?? ""}`} role="status" aria-live="polite">
        <button type="button" className={styles.upgradeToastClose} onClick={() => setUpgradeToast(null)} aria-label="Dismiss upgrade reminder"><X size={14} /></button>
        <span className={styles.upgradeToastIcon}><Sparkle size={17} weight="fill" /></span>
        <div><strong>{upgradeToast.title}</strong><p>{upgradeToast.body}</p></div>
        <button type="button" className={styles.upgradeToastAction} onClick={() => { setUpgradeToast(null); setPricingOpen(true); }}>View plans</button>
      </aside> : null}

      {authOpen ? <div className={styles.modalBackdrop} role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setAuthOpen(false); }}>
        <section className={styles.authModal} role="dialog" aria-modal="true" aria-label="Astra AI sign in or create account">
          <button type="button" className={styles.modalClose} onClick={() => setAuthOpen(false)}><X size={18} /></button>
          <div className={styles.modalBrand}><span><Sparkle size={18} weight="fill" /></span>Astra AI</div>
          <h2>{authMode === "login" ? "Continue your conversation" : "Create your Astra AI account"}</h2>
          <p>{authMode === "login"
            ? "Sign in to keep this chat and continue your work. New Free accounts use a verified Google identity to reduce temporary-email and duplicate-account abuse."
            : "Create a verified Astra account. Google identity is recommended for secure Free access."}</p>
          {config?.turnstile_enabled ? <div className={styles.securityChallenge}><div ref={turnstileContainerRef} /><small>Protected by Cloudflare Turnstile. Challenge tokens are verified once on the server.</small></div> : null}
          <button
            type="button"
            className={`${styles.googleButton} ${config?.google_sign_in_enabled ? "" : styles.googleDisabled}`}
            onClick={() => void continueWithGoogle()}
            disabled={!config?.google_sign_in_enabled || authBusy || Boolean(config?.turnstile_enabled && !securityToken)}
          ><svg className={styles.googleMark} viewBox="0 0 24 24" aria-hidden="true"><path fill="#4285F4" d="M21.6 12.23c0-.71-.06-1.4-.18-2.06H12v3.9h5.38a4.6 4.6 0 0 1-2 3.02v2.53h3.24c1.9-1.75 2.98-4.33 2.98-7.39Z"/><path fill="#34A853" d="M12 22c2.7 0 4.96-.9 6.62-2.38l-3.24-2.53c-.9.6-2.05.96-3.38.96-2.6 0-4.8-1.76-5.59-4.12H3.07v2.6A10 10 0 0 0 12 22Z"/><path fill="#FBBC05" d="M6.41 13.93A6 6 0 0 1 6.1 12c0-.67.12-1.32.31-1.93v-2.6H3.07A10 10 0 0 0 2 12c0 1.61.39 3.13 1.07 4.53l3.34-2.6Z"/><path fill="#EA4335" d="M12 5.95c1.47 0 2.79.5 3.83 1.5l2.87-2.88A9.62 9.62 0 0 0 12 2a10 10 0 0 0-8.93 5.47l3.34 2.6C7.2 7.71 9.4 5.95 12 5.95Z"/></svg><span className={styles.googleButtonLabel}>{authBusy ? "Please wait..." : config?.google_sign_in_enabled ? "Continue with verified Google" : "Google sign-in · setup pending"}</span></button>
          <div className={styles.divider}><span>existing account</span></div>
          {(authMode === "login" || config?.password_registration_enabled) ? <form onSubmit={submitAuth}>
            {authMode === "register" ? <label><span>Full name</span><input value={authName} onChange={(event) => setAuthName(event.target.value)} required minLength={2} autoComplete="name" /></label> : null}
            <label><span>Email</span><input type="email" value={authEmail} onChange={(event) => setAuthEmail(event.target.value)} required autoComplete="email" /></label>
            <label><span>Password</span><input type="password" value={authPassword} onChange={(event) => setAuthPassword(event.target.value)} required minLength={12} autoComplete={authMode === "login" ? "current-password" : "new-password"} /></label>
            {authMode === "register" ? <small className={styles.passwordHint}>Use at least 12 characters. Email/password accounts can use the Free plan; paid checkout keeps verified Google identity protection.</small> : null}
            {authError ? <div className={styles.authError}>{authError}</div> : null}
            <button type="submit" className={styles.authSubmit} disabled={authBusy || Boolean(authMode === "register" && config?.turnstile_enabled && !securityToken)}>{authBusy ? "Please wait..." : authMode === "login" ? "Sign in" : "Create account"}</button>
          </form> : null}
          {config?.password_registration_enabled
            ? <button type="button" className={styles.switchAuth} onClick={() => { setAuthError(null); setAuthMode((mode) => mode === "login" ? "register" : "login"); }}>{authMode === "login" ? "Create an account with email" : "Already have an account? Sign in"}</button>
            : <p className={styles.secureSignupNote}>New Free accounts require verified Google. Password registration is disabled to reduce temporary-email and automated account abuse.</p>}
          {authError && authMode !== "login" ? <div className={styles.authError}>{authError}</div> : null}
        </section>
      </div> : null}

      {specialistToolsOpen ? <div className={styles.modalBackdrop} role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setSpecialistToolsOpen(false); }}>
        <section className={`${styles.featureModal} ${styles.specialistModal}`} role="dialog" aria-modal="true" aria-label="Astra specialist tools">
          <button type="button" className={styles.modalClose} onClick={() => setSpecialistToolsOpen(false)}><X size={18} /></button>
          <div className={styles.modalBrand}><span><Sparkle size={18} weight="fill" /></span>Astra Specialist Tools</div>
          <h2>Choose a specialist when you want one</h2>
          <p>Main chat stays simple. Astra Smart can route automatically, or you can explicitly choose a specialist for this chat.</p>
          <div className={styles.specialistGrid}>
            {ASTRA_SPECIALIST_GROUPS.map((group) => <div key={group.label}><strong>{group.label}</strong>{group.options.map((option) => <button type="button" key={option.key} onClick={() => selectSpecialistMode(option)}><span><b>{option.label}{option.premium && account?.workspace.plan_code === "astra_free" ? " ★" : ""}</b><small>{option.description}</small></span>{specialistMode === option.key ? <CheckCircle size={16} /> : null}</button>)}</div>)}
          </div>
          {specialistMode ? <button type="button" className={styles.secondaryAction} onClick={() => { setSpecialistMode(null); setSpecialistToolsOpen(false); }}>Return to automatic routing</button> : null}
        </section>
      </div> : null}

      {projectsOpen ? <div className={styles.modalBackdrop} role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setProjectsOpen(false); }}>
        <section className={styles.projectsModal} role="dialog" aria-modal="true" aria-label="Astra AI projects">
          <button type="button" className={styles.modalClose} onClick={() => setProjectsOpen(false)}><X size={18} /></button>
          <div className={styles.modalBrand}><span><Briefcase size={18} weight="fill" /></span>Astra Projects</div>
          <h2>Keep important work organized</h2>
          <p className={styles.projectsLead}>Open a project to give new chats shared Project Memory, decisions and progress. Standalone chats remain separate.</p>
          <form className={styles.projectForm} onSubmit={createProject}>
            <input value={projectName} onChange={(event) => setProjectName(event.target.value)} placeholder="Project name" minLength={3} required />
            <input value={projectDescription} onChange={(event) => setProjectDescription(event.target.value)} placeholder="Short description (optional)" />
            <button type="submit" disabled={projectSaving}>{projectSaving ? "Creating..." : "Create project"}</button>
          </form>
          {projectError ? <div className={styles.authError}>{projectError}</div> : null}
          <div className={styles.projectList}>
            {projectsLoading ? <p>Loading projects...</p> : projects.length ? projects.map((project) => <article key={project.id}>
              <div><strong>{project.name}</strong><span>{project.status.replaceAll("_", " ")} · {project.task_count} tasks</span></div>
              <small>{project.description || "No description yet."}</small>
              <button type="button" className={styles.projectOpenButton} onClick={() => startProjectChat(project)} disabled={activeProject?.id === project.id}>
                {activeProject?.id === project.id ? "Active project" : "Open project"}
              </button>
            </article>) : <p>No projects yet. Create your first project above.</p>}
          </div>
        </section>
      </div> : null}

      {microphoneNotice ? <div className={styles.modalBackdrop} role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setMicrophoneNotice(null); }}>
        <section className={styles.featureModal} role="dialog" aria-modal="true" aria-label={microphoneNotice.title}>
          <button type="button" className={styles.modalClose} onClick={() => setMicrophoneNotice(null)}><X size={18} /></button>
          <div className={styles.modalBrand}><span><Microphone size={18} weight="fill" /></span>Astra Voice</div>
          <h2>{microphoneNotice.title}</h2>
          <p>{microphoneNotice.body}</p>
          <div className={styles.permissionActions}>
            <button type="button" className={styles.secondaryAction} onClick={() => setMicrophoneNotice(null)}>Not now</button>
            <button type="button" className={styles.authSubmit} onClick={() => void retryMicrophonePermission()}>Retry microphone</button>
          </div>
        </section>
      </div> : null}

      {featureNotice ? <div className={styles.modalBackdrop} role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setFeatureNotice(null); }}>
        <section className={styles.featureModal} role="dialog" aria-modal="true" aria-label={featureNotice.title}>
          <button type="button" className={styles.modalClose} onClick={() => setFeatureNotice(null)}><X size={18} /></button>
          <div className={styles.modalBrand}><span><Sparkle size={18} weight="fill" /></span>Astra AI</div>
          <h2>{featureNotice.title}</h2>
          <p>{featureNotice.body}</p>
          <div className={styles.permissionActions}>{featureNotice.premium ? <button type="button" className={styles.secondaryAction} onClick={() => setFeatureNotice(null)}>Not now</button> : null}<button type="button" className={styles.authSubmit} onClick={() => { const premium = featureNotice.premium; setFeatureNotice(null); if (premium) setPricingOpen(true); }}>{featureNotice.premium ? "View upgrade plans" : "Got it"}</button></div>
        </section>
      </div> : null}

      {pricingOpen ? <div className={styles.modalBackdrop} role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setPricingOpen(false); }}>
        <section className={styles.pricingModal} role="dialog" aria-modal="true" aria-label="Astra AI plans">
          <button type="button" className={styles.modalClose} onClick={() => setPricingOpen(false)}><X size={18} /></button>
          <div className={styles.modalBrand}><span><Sparkle size={18} weight="fill" /></span>Astra AI</div>
          <h2>Plans that grow with you</h2>
          <p className={styles.pricingLead}>Choose a monthly plan and pay securely with PayPal or an eligible international debit/credit card.</p>
          {config?.turnstile_enabled && sessionStatus === "authenticated" && !paypalPrepared ? <div className={styles.securityChallenge}><div ref={turnstileContainerRef} /><small>Complete the security check once before opening checkout.</small></div> : null}
          {checkoutPlan && paypalPrepared ? <div className={styles.paypalCheckoutPanel}>
            <div className={styles.paypalCheckoutHeader}>
              <div><span>Secure monthly checkout</span><h3>{checkoutPlan.name} · {(paypalPrepared.price_cents / 100).toLocaleString("en-US", { style: "currency", currency: paypalPrepared.currency })}/month</h3></div>
              <button type="button" onClick={() => { setCheckoutPlan(null); setPaypalPrepared(null); setPaypalSdkConfig(null); setCheckoutMessage(""); }} aria-label="Close checkout"><X size={18} /></button>
            </div>
            <p>{checkoutMessage}</p>
            <div className={styles.paypalButtonGroup}>
              <div ref={paypalWalletRef} />
              <div ref={paypalCardRef} />
            </div>
            {cardCheckoutEligible === false ? <small>Debit/credit card availability is decided securely by PayPal for each buyer and country. PayPal checkout remains available.</small> : <small>PayPal account is not required when PayPal offers the debit/credit card option to the buyer.</small>}
            <div className={styles.paypalTrustRow}><span>Verified webhook activation</span><span>Encrypted payment setup</span><span>No card data stored by Astra</span></div>
          </div> : null}
          <div className={styles.planGrid}>{(config?.plans ?? []).map((plan) => {
            const current = account?.workspace.plan_code === plan.code;
            const free = plan.code === "astra_free";
            const buttonLabel = free
              ? current ? "Current free plan" : "Start Free"
              : current
                ? "Current plan"
                : checkoutBusy === plan.code
                  ? "Preparing secure checkout..."
                  : sessionStatus !== "authenticated"
                    ? "Get Started"
                    : plan.upgrade_available
                      ? plan.code === "astra_pro"
                        ? "Upgrade to Pro"
                        : plan.code === "astra_max"
                          ? "Upgrade to Max"
                          : "Start Business OS"
                      : "Temporarily unavailable";
            return <article key={plan.code}>
              <span className={styles.planIcon}><Sparkle size={30} /></span><h3>{plan.name}</h3><p>{plan.description}</p><strong>{plan.display_price}</strong>
              <button
                type="button"
                onClick={() => void startPayPalCheckout(plan)}
                disabled={(free || current || !plan.upgrade_available || Boolean(checkoutBusy) || Boolean(config?.turnstile_enabled && sessionStatus === "authenticated" && !securityToken)) && sessionStatus === "authenticated"}
              >{buttonLabel}</button>
              <ul><li><CheckCircle size={14} /> {plan.credits_label}</li>{plan.features.map((feature) => <li key={feature}><CheckCircle size={14} /> {feature}</li>)}</ul>
            </article>;
          })}</div>
          <div className={styles.businessUpsell}><Buildings size={30} /><div><strong>Need the full company operating system?</strong><p>Business OS includes CRM, workforce, Company Brain, finance, marketing, builders, approvals and governed AI employees.</p></div><button type="button" onClick={() => void openBusinessOs()}>{account?.businessWorkspaces.length ? "Open Business OS" : "Business OS plan"}</button></div>
        </section>
      </div> : null}
    </main>
  );
}

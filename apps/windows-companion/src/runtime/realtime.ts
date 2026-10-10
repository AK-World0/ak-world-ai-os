import WebSocket from "ws";
import { RECONNECT_MAX_MS, RECONNECT_MIN_MS, realtimeUrl } from "./config";
import type {
  CommandAck,
  CommandResult,
  CompanionStatus,
  DeviceCommandEvent,
  DeviceNotificationEvent,
  NotificationAck,
  StoredIdentity,
} from "./types";
import { executeDeviceAction } from "./actions";
import { CommandExecutionGate } from "./execution-gate";
import { parseDeviceNotificationEvent } from "./notifications";

type StatusListener = (status: CompanionStatus, error?: string) => void;
type NotificationListener = (event: DeviceNotificationEvent) => Promise<boolean> | boolean;

export class RealtimeClient {
  private socket: WebSocket | null = null;
  private heartbeatTimer: NodeJS.Timeout | null = null;
  private reconnectTimer: NodeJS.Timeout | null = null;
  private reconnectMs = RECONNECT_MIN_MS;
  private stopped = true;
  private sessionId: string | null = null;
  private heartbeatIntervalSeconds = 20;
  private executionQueue: Promise<void> = Promise.resolve();
  private readonly displayedNotificationIds = new Set<string>();

  constructor(
    private readonly identity: StoredIdentity,
    private readonly secret: string,
    private readonly onStatus: StatusListener,
    private readonly onNotification: NotificationListener = async () => false,
    private readonly executionGate = new CommandExecutionGate(),
  ) {}

  start(): void {
    this.stopped = false;
    this.connect();
  }

  stop(): void {
    this.stopped = true;
    this.sessionId = null;
    if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.heartbeatTimer = null;
    this.reconnectTimer = null;
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify({ type: "disconnect" }));
    }
    this.socket?.close();
    this.socket = null;
    this.onStatus("offline");
  }

  private connect(): void {
    if (this.stopped) return;
    this.onStatus("connecting");
    const socket = new WebSocket(realtimeUrl(this.identity.apiBaseUrl), {
      headers: { "X-AK-Device-Secret": this.secret },
      handshakeTimeout: 15_000,
      maxPayload: 16_384,
    });
    this.socket = socket;

    socket.on("open", () => {
      this.reconnectMs = RECONNECT_MIN_MS;
    });

    socket.on("message", (raw) => {
      void this.handleMessage(raw.toString());
    });

    socket.on("close", (code, reason) => {
      this.clearHeartbeat();
      if (this.stopped) return;
      const text = reason.toString();
      if (code === 4401) {
        this.stopped = true;
        this.onStatus("error", "Device credential was rejected or revoked.");
        return;
      }
      this.onStatus("offline", text || `Realtime closed (${code}).`);
      this.scheduleReconnect();
    });

    socket.on("error", (error) => {
      this.onStatus("error", error.message);
    });
  }

  private scheduleReconnect(): void {
    if (this.stopped || this.reconnectTimer) return;
    const delay = this.reconnectMs;
    this.reconnectMs = Math.min(RECONNECT_MAX_MS, this.reconnectMs * 2);
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.connect();
    }, delay);
  }

  private send(payload: CommandAck | CommandResult | NotificationAck | Record<string, unknown>): void {
    if (this.socket?.readyState !== WebSocket.OPEN) return;
    this.socket.send(JSON.stringify(payload));
  }

  private clearHeartbeat(): void {
    if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
    this.heartbeatTimer = null;
  }

  private startHeartbeat(): void {
    this.clearHeartbeat();
    const milliseconds = Math.max(5, this.heartbeatIntervalSeconds) * 1000;
    this.heartbeatTimer = setInterval(() => {
      this.send({ type: "heartbeat", presence_state: "idle" });
    }, milliseconds);
  }

  private async handleMessage(raw: string): Promise<void> {
    let message: any;
    try {
      message = JSON.parse(raw);
    } catch {
      return;
    }

    if (message?.type === "presence.ready") {
      this.sessionId = typeof message.session_id === "string" ? message.session_id : null;
      this.heartbeatIntervalSeconds = Number(message.heartbeat_interval_seconds || 20);
      this.startHeartbeat();
      this.onStatus("online");
      this.send({ type: "heartbeat", presence_state: "idle" });
      return;
    }

    const notificationEvent = parseDeviceNotificationEvent(message);
    if (notificationEvent) {
      const deliveryId = notificationEvent.payload.delivery_id;
      const sendAck = () => this.send({ type: "notification.ack", delivery_id: deliveryId, notification_id: notificationEvent.payload.notification_id, displayed: true, note: "Windows Executive Companion displayed the OS notification.", protocol_version: 1 });
      if (this.displayedNotificationIds.has(deliveryId)) { sendAck(); return; }
      let displayed = false;
      try { displayed = await this.onNotification(notificationEvent); } catch { displayed = false; }
      if (displayed) {
        this.displayedNotificationIds.add(deliveryId);
        if (this.displayedNotificationIds.size > 500) {
          const oldest = this.displayedNotificationIds.values().next().value;
          if (typeof oldest === "string") this.displayedNotificationIds.delete(oldest);
        }
        sendAck();
      }
      return;
    }

    if (message?.type !== "device.command" || !message.payload?.command_id) return;
    const event = message as DeviceCommandEvent;
    const ticket = this.executionGate.ticket();

    this.executionQueue = this.executionQueue.then(async () => {
      if (this.stopped || this.socket?.readyState !== WebSocket.OPEN) return;
      if (!this.executionGate.allows(ticket)) {
        this.send({
          type: "command.ack", command_id: event.payload.command_id,
          accepted: false, note: "Emergency Stop revoked local execution.",
        });
        return;
      }

      if (!event.payload.ack_required || event.payload.protocol_version !== 1) {
        this.send({
          type: "command.ack",
          command_id: event.payload.command_id,
          accepted: false,
          note: "Unsupported command protocol.",
        });
        return;
      }

      const leasePromise = this.waitForExecutionLease(event.payload.command_id);
      this.send({
        type: "command.ack",
        command_id: event.payload.command_id,
        accepted: true,
        note: "Windows Companion V1 accepted command for local policy evaluation.",
      });

      // The server grants a single execution lease by returning command.state execute=true.
      // Actual execution is deferred until that state message arrives.
      const lease = await leasePromise;
      if (!lease || this.stopped) return;
      if (!this.executionGate.allows(ticket)) {
        this.send({
          type: "command.result", command_id: event.payload.command_id,
          outcome: "failed", result: {},
          verification: { verified: false, method: "emergency_stop_revoked_lease" },
          error_message: "Emergency Stop revoked local execution before the action started.",
        });
        return;
      }

      const leasedSessionId = this.sessionId;
      const authorizeGUI = async () => {
        if (!leasedSessionId || this.sessionId !== leasedSessionId || this.stopped || !this.executionGate.allows(ticket)) return false;
        try {
          const response = await fetch(`${this.identity.apiBaseUrl}/device-voice/gui/${event.payload.command_id}/lease`, {
            method: "POST", headers: { "X-AK-Device-Secret": this.secret, "content-type": "application/json" },
            body: JSON.stringify({ session_id: leasedSessionId }), signal: AbortSignal.timeout(3000),
          });
          if (!response.ok) return false;
          const data = await response.json() as { allowed?: boolean };
          return data.allowed === true && this.sessionId === leasedSessionId;
        } catch { return false; }
      };
      const result = await executeDeviceAction(event, () => !this.stopped && this.executionGate.allows(ticket) &&
        this.socket?.readyState === WebSocket.OPEN && Date.now() < new Date(event.payload.expires_at).getTime(), authorizeGUI);
      this.send({
        type: "command.result",
        command_id: event.payload.command_id,
        outcome: result.outcome,
        result: result.result,
        verification: result.verification,
        error_message: result.errorMessage,
      });
    }).catch((error) => {
      this.onStatus("error", error instanceof Error ? error.message : "Command queue failed.");
    });
  }

  private waitForExecutionLease(commandId: string): Promise<boolean> {
    return new Promise((resolve) => {
      const socket = this.socket;
      if (!socket) return resolve(false);

      const timeout = setTimeout(() => {
        socket.off("message", listener);
        resolve(false);
      }, 10_000);

      const listener = (raw: WebSocket.RawData) => {
        try {
          const message = JSON.parse(raw.toString());
          if (message?.type === "command.state" && message.command_id === commandId) {
            clearTimeout(timeout);
            socket.off("message", listener);
            resolve(message.status === "acknowledged" && message.execute === true);
          }
        } catch {
          // Ignore unrelated malformed frames here; main handler owns diagnostics.
        }
      };
      socket.on("message", listener);
    });
  }
}


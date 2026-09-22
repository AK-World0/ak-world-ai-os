import type { DeviceNotificationEvent } from "./types";

const PRIORITIES = new Set(["P1", "P2", "P3", "P4"]);
function cleanText(value: unknown, max: number): string | null {
  if (typeof value !== "string") return null;
  const clean = value.replace(/\s+/g, " ").trim();
  return clean ? clean.slice(0, max) : null;
}

export function parseDeviceNotificationEvent(input: unknown): DeviceNotificationEvent | null {
  if (!input || typeof input !== "object") return null;
  const message = input as Record<string, unknown>;
  if (message.type !== "notification.deliver") return null;
  const raw = message.payload;
  if (!raw || typeof raw !== "object") return null;
  const payload = raw as Record<string, unknown>;
  const deliveryId = cleanText(payload.delivery_id, 100);
  const notificationId = cleanText(payload.notification_id, 100);
  const category = cleanText(payload.category, 80);
  const priority = cleanText(payload.priority, 8);
  const title = cleanText(payload.title, 160);
  const body = cleanText(payload.message, 1200);
  const createdAt = cleanText(payload.created_at, 80);
  const stage = Number(payload.escalation_stage);
  if (!deliveryId || !notificationId || !category || !priority || !PRIORITIES.has(priority) || !title || !body || !createdAt || !Number.isInteger(stage) || stage < 0 || payload.ack_required !== true || payload.protocol_version !== 1) return null;
  return { type: "notification.deliver", payload: { delivery_id: deliveryId, notification_id: notificationId, category, priority: priority as "P1"|"P2"|"P3"|"P4", title, message: body, escalation_stage: stage, created_at: createdAt, ack_required: true, protocol_version: 1 } };
}

export function notificationDisplayText(event: DeviceNotificationEvent) {
  return { title: `${event.payload.priority} • ${event.payload.title}`, body: event.payload.message };
}

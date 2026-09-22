export type CompanionStatus =
  | "unpaired"
  | "offline"
  | "connecting"
  | "online"
  | "error";

export interface StoredIdentity {
  deviceKey: string;
  deviceId?: string;
  tenantId?: string;
  secretPrefix?: string;
  apiBaseUrl: string;
  createdAt: string;
}

export interface PairingClaim {
  pairingToken: string;
  displayName?: string;
}

export interface PairingClaimResult {
  device_id: string;
  tenant_id: string;
  status: string;
  device_secret: string;
  secret_prefix: string;
}

export interface DeviceCommandEvent {
  type: "device.command";
  payload: {
    command_id: string;
    action_type: string;
    capability: string;
    risk_level: string;
    payload: Record<string, unknown>;
    correlation_id?: string | null;
    expires_at: string;
    dispatch_attempt: number;
    ack_required: true;
    protocol_version: number;
  };
}

export interface CommandAck {
  type: "command.ack";
  command_id: string;
  accepted: boolean;
  note?: string;
}

export interface DeviceNotificationEvent {
  type: "notification.deliver";
  payload: {
    delivery_id: string;
    notification_id: string;
    category: string;
    priority: "P1" | "P2" | "P3" | "P4";
    title: string;
    message: string;
    escalation_stage: number;
    created_at: string;
    ack_required: true;
    protocol_version: 1;
  };
}

export interface NotificationAck {
  type: "notification.ack";
  delivery_id: string;
  notification_id: string;
  displayed: true;
  note?: string;
  protocol_version: 1;
}

export interface CommandResult {
  type: "command.result";
  command_id: string;
  outcome: "success" | "failed" | "cancelled";
  result?: Record<string, unknown>;
  verification?: Record<string, unknown>;
  error_message?: string;
}

export interface ActionExecutionResult {
  outcome: "success" | "failed" | "cancelled";
  result: Record<string, unknown>;
  verification: Record<string, unknown>;
  errorMessage?: string;
}

export interface CompanionSnapshot {
  status: CompanionStatus;
  paired: boolean;
  deviceId?: string;
  tenantId?: string;
  secretPrefix?: string;
  apiBaseUrl: string;
  lastError?: string;
  lastConnectedAt?: string;
  autostart: boolean;
}

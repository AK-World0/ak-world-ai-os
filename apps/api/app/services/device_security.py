from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass


PAIRING_TOKEN_BYTES = 32
DEVICE_SECRET_BYTES = 48


@dataclass(frozen=True)
class CapabilitySpec:
    code: str
    category: str
    risk_level: str
    approval_required: bool
    description: str


DEVICE_CAPABILITIES: dict[str, CapabilitySpec] = {
    item.code: item
    for item in (
        CapabilitySpec("device.screen.read", "read", "P1", False, "Read the visible screen after explicit device authorization."),
        CapabilitySpec("device.notifications.read", "read", "P1", False, "Read authorized operating-system notifications."),
        CapabilitySpec("device.microphone.use", "read", "P1", False, "Use the microphone while the companion is actively listening."),
        CapabilitySpec("device.camera.use", "read", "P2", False, "Use the camera only when explicitly invoked and authorized."),
        CapabilitySpec("device.clipboard.read", "read", "P1", False, "Read clipboard content when required for an owner task."),
        CapabilitySpec("device.clipboard.write", "write", "P2", False, "Write owner-approved content to the clipboard."),
        CapabilitySpec("device.apps.launch", "execute", "P1", False, "Open an installed application."),
        CapabilitySpec("device.browser.control", "execute", "P2", False, "Control an authorized browser session."),
        CapabilitySpec("device.keyboard.control", "execute", "P2", False, "Type into the active authorized application."),
        CapabilitySpec("device.pointer.control", "execute", "P2", False, "Control pointer actions in an authorized application."),
        CapabilitySpec("device.files.read", "read", "P1", False, "Read owner-authorized local files."),
        CapabilitySpec("device.files.write", "write", "P2", False, "Create or modify owner-authorized local files."),
        CapabilitySpec("device.files.delete", "delete", "P3", True, "Delete local files only after governed approval."),
        CapabilitySpec("device.commands.execute", "execute", "P3", True, "Execute governed local commands only after approval."),
        CapabilitySpec("device.system.settings", "execute", "P3", True, "Change system settings only after approval."),
        CapabilitySpec("external.email.send", "publish", "P3", True, "Send external email only after policy/approval checks."),
        CapabilitySpec("external.whatsapp.send", "publish", "P3", True, "Send WhatsApp messages only after policy/approval checks."),
        CapabilitySpec("external.publish", "publish", "P3", True, "Publish external content only after approval."),
        CapabilitySpec("external.purchase", "purchase", "P4", True, "Initiate purchases only with explicit owner approval."),
    )
}


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_pairing_token() -> str:
    return "pair_" + secrets.token_urlsafe(PAIRING_TOKEN_BYTES)


def new_device_secret() -> str:
    return "dvc_" + secrets.token_urlsafe(DEVICE_SECRET_BYTES)


def secret_prefix(value: str) -> str:
    return value[:16]

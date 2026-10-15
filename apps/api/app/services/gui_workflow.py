"""Strict counterpart to the Windows scoped UIA plan validator."""
from __future__ import annotations

import re

_BUTTON = re.compile(r"^(num[0-9]Button|plusButton|minusButton|multiplyButton|divideButton|equalButton|clearButton|decimalSeparatorButton)$")


def validate_gui_plan(payload: dict) -> set[str]:
    steps = payload.get("steps")
    if set(payload) != {"steps"} or not isinstance(steps, list) or not 1 <= len(steps) <= 20:
        raise ValueError("GUI plan requires 1-20 scoped steps")
    capabilities = {"device.commands.execute"}
    for step in steps:
        if isinstance(step, dict) and step.get("app") == "browser":
            from app.services.browser_workflow import validate_browser_step
            capabilities.update(validate_browser_step(step))
            continue
        if not isinstance(step, dict) or set(step) - {"app", "pid", "process_start_ms", "window_title", "operation", "automation_id", "control_type", "text"}:
            raise ValueError("Invalid GUI step")
        if (step.get("app") not in {"notepad", "calculator", "paint", "explorer", "word", "excel", "powerpoint", "edge", "chrome"} or
                type(step.get("pid")) is not int or not 1 <= step["pid"] <= 2147483647 or
                type(step.get("process_start_ms")) is not int or not 1 <= step["process_start_ms"] <= 9007199254740991 or
                not isinstance(step.get("window_title"), str) or not 1 <= len(step["window_title"]) <= 512 or
                step.get("operation") not in {"inspect", "focus", "read", "set_value", "invoke"}):
            raise ValueError("Invalid GUI scope")
        if "automation_id" in step and (not isinstance(step["automation_id"], str) or
                not re.fullmatch(r"[A-Za-z0-9_.:-]{0,100}", step["automation_id"])):
            raise ValueError("Invalid control identifier")
        if "control_type" in step and step["control_type"] not in {"Edit", "Document", "Button", "Text"}:
            raise ValueError("Invalid control type")
        operation = step["operation"]
        if operation in {"read", "set_value", "invoke"} and not step.get("control_type"):
            raise ValueError("Exact control type required")
        if operation == "set_value":
            if (step["app"] != "notepad" or step["control_type"] != "Edit" or
                    not isinstance(step.get("text"), str) or len(step["text"].encode()) > 2000):
                raise ValueError("Only bounded Notepad Edit values may be changed")
            capabilities.add("device.keyboard.control")
        elif "text" in step:
            raise ValueError("Unexpected GUI text")
        if operation == "invoke":
            if (step["app"] != "calculator" or step["control_type"] != "Button" or
                    not _BUTTON.fullmatch(step.get("automation_id", ""))):
                raise ValueError("Only calculator arithmetic buttons may be invoked")
            capabilities.add("device.pointer.control")
        if operation == "focus":
            capabilities.add("device.pointer.control")
        if operation in {"inspect", "read"}:
            capabilities.add("device.screen.read")
    return capabilities


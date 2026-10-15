import pytest
from app.services.gui_workflow import validate_gui_plan

@pytest.mark.parametrize("app", ["explorer", "word", "excel", "powerpoint", "edge", "chrome"])
def test_extended_scopes_are_read_only(app):
    step = dict(app=app, pid=44, process_start_ms=1800000000000, window_title="Owner window", operation="read", control_type="Document")
    assert "device.screen.read" in validate_gui_plan({"steps": [step]})
    with pytest.raises(ValueError):
        validate_gui_plan({"steps": [dict(step, operation="set_value", control_type="Edit", text="send")]})
    with pytest.raises(ValueError):
        validate_gui_plan({"steps": [dict(step, operation="invoke", control_type="Button", automation_id="sendButton")]})

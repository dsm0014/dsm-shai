"""Local fix to upstream Hermes v0.23.1, applied at image build. Drop it once upstream tags API requests correctly.

A message sent through the API server (Open WebUI) runs as an internal event, so it was stored with
display_kind="internal_notification". Compaction skips such rows when it looks for the request in progress, and restated
the user's PREVIOUS question as the active one (2027-01-01: a new question got the old answer, twice).
Real background notifications carry INTERNAL_NOTIFICATION_FOOTER and keep the tag.
"""
import pathlib

PATH = pathlib.Path("/opt/hermes/gateway/response_filters.py")
OLD = '    if getattr(event, "internal", False) or getattr(event, "_heartbeat_session_id", None):\n'
NEW = '''    if not getattr(event, "_heartbeat_session_id", None) and _is_api_request(event):
        return None
''' + OLD
HELPER = '''def _is_api_request(event: Any) -> bool:
    """A person's request through the API server, not a self-injected notification (dsm-shai patch)."""
    from gateway.run_notifications import INTERNAL_NOTIFICATION_FOOTER
    from gateway.session_api_turn import api_execution
    text = (getattr(event, "text", None) or "")
    return api_execution.get() is not None and not str(text).rstrip().endswith(INTERNAL_NOTIFICATION_FOOTER)


def display_kind_for_event('''

source = PATH.read_text()
for old in (OLD, "def display_kind_for_event("):
    assert source.count(old) == 1, "upstream changed, review this patch: %r" % old
PATH.write_text(source.replace(OLD, NEW).replace("def display_kind_for_event(", HELPER))

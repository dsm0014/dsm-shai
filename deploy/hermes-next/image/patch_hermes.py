"""Local fixes to upstream Hermes v1.1.3, applied at image build. Each one fails the build when upstream changes.

1. API questions survive compaction (carried over from the 0.23.1 image, still needed). A message sent through the API server runs as
   an internal event and is stored with display_kind="internal_notification". 1.1.3 now adds {"presentation": "user"} beside it, and
   uses that for display and for empty replies, but compaction (_find_inflight_user_task -> is_real_user_message) still skips the row
   and restates the PREVIOUS question as the one in progress. check_patch.py reproduces it. A delegated task is an API message, so
   this would make a long task restart an old one.
2. The emergency commands work while Hermes is paused. `hermes pause` lets only built-in slash commands through, so /gpu on or /fix
   (commands of the dsm-control plugin) would be refused exactly when they are needed.
"""
import pathlib

ROOT = pathlib.Path("/opt/hermes")


def patch(path, *changes):
    target = ROOT / path
    source = target.read_text()
    for old, new in changes:
        assert source.count(old) == 1, "upstream changed, review this patch: %s: %r" % (path, old)
        source = source.replace(old, new)
    target.write_text(source)


INTERNAL = '    if getattr(event, "internal", False) or getattr(event, "_heartbeat_session_id", None):\n'
API_CHECK = '''    if not getattr(event, "_heartbeat_session_id", None) and _is_api_request(event):
        return None
'''
API_HELPER = '''def _is_api_request(event: Any) -> bool:
    """A person's request through the API server, not a self-injected notification (dsm-shai patch)."""
    from gateway.run_notifications import INTERNAL_NOTIFICATION_FOOTER
    from gateway.session_api_turn import api_execution
    if api_execution.get() is None or identity_producer(getattr(event, "message_id", None)) in NOTICE_PRODUCERS:
        return False
    if (getattr(event, "metadata", None) or {}).get(PRESENTATION_KEY) == NOTICE_PRESENTATION:
        return False
    return not str(getattr(event, "text", None) or "").rstrip().endswith(INTERNAL_NOTIFICATION_FOOTER)


def display_kind_for_event('''
patch("gateway/response_filters.py", (INTERNAL, API_CHECK + INTERNAL), ("def display_kind_for_event(", API_HELPER))

ESTOP = '''                if _resolve_estop_cmd(_estop_cmd) is not None:
                    return True
'''
ESTOP_PLUGIN = '''                from hermes_cli.plugins import registered_plugin_command as _dsm_plugin_command
                if _dsm_plugin_command(_estop_cmd) in {"dsm-status", "dsm-pause", "dsm-undo", "fix", "gpu"}:
                    return True  # dsm-shai patch: emergency commands are control traffic
'''
patch("gateway/run_inbound.py", (ESTOP, ESTOP + ESTOP_PLUGIN))

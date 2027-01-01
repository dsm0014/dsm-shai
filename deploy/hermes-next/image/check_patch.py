"""Run at image build: both local patches do what patch_hermes.py says. With UNPATCHED=1, prove that upstream still needs patch 1."""
import inspect
import os
from types import SimpleNamespace

from agent.compaction.context_compressor import ContextCompressor
from gateway.response_filters import display_kind_for_event, display_metadata_for_event
from gateway.run_notifications import INTERNAL_NOTIFICATION_FOOTER
from gateway.session_api_turn import api_execution


def event(text, **extra):
    return SimpleNamespace(text=text, internal=True, metadata={}, **extra)


def in_progress(ev):
    """The question compaction would restate, for a transcript whose newest user row is this event, still unanswered."""
    row = {"role": "user", "content": ev.text}
    kind, meta = display_kind_for_event(ev), display_metadata_for_event(ev)
    row.update({"display_kind": kind} if kind else {}, **({"display_metadata": meta} if meta else {}))
    messages = [{"role": "user", "content": "old question"}, {"role": "assistant", "content": "old answer"}, row,
                {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]},
                {"role": "tool", "content": "x", "tool_call_id": "1"}]
    return ContextCompressor._find_inflight_user_task(messages)["content"]


token = api_execution.set({})
if os.environ.get("UNPATCHED"):
    assert in_progress(event("new question")) == "old question", "upstream fixed this: drop patch 1"
    print("patch 1 is still needed: compaction restates the old question")
    raise SystemExit(0)
assert in_progress(event("new question")) == "new question"
assert display_kind_for_event(event("a job finished\n\n" + INTERNAL_NOTIFICATION_FOOTER)) == "internal_notification"
assert display_kind_for_event(event("done", message_id='["cron", "x"]')) == "internal_notification"
api_execution.reset(token)
assert display_kind_for_event(event("new question")) == "internal_notification"  # not an API request

from gateway.run_inbound import GatewayInboundMixin  # noqa: E402

assert "dsm-status" in inspect.getsource(GatewayInboundMixin._hm_estop_turn_allowed)
print("patch ok")

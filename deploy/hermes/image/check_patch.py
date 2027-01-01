"""Run at image build: the patched Hermes keeps the newest API question as the request in progress."""
from types import SimpleNamespace

from agent.context_compressor import ContextCompressor
from gateway.response_filters import display_kind_for_event
from gateway.run_notifications import INTERNAL_NOTIFICATION_FOOTER
from gateway.session_api_turn import api_execution


def event(text):
    return SimpleNamespace(text=text, internal=True, metadata={})


def in_progress(question, kind):
    new = {"role": "user", "content": question}
    if kind:
        new["display_kind"] = kind
    messages = [{"role": "user", "content": "old question"}, {"role": "assistant", "content": "old answer"}, new,
                {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]},
                {"role": "tool", "content": "x", "tool_call_id": "1"}]
    return ContextCompressor._find_inflight_user_task(messages)["content"]


notice = "a job finished\n\n" + INTERNAL_NOTIFICATION_FOOTER
assert display_kind_for_event(event("new question")) == "internal_notification"  # not an API request
token = api_execution.set({})
assert display_kind_for_event(event("new question")) is None
assert display_kind_for_event(event(notice)) == "internal_notification"
assert in_progress("new question", display_kind_for_event(event("new question"))) == "new question"
api_execution.reset(token)
print("patch ok")

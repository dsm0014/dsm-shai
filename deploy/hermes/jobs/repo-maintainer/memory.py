"""The maintainer's record of each outcome in OpenViking, over its MCP endpoint. Best effort: memory being down never fails a run."""
import json, os, urllib.request
import lib


def ov_url():
    return os.environ.get("SWARM_OPENVIKING_MCP", "http://openviking.openviking.svc:1933/mcp")


def _rpc_reply(body, rid):
    """The JSON-RPC reply with id `rid`, from a body that is server-sent events or plain JSON."""
    for line in body.splitlines():
        if line.strip().startswith("data:"):
            try:
                msg = json.loads(line.strip()[5:])
            except ValueError:
                continue
            if isinstance(msg, dict) and msg.get("id") == rid:
                return msg
    return json.loads(body)


def openviking_call(name, arguments, timeout=30):
    """One tool call on OpenViking's MCP endpoint (initialize, initialized, tools/call). Returns the call's result object.
    Raises OSError or ValueError on any transport or protocol failure."""
    url, key = ov_url(), os.environ.get("OPENVIKING_KEY", "")

    def rpc(method, params, sid=None, rid=None):
        h = {"X-API-Key": key, "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if sid:
            h["Mcp-Session-Id"] = sid
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if rid is not None:
            msg["id"] = rid
        with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(msg).encode(), headers=h), timeout=timeout) as r:
            return r.headers.get("Mcp-Session-Id"), r.read().decode()
    sid, _ = rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "repo-maintainer", "version": "1"}}, rid=1)
    rpc("notifications/initialized", {}, sid)
    _, body = rpc("tools/call", {"name": name, "arguments": arguments}, sid, rid=2)
    msg = _rpc_reply(body, 2)
    if "error" in msg:
        raise ValueError("openviking %s: JSON-RPC error" % name)
    return msg.get("result") or {}


def remember_exchange(user, assistant):
    """Store one two-message exchange in OpenViking (MCP `remember`; a one-line remember extracts nothing). Returns True only when
    the server reports no error. Never raises: OpenViking being down must not fail a run. Text is redacted and bounded first."""
    if not os.environ.get("OPENVIKING_KEY"):
        return False
    msgs = [{"role": "user", "content": lib.redact(user)[:1500]}, {"role": "assistant", "content": lib.redact(assistant)[:1500]}]
    try:
        return openviking_call("remember", {"messages": msgs}).get("isError") is False
    except Exception:  # best effort by design: any failure is recorded as not remembered
        return False

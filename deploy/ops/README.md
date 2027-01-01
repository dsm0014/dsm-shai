# ops: free a stuck model slot (spec 22)

In Open WebUI pick the model `ops` and send one word:

| Command | Effect |
|---|---|
| `status` | Is the model busy, are the pods ready, and what timed out or was refused in the last 15 minutes |
| `free` | Restart Hermes, then Ollama. All model work stops |
| `help` | List the commands |

From WSL, in the repo: `make slot-status` and `make slot-free`.

## When a chat seems stuck

1. Send `status`. "busy" with a rising token count means the model is still writing, which can be fine.
2. "idle" while your chat still shows nothing means the reply was lost. Resend it.
3. To stop the work, send `free`, wait about a minute, and resend.

## Why a restart

The stop button in Open WebUI does not reach Hermes or Ollama (seen 2027-01-01: Ollama kept writing for minutes after the client dropped), and Ollama has no cancel call. `free` loses running chats and any swarm or nightly job in the Hermes pod. A maintainer or OpenViking call in flight gets an error.

## Access

Only LiteLLM may connect (mesh policy), and only the `open-webui` key may use the model. The service account can read pods and logs in `hermes`, `litellm` and `ollama`, and patch the `hermes` and `ollama` deployments. It never replies with prompt text.

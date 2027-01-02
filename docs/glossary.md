# Glossary

- **ambient mesh**: Network layer that handles service-to-service traffic for the stack without per-app configuration.
- **Flux**: GitOps tool that reconciles cluster state from the repository.
- **Haiku wrapper**: claude-haiku.sh, the only way to call Claude Haiku: through the Claude Code CLI on the owner's subscription, from the Hermes pod only, with a daily call cap and a disabled kill switch.
- **Hermes**: The agent runtime this repository's specs and tasks are built around.
- **LiteLLM**: Proxy that gives a single OpenAI-compatible interface across multiple LLM providers.
- **merge**: Maintainer mode that merges automated pull requests the reviewer approves and make test passes.
- **[needs-owner]**: Label marking a task that is blocked until the repository owner makes a decision or provides access.
- **observe**: Maintainer mode that only comments on automated pull requests and never merges.
- **OpenViking**: Context and memory store used by agents to persist and retrieve working knowledge.
- **realm**: The dsm-realm web page (namespace hermes, realm.localhost) that draws the automated work as villages, one per repository, and can send a few fixed commands through a spool the executor reads.
- **repo maintainer**: The repo-maintainer CronJob (every 15 minutes) that reviews automated pull requests with Haiku, runs make test, merges or closes them, and marks a task [needs-owner] after three closed attempts.
- **SOPS**: Mozilla tool for encrypting secrets in files so they can be stored in version control.
- **Squid egress proxy**: Outbound proxy through which cluster or worker traffic to external hosts is routed and filtered.
- **[swarm]**: Task-list marker for a small task that an automated worker may do. The maintainer's gates read it; nothing picks it up by itself since the swarm was removed (spec 28 step 2).
- **swarm**: The removed engine (specs 13, 14 and 19) that did `[swarm]` tasks. The name lives on in the `swarm/` branch prefix, the `swarm` label and `SWARM_ALLOWED_REPOS`.

## Unlinked terms

Every term is defined in the list above.

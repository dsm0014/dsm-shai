# Glossary

- **ambient mesh**: Network layer that handles service-to-service traffic for the stack without per-app configuration.
- **auto_queue**: Maintainer setting (per repository in repos.yaml) that lets a maintainer pull request add the [swarm] marker to short tasks naming one to three small existing files.
- **Flux**: GitOps tool that reconciles cluster state from the repository.
- **Haiku wrapper**: claude-haiku.sh, the only way to call Claude Haiku: through the Claude Code CLI on the owner's subscription, from the Hermes pod only, with a daily call cap and a disabled kill switch.
- **Hermes**: The agent runtime this repository's specs and tasks are built around.
- **LiteLLM**: Proxy that gives a single OpenAI-compatible interface across multiple LLM providers.
- **merge**: Maintainer mode that merges swarm pull requests the reviewer approves and make test passes.
- **merge-and-run**: Maintainer mode that merges like merge and then starts the next repo-work task.
- **[needs-owner]**: Label marking a task that is blocked until the repository owner makes a decision or provides access.
- **observe**: Maintainer mode that only comments on swarm pull requests and never merges.
- **OpenViking**: Context and memory store used by agents to persist and retrieve working knowledge.
- **orchestrator**: Agent that splits a larger task into steps, assigns them to workers, and collects results.
- **[swarm]**: Task-list marker: the swarm may pick this task; a local model writes the file and Haiku steps in after two closed attempts.
- **[swarm-skill]**: Task-list marker like [swarm], but Haiku writes the file from the first attempt; [swarm-skill:NAME] also gives Haiku a claude-specter skill's text as instructions.
- **realm**: The dsm-realm web page (namespace hermes, realm.localhost) that draws the swarm as villages, one per repository, and can send a few fixed commands through a spool the executor reads.
- **repo maintainer**: The repo-maintainer CronJob (every 30 minutes) that reviews swarm pull requests with Haiku, runs make test, merges or closes them, and marks a task [needs-owner] after three closed attempts.
- **repo-work**: Work performed directly against repository files, such as editing docs, code, or specs.
- **SOPS**: Mozilla tool for encrypting secrets in files so they can be stored in version control.
- **Squid egress proxy**: Outbound proxy through which cluster or worker traffic to external hosts is routed and filtered.
- **swarm**: A set of workers coordinated by an orchestrator to complete a larger body of work in parallel.
- **worker**: A single agent instance that executes one assigned step of a task.

## Unlinked terms

- **ambient mesh**
- **auto_queue**
- **Flux**
- **Haiku wrapper**
- **Hermes**
- **LiteLLM**
- **merge**
- **merge-and-run**
- **[needs-owner]**
- **observe**
- **OpenViking**
- **orchestrator**
- **realm**
- **repo maintainer**
- **repo-work**
- **SOPS**
- **Squid egress proxy**
- **[swarm]**
- **[swarm-skill]**
- **swarm**
- **worker**

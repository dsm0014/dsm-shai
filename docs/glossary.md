# Glossary

- **ambient mesh**: Network layer that handles service-to-service traffic for the stack without per-app configuration.
- **auto_queue**: Mechanism that automatically queues eligible tasks for a worker to pick up.
- **Flux**: GitOps tool that reconciles cluster state from the repository.
- **Haiku wrapper**: Thin wrapper that invokes a Claude Haiku model for lightweight worker calls.
- **Hermes**: The agent runtime this repository's specs and tasks are built around.
- **LiteLLM**: Proxy that gives a single OpenAI-compatible interface across multiple LLM providers.
- **merge**: Combining a finished branch or change into the target branch.
- **merge-and-run**: Merging a change and then immediately executing the affected job or workflow.
- **[needs-owner]**: Label marking a task that is blocked until the repository owner makes a decision or provides access.
- **observe**: Read-only step where a worker inspects state and reports findings without changing anything.
- **OpenViking**: Context and memory store used by agents to persist and retrieve working knowledge.
- **orchestrator**: Agent that splits a larger task into steps, assigns them to workers, and collects results.
- **realm**: Named isolated environment or deployment scope in which specs and workloads run.
- **repo maintainer**: Person or agent responsible for reviewing, accepting, or closing changes to the repository.
- **repo-work**: Work performed directly against repository files, such as editing docs, code, or specs.
- **SOPS**: Mozilla tool for encrypting secrets in files so they can be stored in version control.
- **Squid egress proxy**: Outbound proxy through which cluster or worker traffic to external hosts is routed and filtered.
- **[swarm]**: Label marking a task that is performed as part of a multi-worker swarm run.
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
- **swarm**
- **worker**

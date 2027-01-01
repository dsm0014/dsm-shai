# dsm-shai operations. `make help` lists the targets. Everything here wraps kubectl, flux, systemd and the scripts/
# directory; nothing is installed or changed beyond what the target says.
SHELL       := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

NIGHTLY := /opt/jobs/nightly-specter/run.sh
STATE   := /opt/data/nightly-specter
SWARM   := /opt/jobs/swarm/run.sh
SWSTATE := /opt/data/swarm
MAINT   := /opt/jobs/repo-maintainer/run.sh
MSTATE  := /opt/data/maintainer
# Run a command in the Hermes container. The pod prints a harmless "install out of sync" line; hide it.
# The Hermes pod, resolved on each use. Not deploy/hermes: the maintainer CronJob pods share its label, so kubectl can pick one (scripts/hermes-pod.sh).
HERMES_POD = $(shell bash scripts/hermes-pod.sh 2>/dev/null)
HERMES  = kubectl -n hermes exec $(HERMES_POD) -c hermes --
QUIET   = 2>&1 | grep -v 'install out of sync' || true

# A task is passed to the pod through the environment, so quotes and $ in it cannot break the command line.
export TASK
export REASON
export CONFIRM
export REPO
export CHECK
export SWARM_ORCHESTRATOR
export SWARM_HAIKU_PARALLEL

.PHONY: check help start stop status verify mesh-enrolment mesh-enrolment-fix hermes-task hermes-pause hermes-resume \
        slot-status slot-free claude-haiku-preflight swarm-preflight swarm-plan swarm-run swarm-status swarm-stop swarm-skills-sync swarm-test maint-preflight maint-plan maint-run maint-status maint-stop maint-suspend maint-resume maint-test nightly-preflight nightly-dry-run nightly-run nightly-status test

help: ## List the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/^([a-z-]+):.*## /\1\t/' | awk -F'\t' '{printf "  %-18s %s\n", $$1, $$2}'

# ---- cluster -----------------------------------------------------------------------------------------------------
start: ## Start k3s and wait for the node (needs sudo)
	@# Docker Desktop mounts a 9p path with a space ("Program Files") at /Docker/host; the unescaped space gives
	@# /proc/mounts a 7-field line and the kubelet crash-loops ("wrong number of fields"). Unmount it first.
	@if awk 'NF!=6 {found=1} END {exit !found}' /proc/mounts; then \
		echo "Unmounting Docker Desktop's /Docker/host (breaks the kubelet's /proc/mounts parsing)"; \
		sudo umount /Docker/host; \
	fi
	sudo systemctl start k3s
	@echo "Waiting for the API server..."
	@timeout 180 sh -c 'until kubectl get nodes >/dev/null 2>&1; do sleep 3; done' || { echo "API server did not come up: journalctl -u k3s -n 50"; exit 1; }
	kubectl wait --for=condition=Ready node --all --timeout=180s
	@$(MAKE) --no-print-directory status
	@echo "After a restart, pods ztunnel did not enrol may hang: run 'make mesh-enrolment' (read-only) and 'make mesh-enrolment-fix' (see deploy/istio/README.md, 'Restart recovery')."

mesh-enrolment: ## Spec 08: list ambient pods that ztunnel did not enrol since it restarted (read-only)
	bash scripts/mesh-enrolment.sh

mesh-enrolment-fix: ## Spec 08: delete the pods listed by mesh-enrolment so their controllers recreate them (PVCs kept)
	bash scripts/mesh-enrolment.sh --apply

stop: ## Stop k3s and every container, frees the GPU (asks first; YES=1 skips; needs sudo)
	@if [ "$(YES)" != "1" ]; then read -r -p "Stop k3s and ALL workloads (Ollama, Hermes, everything)? [y/N] " a; [ "$$a" = y ] || { echo aborted; exit 1; }; fi
	sudo /usr/local/bin/k3s-killall.sh

status: ## Node, Flux stages and any pod that is not Running or Completed
	@echo "k3s: $$(systemctl is-active k3s || true)"
	@kubectl get nodes
	@flux get kustomizations
	@kubectl get pods -A --no-headers | grep -vE 'Running|Completed' || echo "all pods Running or Completed"

verify: ## Run the host checks (scripts/30-verify.sh)
	scripts/30-verify.sh

# ---- model slots (spec 22) ---------------------------------------------------------------------------------------
slot-status: ## Spec 22: is the model busy, and what failed in the last 15 minutes
	@kubectl -n ops exec deploy/ops -- python3 -I /opt/ops/ops.py status

slot-free: ## Spec 22: stop all model work (restarts Hermes, then Ollama)
	@kubectl -n ops exec deploy/ops -- python3 -I /opt/ops/ops.py free

# ---- Hermes ------------------------------------------------------------------------------------------------------
hermes-task: ## One-off task for Hermes: make hermes-task TASK="what to do"
	@test -n "$$TASK" || { echo 'usage: make hermes-task TASK="what to do"'; exit 2; }
	@$(HERMES) env "TASK=$$TASK" sh -c 'exec hermes -z "$$TASK"' $(QUIET)

hermes-pause: ## Emergency stop: no new Hermes turns or cron runs (REASON="why")
	@$(HERMES) hermes pause --reason "$${REASON:-paused with make}" $(QUIET)

hermes-resume: ## Lift the emergency stop
	@$(HERMES) hermes resume $(QUIET)

# ---- nightly specter job (spec 11) -------------------------------------------------------------------------------
nightly-preflight: ## Check the job's tools and state directory in the pod
	@$(HERMES) bash $(NIGHTLY) --preflight $(QUIET)

nightly-dry-run: ## Start a dry run in the pod, in the background (nothing pushed or merged); see nightly-status
	@$(HERMES) sh -c 'mkdir -p $(STATE) && ( nohup bash $(NIGHTLY) --dry-run > $(STATE)/dry-run.log 2>&1 & ) ; sleep 2; echo "dry run started; log: $(STATE)/dry-run.log"' $(QUIET)

nightly-run: ## Real run: opens and may MERGE pull requests in the target repo (needs CONFIRM=1)
	@test "$(CONFIRM)" = "1" || { echo "This opens and may merge PRs in NIGHTLY_REPO. Re-run with CONFIRM=1."; exit 2; }
	@$(HERMES) bash $(NIGHTLY) $(QUIET)

nightly-status: ## Is it running, last audit entries, digest, metrics
	@$(HERMES) sh -c 'pgrep -f "[o]rchestrate.py" >/dev/null && echo "RUNNING" || echo "not running"; echo "--- audit (last 3)"; tail -3 $(STATE)/audit.jsonl | cut -c1-400; echo "--- digest"; tail -5 $(STATE)/digest.log; echo "--- metrics"; cat $(STATE)/metrics.prom 2>/dev/null | grep -v "^#" || true' $(QUIET)

# ---- swarm (spec 13) ---------------------------------------------------------------------------------------------
# TASK is a name under deploy/hermes/jobs/ (default swarm-example; resolves to /opt/jobs/<name>/task.yaml in the pod) or a path to a task YAML.
swarm-preflight: ## Spec 13: tools, state dir, Haiku wrapper, chat reachability, Haiku daily cap
	@$(HERMES) bash $(SWARM) --preflight $(QUIET)

swarm-plan: ## Spec 13 dry run: print the plan for TASK (default swarm-example); no worker call, spends nothing
	@t="$${TASK:-swarm-example}"; [ -f "deploy/hermes/jobs/$$t/task.yaml" ] || t="swarm-$$t"; \
	 if [ -f "deploy/hermes/jobs/$$t/task.yaml" ]; then f="/opt/jobs/$$t/task.yaml"; \
	 else echo "usage: make swarm-plan TASK=<name under deploy/hermes/jobs/, with or without the swarm- prefix>"; exit 2; fi; \
	 $(HERMES) env "SWARM_ORCHESTRATOR=$$SWARM_ORCHESTRATOR" bash $(SWARM) "$$f" --dry-run $(QUIET)

swarm-run: ## Spec 13: run TASK (default swarm-example) in the pod in the background, log under /opt/data/swarm
	@t="$${TASK:-swarm-example}"; [ -f "deploy/hermes/jobs/$$t/task.yaml" ] || t="swarm-$$t"; \
	 if [ -f "deploy/hermes/jobs/$$t/task.yaml" ]; then f="/opt/jobs/$$t/task.yaml"; \
	 else echo "usage: make swarm-run TASK=<name under deploy/hermes/jobs/, with or without the swarm- prefix>"; exit 2; fi; \
	 $(HERMES) env "SWARM_ORCHESTRATOR=$$SWARM_ORCHESTRATOR" "SWARM_HAIKU_PARALLEL=$$SWARM_HAIKU_PARALLEL" "F=$$f" "N=$$t" sh -c 'mkdir -p $(SWSTATE) && ( nohup bash $(SWARM) "$$F" > "$(SWSTATE)/$$N.log" 2>&1 & ); sleep 2; echo "started; log: $(SWSTATE)/$$N.log"' $(QUIET)

swarm-status: ## Spec 13: running or not, last audit entries, digest, metrics, Haiku calls used today
	@$(HERMES) sh -c 'pgrep -f "[s]warm.py" >/dev/null && echo "RUNNING" || echo "not running"; echo "--- audit (last 3)"; tail -3 $(SWSTATE)/audit.jsonl 2>/dev/null | cut -c1-400; echo "--- digest"; tail -5 $(SWSTATE)/digest.log 2>/dev/null; echo "--- metrics"; grep -hv "^#" $(SWSTATE)/metrics.prom 2>/dev/null; echo "--- haiku calls today: $$(cat /opt/data/claude-haiku/calls-$$(date +%F) 2>/dev/null || echo 0) of $${CLAUDE_HAIKU_DAILY_CALLS:-200}"' $(QUIET)

swarm-stop: ## Spec 13: stop the running swarm (SIGTERM; the task lock is released on exit); hermes-pause is the emergency stop
	@$(HERMES) sh -c 'pkill -TERM -f "[s]warm.py" && echo "stop signal sent" || echo "no swarm running"' $(QUIET)

swarm-skills-sync: ## Spec 19: refresh the cached skills repo (SWARM_SKILLS_REPO) in the pod; SKILL=<name> also checks that skill loads
	@if [ -n "$(SKILL)" ]; then $(HERMES) python3 -I /opt/jobs/swarm/skills.py --show "$(SKILL)" $(QUIET); else $(HERMES) python3 -I /opt/jobs/swarm/skills.py --sync $(QUIET); fi

swarm-test: ## Spec 13: offline swarm tests (fake gateway and wrapper, no cluster needed)
	sh deploy/hermes/jobs/swarm/tests/run_tests.sh

# ---- repo maintainer (spec 16) -----------------------------------------------------------------------------------
# REPO=<owner/name> picks one repository from the config (default: all of them). A repo not in the allowlists exits 2.
maint-preflight: ## Spec 16: tools, state dir, token, and that every configured repo passes both allowlists
	@$(HERMES) bash $(MAINT) --preflight $(QUIET)

maint-plan: ## Spec 16 dry run: list open PRs, run every gate and the review, print verdicts; no comment, merge or close
	@a=(); [ -z "$$REPO" ] || a=(--repo "$$REPO"); $(HERMES) bash $(MAINT) --plan "$${a[@]}" $(QUIET)

maint-run: ## Spec 16: one maintainer pass now (a repo in merge mode needs CONFIRM=1); REPO=<owner/name> for one repo
	@a=(); [ -z "$$REPO" ] || a=(--repo "$$REPO"); [ "$$CONFIRM" != "1" ] || a+=(--confirm); $(HERMES) bash $(MAINT) --manual "$${a[@]}" $(QUIET)

maint-status: ## Spec 16: CronJob state, running or not, last audit entries, digest, metrics
	@echo "cronjob: $$(kubectl -n hermes get cronjob repo-maintainer -o jsonpath='{.spec.schedule} suspend={.spec.suspend} last={.status.lastScheduleTime}' 2>/dev/null || echo missing)"
	@$(HERMES) sh -c 'pgrep -f "[m]aintain.py" >/dev/null && echo "RUNNING (manual pass)" || echo "no manual pass running"; echo "--- audit (last 3)"; tail -3 $(MSTATE)/audit.jsonl 2>/dev/null | cut -c1-500; echo "--- digest"; tail -6 $(MSTATE)/digest.log 2>/dev/null; echo "--- metrics"; grep -hv "^#" $(MSTATE)/metrics.prom 2>/dev/null' $(QUIET)

maint-stop: ## Spec 16: stop running maintainer passes (manual and CronJob pods); hermes-pause is the emergency stop
	@$(HERMES) sh -c 'pkill -TERM -f "[m]aintain.py" && echo "stop signal sent" || echo "no manual pass running"' $(QUIET)
	@kubectl -n hermes delete job -l app.kubernetes.io/name=repo-maintainer --ignore-not-found 2>&1 | head -5

maint-suspend: ## Spec 16: stop scheduling new maintainer passes (CronJob suspend=true)
	@kubectl -n hermes patch cronjob repo-maintainer -p '{"spec":{"suspend":true}}'

maint-resume: ## Spec 16: resume scheduling maintainer passes (CronJob suspend=false)
	@kubectl -n hermes patch cronjob repo-maintainer -p '{"spec":{"suspend":false}}'

maint-test: ## Spec 16: offline maintainer tests (fake GitHub API, gateway and wrapper; no cluster needed)
	sh deploy/hermes/jobs/repo-maintainer/tests/run_tests.sh

claude-haiku-preflight: ## Spec 12: is the Claude CLI and subscription token present in the pod (no call made)
	@$(HERMES) bash /opt/jobs/claude-haiku/claude-haiku.sh --preflight $(QUIET)

check: ## Run every repository check (scripts/check-*.sh and check-*.py); CHECK=<name fragment> runs a subset
	@bash scripts/check-all.sh $$CHECK

test: ## Run the offline tests and every repository check (no cluster needed; the repo maintainer runs this on each PR)
	bash scripts/check-all.sh
	python3 -I -m unittest discover -s scripts/tests -p 'test_*.py'
	python3 -I -m unittest discover -s deploy/litellm/tests -p 'test_*.py'
	python3 -I -m unittest discover -s deploy/ops/tests -p 'test_*.py'
	python3 -I -m unittest discover -s deploy/openviking/claude-gate/tests -p 'test_*.py'
	python3 -I -m unittest discover -s deploy/realm/tests -p 'test_*.py'
	python3 -I -m unittest discover -s deploy/hermes-next/tests -p 'test_*.py'
	python3 -I -m unittest discover -s deploy/hermes-next/seed/tests -p 'test_*.py'
	python3 -I -m unittest discover -s deploy/hermes-next/control/tests -p 'test_*.py'
	python3 -I -m unittest discover -s .claude/skills/ask-hermes/tests -p 'test_*.py'
	sh deploy/hermes/jobs/nightly-specter/tests/run_tests.sh
	sh deploy/hermes/jobs/swarm/tests/run_tests.sh
	sh deploy/hermes/jobs/repo-maintainer/tests/run_tests.sh
	python3 -I -m unittest discover -s deploy/hermes/jobs/claude-haiku/tests -p 'test_*.py' -v

# ---- realm (spec 17) ---------------------------------------------------------------------------------------------------
# Append to the root Makefile (after the variables above, which provide QUIET). The realm server is deployment realm in
# namespace hermes; its executor is the realm-exec container of the hermes pod. Run from the repo root.
REALM_EXEC = kubectl -n hermes exec $(HERMES_POD) -c realm-exec --
.PHONY: realm-status realm-logs realm-restart realm-test

realm-status: ## Spec 17: realm deployment and pods, executor heartbeat, last command results in the spool
	@kubectl -n hermes get deploy realm -o wide 2>&1 || echo "realm: not deployed"
	@kubectl -n hermes get pods -l app.kubernetes.io/name=realm 2>&1 || true
	@$(REALM_EXEC) sh -c 'echo "--- heartbeat"; cat /opt/data/realm/heartbeat.json 2>/dev/null || echo none; echo "--- last results"; ls -t /opt/data/realm/results 2>/dev/null | head -5' $(QUIET)

realm-logs: ## Spec 17: last 100 lines of the realm server and of the realm-exec executor
	@echo "--- realm server"; kubectl -n hermes logs deploy/realm -c realm --tail=100 2>&1 || true
	@echo "--- realm-exec (executor)"; kubectl -n hermes logs $(HERMES_POD) -c realm-exec --tail=100 2>&1 || true

realm-restart: ## Spec 17: restart the realm server (the executor restarts with the hermes pod: kubectl -n hermes rollout restart deploy/hermes)
	kubectl -n hermes rollout restart deploy/realm
	kubectl -n hermes rollout status deploy/realm --timeout=120s

realm-test: ## Spec 17: live smoke test in the realm pod (health 200; a command without the token refused with 403)
	kubectl -n hermes exec -i deploy/realm -c realm -- python3 -I - < deploy/realm/smoke.py

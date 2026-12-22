# Writing swarm tasks

This guide is for people who write tasks that the swarm picks up.

## Markers

- Tasks marked [swarm] are eligible for the swarm. A local model writes the file; after two closed attempts Haiku writes it instead.
- Tasks marked [swarm-skill] are eligible the same way, but Haiku writes the file from the first attempt. Use it for code and for tasks the local model failed.
- Tasks marked [swarm-skill:NAME] also hand Haiku the text of the skill NAME from the claude-specter repository as instructions. The skill is read, never run.
- Tasks marked [swarm-deploy] may also edit manifests and mesh or egress configuration.
- Tasks marked [needs-owner] are not picked. They wait for a human owner. The maintainer adds this marker after three closed attempts.

## What the picker reads

- The picker skips headings. Lines that begin with `#` are headings and are never picked up.
- Only task lines are picked up. A task line has this form:

```text
- [ ] [swarm] **Short title:** what to change, with `path` in backticks. Acceptance: `command`.
```

## Naming the target file

- Name the target file in backticks, and name no other file. Every backticked path in a task becomes an allowed path, so a second path would give the swarm access to that file too.
- Write the rest of the task without backticks. Only the target path and the acceptance command go in backticks.
- The acceptance command may refer only to the target file.

## What the worker and the reviewer see

The worker sees only the target file, never the rest of the repository, and the reviewer sees only the task and the diff. So write every fact the file needs into the task (exact text, names, numbers, function signatures), and never ask the worker to look something up, because it will guess and the reviewer will close the pull request.

## Order and dependencies

The picker takes the first eligible task in file order. A task whose bold title contains "after X" (for example "(S, after Margin calculator)") is skipped while any open task's title starts with X, so X must not be the start of the waiting task's own title. When a prerequisite is marked [needs-owner], everything after it waits, so write the prerequisite by hand or remove the waiting task.

## Size and change limits

- The target file must be under 24000 characters, so a worker can see it whole.
- A change that deletes more than half of the file is refused.
- A change that keeps under 70 percent of the file is refused.
- A change may touch at most six files and 300 changed lines.

## Paths the swarm never edits

The swarm may never edit any of the following. Do not write these paths in backticks in a task.

- The CI and workflow directories
- Secrets
- The CLAUDE.md file
- The task list itself
- The swarm's own code

## Pull requests

- Only one open swarm pull request is allowed at a time. If one is already open, wait for it to close before expecting a new task to be picked up.

## Acceptance checks

- Every task must state the exact acceptance check: a command that must exit 0.
- Put the command in backticks after the word Acceptance, as in the form above.
- Choose a command you have confirmed exits 0 on the file as it stands before the change.

## Examples

The examples below are shown in a code block. They are illustrations.

Good line:

```text
- [ ] [swarm] **Fix spelling in intro:** change "recieve" to "receive" in the first paragraph, with `docs/guide.md` in backticks. Acceptance: `grep -q "receive" docs/guide.md`.
```

Reason: It names one target file in backticks and gives an acceptance command that must exit 0.

Bad line:

```text
- [ ] [swarm] **Fix links:** update the broken links in `docs/a.md` and `docs/b.md`.
```

Reason: It names two backticked paths, which makes both files allowed, and it has no acceptance check.

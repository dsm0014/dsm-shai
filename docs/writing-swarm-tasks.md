# Writing swarm tasks

This guide is for people who write tasks that the swarm picks up.

## Markers

- Tasks marked [swarm] are eligible for the swarm.
- Tasks marked [needs-owner] are not picked. They wait for a human owner.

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

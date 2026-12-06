# Writing swarm tasks

This guide is for people who write tasks that the swarm picks up. Follow it so that your task is picked, done, and accepted.

## Markers

A task line marked `[swarm]` may be picked by the swarm. The swarm can do the work without help from the owner.

A task line marked `[needs-owner]` must not be picked by the swarm. The owner does that work by hand. Use this marker for anything the swarm should not touch.

## Headings the picker skips

The swarm's picker ignores certain headings. This guide does not list their exact names, because that list has not been confirmed here. To find the exact heading names, check the picker's code. Do not guess them. If a heading you expect to be read is skipped, check the picker's code before you rewrite the task.

## Target file

A task must name its target file in backticks. It must name only that one file.

Every backticked path in a task becomes an allowed path that the swarm may edit. So a task must never list extra backticked paths. This includes the acceptance check. If you mention another file in backticks anywhere in the task, the swarm may edit it.

## File size

The target file must be under 24000 characters. This lets a worker see the whole file at once.

A change is refused if it deletes more than half of the file. A change is also refused if it keeps under 70 percent of the file.

## Change limits

A task may change at most six files. A task may change at most 300 changed lines. A task that goes over either limit will be refused.

## Paths the swarm never edits

The swarm may never edit these:

- The CI and workflow directories.
- Secrets.
- CLAUDE.md.
- The task list itself.
- The swarm's own code.

A task aimed at any of these will be refused. If your change needs one of them, mark the task `[needs-owner]`.

## Pull requests

Only one open swarm pull request is allowed at a time. Tasks queue behind it. A new task will not start until the open pull request is resolved.

## Acceptance check

Every task must include an exact acceptance check. The check is a single command that must exit 0. Write it in the task line as `Check: `command` exits 0.`

The check must not name extra paths. A command that names a file path breaks the rule about target files. Use a command such as a make target, which names no path.

## Examples

Good task line:

```
- [ ] [swarm] **Fix intro wording:** shorten the first paragraph of `docs/guide.md` to two sentences. Check: `make docs-check` exits 0.
```

This is good because it names one target file in backticks, and its check is a make target that names no file path.

Bad task line:

```
- [ ] [swarm] **Tidy docs:** make the docs clearer.
```

This is bad because it names no file, has no acceptance check, and is too vague for a worker to know what to change or how to confirm it.

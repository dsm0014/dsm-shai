# Writing Swarm Tasks

This guide is for people who write tasks that the swarm will pick up. Read it before you add a task line. A task that breaks these rules will be skipped or refused.

## 1. Markers

A task line must start with the marker `[swarm]` to be eligible for the swarm. Without this marker, the picker does not consider the task.

A task marked `[needs-owner]` is for the repository owner. The swarm must skip it, even if it also has `[swarm]`. Use `[needs-owner]` for work that needs a decision, access, or judgment that only the owner can give.

Examples of marker use:

- A task that the swarm may pick starts with `[swarm]`.
- A task that only the owner may do starts with `[needs-owner]` and does not start with `[swarm]`.

## 2. Headings the picker skips

The picker ignores certain headings in the task list. Tasks under those headings are not picked.

**NOTE FOR MAINTAINER: The exact list of skipped headings has not been confirmed. The maintainer must confirm the list before anyone relies on this section. Until then, do not assume any particular heading is skipped or picked.**

When the list is confirmed, copy it into this section exactly as the maintainer gives it.

## 3. Name one target file

A task must name its target file. Put the path in backticks. Name only that one file.

Every backticked path in a task becomes an allowed path for the swarm to edit. If a task names two files, both become editable. If a task mentions a path in passing, that path also becomes editable. Keep the task text free of other file paths.

## 4. File size limit

The target file must be under 24000 characters. This lets a worker see the whole file at once.

A change is refused in either of these cases:

- The change deletes more than half of the file.
- The change leaves less than 70 percent of the file.

If you want to shrink a file a lot, split the work into several tasks or ask the owner with `[needs-owner]`.

## 5. Change limits

A single task may change at most six files. A single task may change at most 300 changed lines in total. A task that exceeds either limit is refused.

## 6. Paths the swarm may never edit

The swarm may never edit any of the following, even if a task names them:

- The CI and workflow directories.
- Secrets of any kind.
- The file CLAUDE.md.
- The task list itself.
- The swarm's own code.

Do not write tasks that ask for changes to these paths.

## 7. Concurrency

Only one open swarm pull request is allowed at a time. If a swarm pull request is already open, new swarm tasks wait until it is merged or closed. Do not expect a second task to start while the first is still open.

## 8. Acceptance check

Every task must state its exact acceptance check. The acceptance check is a command. The command must exit 0 for the task to count as done.

Write the command in full. Do not describe it in words. Do not write "run the tests." Write the exact command, such as `test -s path/to/file`.

## 9. Examples

The examples below show one good task line and one bad task line.

Good example. It starts with the `[swarm]` marker, names one target file in backticks, and includes an exact acceptance check that exits 0:

```
Example (good): [swarm] **Add FAQ entry (S):** add a short entry about renewal dates to `docs/faq.md`. Acceptance check: test -s docs/faq.md && grep -q "renewal" docs/faq.md
```

Bad example. It names two files, so both become editable, and it gives no exact acceptance check. It fails both the one-file rule and the acceptance check rule:

```
Example (bad): [swarm] **Update docs (M):** fix the wording in `docs/faq.md` and `docs/install.md`, then make sure everything looks right.
```

Why the bad example fails:

- It names two target files, `docs/faq.md` and `docs/install.md`. Both become allowed paths.
- It gives no exact acceptance check. "Make sure everything looks right" is not a command that exits 0.

## Acceptance check for this guide

This file must exist and must be under 24000 characters. The following command checks both and must exit 0:

```
test -s docs/writing-swarm-tasks.md && [ "$(wc -c < docs/writing-swarm-tasks.md)" -lt 24000 ]
```

"""Unit tests for pick_task (spec 14): which task line is eligible, why others are skipped, and how allowed paths are
derived. Pure functions, no subprocess, no fakes."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)
if PARENT not in sys.path:
    sys.path.insert(0, PARENT)
import pick_task


def _list(*lines):
    return "\n".join(lines) + "\n"


ELIGIBLE = "- [ ] [swarm] Rewrite the intro in `docs/a.md`"


class Pick(unittest.TestCase):
    def test_picks_first_eligible_task_with_file_list(self):
        md = _list("# Tasks", "", "- [ ] [swarm] Rewrite the intro in `docs/a.md`", "- [ ] [swarm] Fix `docs/b.md` too")
        task, skipped = pick_task.pick(md)
        self.assertEqual(task["line"], 3)
        self.assertEqual(task["files"], ["docs/a.md"])
        self.assertFalse(task["deploy"])
        self.assertEqual(skipped, [])
        self.assertIn("Rewrite the intro", task["text"])

    def test_first_in_file_order_wins_even_with_later_eligible_tasks(self):
        md = _list("- [ ] [swarm] First `one/x.py`", "- [ ] [swarm] Second `two/y.py`")
        task, _ = pick_task.pick(md)
        self.assertEqual(task["files"], ["one/x.py"])

    def test_unmarked_task_is_never_picked_and_not_listed_as_skipped(self):
        # Unmarked lines are the normal case in a task list; they are not digest noise, so they are not reported.
        md = _list("- [ ] Rewrite the intro in `docs/a.md`")
        task, skipped = pick_task.pick(md)
        self.assertIsNone(task)
        self.assertEqual(skipped, [])

    def test_started_task_is_skipped_with_reason(self):
        md = _list("- [~] [swarm] Half done `docs/a.md`", ELIGIBLE)
        task, skipped = pick_task.pick(md)
        self.assertEqual(task["line"], 2)
        self.assertEqual(skipped, [(1, "not unstarted")])

    def test_done_task_is_skipped(self):
        md = _list("- [x] [swarm] Finished `docs/a.md`")
        task, skipped = pick_task.pick(md)
        self.assertIsNone(task)
        self.assertEqual(skipped, [(1, "not unstarted")])

    def test_needs_owner_is_skipped_with_reason(self):
        md = _list("- [ ] [swarm] [needs-owner] Decide `docs/a.md`")
        task, skipped = pick_task.pick(md)
        self.assertIsNone(task)
        self.assertEqual(skipped, [(1, "needs-owner")])

    def test_items_under_excluded_headings_are_skipped(self):
        for heading in ("## Needs you at the machine", "## Proposed, not decided", "## Not planned",
                        "## NOT PLANNED (old)"):
            with self.subTest(heading=heading):
                md = _list(heading, "", "- [ ] [swarm] Do it `docs/a.md`")
                task, skipped = pick_task.pick(md)
                self.assertIsNone(task)
                self.assertEqual(skipped, [(3, "excluded heading")])

    def test_excluded_heading_does_not_leak_into_later_sections(self):
        md = _list("## Needs you at the machine", "- [ ] [swarm] Hidden `docs/a.md`", "## Open work",
                   "- [ ] [swarm] Visible `docs/b.md`")
        task, skipped = pick_task.pick(md)
        self.assertEqual(task["files"], ["docs/b.md"])
        self.assertEqual(skipped, [(2, "excluded heading")])

    def test_task_without_file_list_is_skipped_with_reason(self):
        md = _list("- [ ] [swarm] Improve the docs, no files named")
        task, skipped = pick_task.pick(md)
        self.assertIsNone(task)
        self.assertEqual(skipped, [(1, "no file list")])

    def test_swarm_deploy_marker_sets_deploy(self):
        md = _list("- [ ] [swarm-deploy] Add a limit to `deploy/foo/bar.yaml`")
        task, _ = pick_task.pick(md)
        self.assertTrue(task["deploy"])
        self.assertEqual(task["files"], ["deploy/foo/bar.yaml"])

    def test_unknown_marker_variant_is_skipped_as_bad_marker(self):
        md = _list("- [ ] [swarm-later] Do it `docs/a.md`")
        task, skipped = pick_task.pick(md)
        self.assertIsNone(task)
        self.assertEqual(skipped, [(1, "bad marker")])

    def test_allowed_paths_come_only_from_the_task_line(self):
        # Paths named elsewhere in the file (headings, other tasks, prose) never become allowed paths.
        md = _list("## Files `secret/other.py`", "Notes mention `evil/x.py`.", ELIGIBLE, "Trailing `zzz/q.py`.")
        task, _ = pick_task.pick(md)
        self.assertEqual(task["files"], ["docs/a.md"])

    def test_empty_task_list(self):
        self.assertEqual(pick_task.pick(""), (None, []))


class PathsIn(unittest.TestCase):
    def test_accepts_relative_paths_and_bare_make_files(self):
        self.assertEqual(pick_task.paths_in("edit `a/b.py` and `Makefile`"), ["a/b.py", "Makefile"])

    def test_rejects_commands(self):
        self.assertEqual(pick_task.paths_in("run `make test` to check"), [])

    def test_rejects_parent_traversal(self):
        self.assertEqual(pick_task.paths_in("`../x.py`"), [])
        self.assertEqual(pick_task.paths_in("`a/../b.py`"), [])

    def test_rejects_absolute_paths(self):
        self.assertEqual(pick_task.paths_in("`/etc/passwd`"), [])
        self.assertEqual(pick_task.paths_in("`/etc/hosts.conf`"), [])

    def test_rejects_urls(self):
        self.assertEqual(pick_task.paths_in("see `https://example.com/a.md`"), [])
        self.assertEqual(pick_task.paths_in("see `http://example.com/a/b.md`"), [])

    def test_never_returns_the_task_list_itself(self):
        self.assertEqual(pick_task.paths_in("tick it in `.specter/tasklist.md`"), [])
        self.assertEqual(pick_task.paths_in("`.specter/tasklist.md` and `docs/a.md`"), ["docs/a.md"])

    def test_rejects_wildcards_and_spaces(self):
        self.assertEqual(pick_task.paths_in("`docs/*.md`"), [])
        self.assertEqual(pick_task.paths_in("`docs/a file.md`"), [])

    def test_dedupes_and_keeps_order(self):
        self.assertEqual(pick_task.paths_in("`b/x.py` then `a/y.py` then `b/x.py`"), ["b/x.py", "a/y.py"])


class FormerGap(unittest.TestCase):
    def test_subsection_under_excluded_heading_is_still_excluded(self):
        # Engine gap (pick_task.py, pick(): `heading` is overwritten by any heading, so `### Sub` under
        # "## Needs you at the machine" makes an item count as not excluded). Spec 14 says anything under the
        # heading is never picked. Fixed: pick() now tracks the enclosing excluded section.
        md = _list("## Needs you at the machine", "### Hardware", "- [ ] [swarm] Plug in `docs/a.md`")
        task, skipped = pick_task.pick(md)
        self.assertIsNone(task)


class SkipsIneligibleToTheNextTask(unittest.TestCase):
    """An ineligible line is skipped and the picker goes on to the next proper swarm task."""

    def test_a_description_that_mentions_needs_owner_is_eligible(self):
        md = _list("- [ ] [swarm] **CI check, task list lint:** create `scripts/check-task-list.py`. Refuse a line that contains [needs-owner].")
        task, skipped = pick_task.pick(md)
        self.assertIsNotNone(task)
        self.assertEqual(skipped, [])

    def test_owner_tag_before_the_title_still_skips(self):
        md = _list("- [ ] [swarm] [needs-owner] **Decide:** change `docs/a.md`")
        task, skipped = pick_task.pick(md)
        self.assertIsNone(task)
        self.assertEqual(skipped, [(1, "needs-owner")])

    def test_skips_an_owner_item_and_picks_the_next_proper_one(self):
        md = _list("- [ ] [swarm] [needs-owner] **Decide:** change `docs/a.md`",
                   "- [ ] [swarm] **Fix intro:** rewrite `docs/b.md`.")
        task, skipped = pick_task.pick(md)
        self.assertEqual(task["line"], 2)
        self.assertEqual(skipped, [(1, "needs-owner")])

    def test_skips_a_finished_item_and_picks_the_next_proper_one(self):
        md = _list("- [x] [swarm] **Done:** change `docs/a.md`", "- [ ] [swarm] **Next:** rewrite `docs/b.md`.")
        task, skipped = pick_task.pick(md)
        self.assertEqual(task["line"], 2)
        self.assertEqual(skipped, [(1, "not unstarted")])


if __name__ == "__main__":
    unittest.main()


class SkillMarkers(unittest.TestCase):
    """[swarm-skill] and [swarm-skill:<name>] (spec 19): eligible like [swarm], routed to Haiku, the name read from the marker."""

    def pick(self, *lines):
        return pick_task.pick(_list("## Work", *lines))

    def test_named_skill_task(self):
        task, skipped = self.pick("- [ ] [swarm-skill:new-spec] **Spec for X:** write `specs/09-x.md`")
        self.assertEqual((task["files"], task["haiku_only"], task["skill"], task["deploy"]), (["specs/09-x.md"], True, "new-spec", False))

    def test_unnamed_skill_task_is_haiku_only_without_a_skill(self):
        task, _ = self.pick("- [ ] [swarm-skill] **Doc:** edit `docs/b.md`")
        self.assertEqual((task["haiku_only"], task["skill"]), (True, None))

    def test_plain_swarm_task_is_not_haiku_only(self):
        task, _ = self.pick(ELIGIBLE)
        self.assertEqual((task["haiku_only"], task["skill"]), (False, None))

    def test_bad_skill_names_are_skipped_as_a_bad_marker(self):
        for name in ("Bad_Name", "../x", "a" * 42, "-lead", ""):
            task, skipped = self.pick("- [ ] [swarm-skill:%s] **T:** edit `docs/b.md`" % name)
            self.assertIsNone(task, name)
            self.assertEqual(skipped[0][1], "bad marker", name)

    def test_the_usual_eligibility_rules_still_apply(self):
        for line in ("- [~] [swarm-skill:new-spec] **T:** edit `docs/b.md`", "- [ ] [needs-owner] [swarm-skill:new-spec] **T:** edit `docs/b.md`",
                     "- [ ] [swarm-skill:new-spec] **T:** no file named"):
            task, skipped = self.pick(line)
            self.assertIsNone(task, line)
        task, skipped = pick_task.pick(_list("## Needs you at the machine", "- [ ] [swarm-skill:new-spec] **T:** edit `docs/b.md`"))
        self.assertIsNone(task)
        self.assertEqual(skipped[0][1], "excluded heading")

    def test_order_is_file_order_across_marker_kinds(self):
        task, _ = self.pick("- [ ] [swarm] **A:** edit `docs/a.md`", "- [ ] [swarm-skill:new-spec] **B:** edit `docs/b.md`")
        self.assertEqual(task["files"], ["docs/a.md"])


    def test_a_directory_is_not_a_file(self):
        # a backticked directory (trailing slash) crashed a real run: open() on it raised IsADirectoryError
        self.assertEqual(pick_task.paths_in("tidy `.specter/policy/` and edit `docs/a.md`"), ["docs/a.md"])
        task, _ = self.pick("- [ ] [swarm] **A:** edit `.specter/policy/`")
        self.assertIsNone(task)


class WriteTargets(unittest.TestCase):
    """Only the files a task writes become worker steps. The etsy Margin calculator task named docs/golive-plan.md and
    .specter/market/etsy-fees.md as sources; the picker made them edit steps, and the worker replied with prose."""

    MARGIN = ("create the new file `scripts/margin.py`, a standard-library-only module with one pure function "
              "`price_for_margin(supplier_cost, shipping, target_margin, listing_fee=0.20, etsy_fee_rate=0.10, payment_rate=0.03, "
              "payment_flat=0.25)` that returns the price from the formula in `docs/golive-plan.md` section 4. Use the fee values in "
              "`.specter/policy/` and `.specter/market/etsy-fees.md` as the documented defaults and cite them.")

    def test_reference_only_paths_are_not_write_targets(self):
        self.assertEqual(pick_task.write_paths(self.MARGIN), ["scripts/margin.py"])

    def test_edit_verbs_pick_the_target(self):
        self.assertEqual(pick_task.write_paths("edit `Makefile` so the test target runs `python3 scripts/check-skills.py`"), ["Makefile"])
        self.assertEqual(pick_task.write_paths("Rewrite the intro in `docs/a.md`"), ["docs/a.md"])

    def test_without_any_verb_every_eligible_path_still_counts(self):
        self.assertEqual(pick_task.write_paths("Fix `docs/b.md` too"), ["docs/b.md"])
        self.assertEqual(pick_task.write_paths("Note `docs/a.md` and `docs/b.md`"), ["docs/a.md", "docs/b.md"])

    def test_pick_uses_write_targets_for_allowed_paths(self):
        md = "- [ ] [swarm] **Margin calculator (S):** " + self.MARGIN
        task, _ = pick_task.pick(md)
        self.assertEqual(task["files"], ["scripts/margin.py"])


class AfterDependencies(unittest.TestCase):
    """`(S, after X)` waits for X. claude-specter's "Run the spec lint" was picked while X (the spec index lint, needs-owner)
    was unfinished, so its make test edit named a script that did not exist (2026-12-10)."""

    def test_task_waiting_on_an_unfinished_task_is_skipped(self):
        md = _list("- [ ] [needs-owner] **Spec index lint (S, after the Makefile):** create `scripts/check-specs.py`",
                   "- [ ] [swarm] **Run the spec lint (S, after the spec index lint):** edit `Makefile`")
        task, skipped = pick_task.pick(md)
        self.assertIsNone(task)
        self.assertEqual(skipped[-1][0], 2)
        self.assertTrue(skipped[-1][1].startswith("waits on unfinished"))

    def test_task_proceeds_once_its_prerequisite_is_done(self):
        md = _list("- [x] [swarm] **Spec index lint (S):** create `scripts/check-specs.py`",
                   "- [ ] [swarm] **Run the spec lint (S, after the spec index lint):** edit `Makefile`")
        task, _ = pick_task.pick(md)
        self.assertEqual(task["line"], 2)
        self.assertEqual(task["files"], ["Makefile"])

    def test_later_task_is_picked_when_an_earlier_one_waits(self):
        md = _list("- [ ] [needs-owner] **Margin calculator (S):** create `scripts/margin.py`",
                   "- [ ] [swarm] **Margin tests (S, after Margin calculator):** create `tests/test_margin.py`",
                   "- [ ] [swarm] **Catalog schema (S):** create `docs/catalog-schema.md`")
        task, skipped = pick_task.pick(md)
        self.assertEqual(task["files"], ["docs/catalog-schema.md"])
        self.assertEqual(skipped[0][0], 2)

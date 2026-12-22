# Copyright (C) from 2022 The Play Framework Contributors <https://github.com/playframework>, 2011-2021 Lightbend Inc. <https://www.lightbend.com>

"""Run with python3 -m unittest discover -s tests. All GitHub requests are simulated."""
import contextlib
import io
import json
import os
import tempfile
import textwrap
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/delete-caches.yml"
SOURCE = textwrap.dedent(WORKFLOW.read_text().split("        run: |\n", 1)[1])
NOW = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
MAIN = "refs/heads/main"
STABLE = "refs/heads/3.0.x"
PR = "refs/pull/42/merge"
A, B, C = ("a" * 64, "b" * 64, "c" * 64)
SBT = f"sbt-build-v1-Linux-X64-docs-tests-v2-{A}-{B}"
DISK = "Linux-X64-java17.0.21.1-sbt-diskcache-1.5.3"


def ago(seconds):
    return (NOW - timedelta(seconds=seconds)).isoformat()


def cache(number, key=None, age=10800, *, used=None, version="v1", ref=MAIN):
    return dict(id=number, ref=ref, version=version, key=key or f"coursier-{number:064x}",
                created_at=ago(age), last_accessed_at=ago(age if used is None else used),
                size_in_bytes=1024)


def run(number=1, **overrides):
    record = dict(id=number, head_branch="topic", head_sha="a" * 40, head_repository={"id": 7},
                  event="pull_request", path=".github/workflows/build-test.yml",
                  pull_requests=[], status="completed", conclusion="success")
    return record | overrides


class Cleaner(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {
            "GH_TOKEN": "unused", "GITHUB_API_URL": "https://example.invalid",
            "GITHUB_REPOSITORY": "example/project", "GITHUB_EVENT_NAME": "schedule",
            "DEFAULT_BRANCH": "main", "GITHUB_SHA": "b" * 40, "GITHUB_REF_NAME": "main",
            "GITHUB_STEP_SUMMARY": os.devnull,
        }, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.w = {"__name__": "test"}
        exec(compile(SOURCE, str(WORKFLOW), "exec"), self.w)
        self.w["urlopen"] = Mock(side_effect=AssertionError("unexpected network call"))
        self.w["time"] = Mock()
        self.w["datetime"] = Mock(wraps=datetime)
        self.w["datetime"].now.return_value = NOW
        self.pr = dict(number=42, state="closed", merged_at=ago(10), closed_at=ago(10),
                       head=dict(sha="a" * 40, ref="topic", repo={"id": 7}),
                       base={"ref": "main"}, merge_commit_sha="b" * 40)
        self.checks = [run()]
        self.w["get"] = self.get
        self.entries = []

    def get(self, path, **params):
        if path == "pulls/42":
            return self.pr
        if path == "actions/caches":
            field = "actions_caches"
            rows = [c for c in self.entries if "ref" not in params or params["ref"] == c["ref"]]
        else:
            self.assertEqual(path, "actions/runs")
            field = "workflow_runs"
            rows = [r for r in self.checks if r["status"] == params["status"]]
        index = 100 * (params["page"] - 1)
        return {field: rows[index:index + 100], "total_count": len(rows)}

    def selected(self, rows, ref=MAIN, active=()):
        pr = self.pr if ref == PR else None
        choices = self.w["select"](ref, rows, pr, active, NOW)
        self.assertEqual(set(choices), {r["id"] for r in rows})
        return {i for i, (rule, _) in choices.items() if rule != "keep"}

    def process(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.w["main"]()
        return out.getvalue()

    def test_supported_families(self):
        for old, new in [
            (f"coursier-{A}", f"coursier-{B}"),
            (f"ns-{A}-coursier-extra-{A}", f"ns-{A}-coursier-extra-{B}"),
            (f"sbt-ivy2-cache-linux-x64-{A}", f"sbt-ivy2-cache-linux-x64-{B}"),
            (f"{DISK}-2026-12-14-{A}", f"{DISK}-2026-12-21-{A}"),
            (f"{DISK}-2026-12-14-{A}", f"{DISK}-2026-12-14-{B}"),
            (f"{SBT}-{C}-11-1", f"{SBT}-{C}-11-2"),
            (f"{SBT}-{B}-12-1", f"{SBT}-{C}-13-1"),
        ]:
            with self.subTest(key=old):
                self.assertEqual(self.selected([cache(1, old), cache(2, new, 60)]), {1})

    def test_group_boundaries(self):
        for key, changed in [
            (f"coursier-{A}", f"coursier-publish-{B}"),
            (f"ns-{A}-coursier-{A}", f"ns-{B}-coursier-{A}"),
            (f"coursier-task-matrix-{A}-{B}", f"coursier-task-matrix-{B}-{C}"),
            (f"sbt-ivy2-cache-linux-x64-{A}", f"sbt-ivy2-cache-linux-arm64-{B}"),
            (f"{DISK}-2026-12-14-{A}", f"{DISK.replace('java17', 'java21')}-2026-12-21-{B}"),
            (f"{DISK}-2026-12-14-{A}", f"{DISK.replace('1.5.3', '1.6.0')}-2026-12-14-{A}"),
            (f"{SBT}-{C}-11-1", f"{SBT.replace(A, B)}-{C}-11-2"),
            (f"{SBT}-{C}-11-1", f"{SBT.replace(B, C)}-{C}-11-2"),
            (f"{SBT}-{C}-11-1", f"{SBT.replace('docs-', '')}-{C}-11-2"),
        ]:
            with self.subTest(key=changed):
                self.assertFalse(self.selected([cache(1, key), cache(2, changed, 1)]))
        self.assertFalse(self.selected([cache(1), cache(2, age=1, version="v2")]))

    def test_unknown_formats_and_tags(self):
        for key in ("coursier-x", "gradle-test", "sbt-build-v2-unknown-1-2",
                    f"{DISK}-2026-12-14-invalid", "Linux-X64-sbt-runner-1.2.3",
                    f"play-published-local-jdk17-{A}", f"{SBT}-{A}-1-x"):
            self.assertIsNone(self.w["prefix"](key))
        for ref in ("refs/tags/1.0", "refs/pull/42/head", "refs/other"):
            self.assertFalse(self.selected([cache(1), cache(2, age=1)], ref))

    def test_keep_newest_and_last_used_including_ties(self):
        rows = [cache(1, used=7550), cache(2, used=7550), cache(3, age=8000),
                cache(4, age=8000), cache(5, age=9500)]
        self.assertEqual(self.selected(rows), {5})
        self.assertEqual(self.selected(list(reversed(rows))), {5})

    def test_idle_limit_checks_creation_and_access(self):
        rows = [cache(1, used=7200), cache(2, used=7199), cache(3, age=7199, used=9000),
                cache(4, age=7200), cache(5, age=1)]
        self.assertEqual(self.selected(rows), {1, 4})

    def test_open_pr_and_new_branch_only_prune_superseded_keys(self):
        self.pr.update(state="open", closed_at=None, merged_at=None)
        for ref in (PR, "refs/heads/4.0.x"):
            self.assertEqual(self.selected([cache(1), cache(2, age=1), cache(3, "other")], ref), {1})

    def test_open_pr_and_branches_are_separate(self):
        self.pr.update(state="open", closed_at=None, merged_at=None)
        self.entries = [cache(1), cache(2, age=60, ref=STABLE), cache(3, age=60, ref=PR)]
        output = self.process()
        self.assertIn("Open PRs: 1 caches", output)
        self.assertIn("Would delete 0 caches", output)

    def test_merged_pr_does_not_require_a_successful_check_or_existing_fork(self):
        self.entries = [cache(1, age=0, ref=PR)]
        self.pr["head"]["repo"] = None
        for checks in ([], [run(conclusion="failure")], [run(conclusion="cancelled")]):
            self.checks = checks
            self.assertIn("Would delete 1 caches", self.process())

    def test_sweep_cleans_just_closed_pr_as_soon_as_builds_finish(self):
        self.pr.update(merged_at=None, closed_at=ago(0))
        self.entries = [cache(1, "other", age=0, ref=PR)]
        for event in ("schedule", "workflow_dispatch"):
            os.environ["GITHUB_EVENT_NAME"] = event
            self.checks = [run(status="in_progress")]
            self.assertIn("Would delete 0 caches", self.process())
            self.checks = []
            self.assertIn('"rule": "closed"', self.process())
        os.environ["GITHUB_EVENT_NAME"] = "push"
        self.assertIn("Would delete 0 caches", self.process())

    def test_push_is_limited_to_the_merged_pr(self):
        os.environ["GITHUB_EVENT_NAME"] = "push"
        self.assertEqual(self.selected([cache(1)], PR), {1})
        self.assertFalse(self.selected([cache(1), cache(2, age=60)]))
        self.pr["base"]["ref"] = "2.9.x"
        self.assertFalse(self.selected([cache(1)], PR))
        self.pr["base"]["ref"] = "main"
        self.pr["merge_commit_sha"] = "d" * 40
        self.assertFalse(self.selected([cache(1)], PR))

    def test_stable_push_deletes_only_the_merged_pr_caches(self):
        os.environ.update(GITHUB_EVENT_NAME="push", GITHUB_REF_NAME="3.0.x")
        self.pr["base"]["ref"] = "3.0.x"
        self.entries = [cache(1, ref=STABLE), cache(2, age=1, ref=STABLE),
                        cache(3, ref=PR), cache(4, "other", ref=PR),
                        cache(5), cache(6, age=1)]
        self.w.update(dry_run=False, delete=Mock(return_value=True))
        self.checks = [run(conclusion="failure")]
        self.process()
        self.assertEqual([call.args[0] for call in self.w["delete"].call_args_list], [3, 4])

    def test_stable_push_leaves_busy_pr_for_the_next_sweep(self):
        os.environ.update(GITHUB_EVENT_NAME="push", GITHUB_REF_NAME="3.0.x")
        self.pr["base"]["ref"] = "3.0.x"
        self.entries = [cache(1, ref=PR)]
        self.checks = [run(status="queued")]
        self.assertIn("Would delete 0 caches", self.process())
        os.environ.update(GITHUB_EVENT_NAME="schedule", GITHUB_REF_NAME="main")
        self.checks = []
        self.assertIn("Would delete 1 caches", self.process())

    def test_stable_push_without_matching_merge_keeps_everything(self):
        os.environ.update(GITHUB_EVENT_NAME="push", GITHUB_REF_NAME="3.0.x")
        self.entries = [cache(1, ref=STABLE), cache(2, age=1, ref=STABLE), cache(3, ref=PR)]
        self.w.update(dry_run=False, delete=Mock(side_effect=AssertionError("unexpected deletion")))
        for base, sha in (("main", "b" * 40), ("3.0.x", "c" * 40)):
            self.pr.update(base={"ref": base}, merge_commit_sha=sha)
            self.assertIn("Planned 0 caches", self.process())

    def test_busy_and_fork_matching(self):
        for task in ("build-test", "publish", "dependency-graph"):
            for state in ("queued", "requested", "waiting", "pending", "in_progress"):
                self.checks = [run(path=f".github/workflows/{task}.yml", status=state)]
                active = self.w["active_runs"]()
                self.assertFalse(self.selected([cache(1)], PR, active))
                self.assertFalse(self.selected([cache(1), cache(2, age=1)], STABLE, active))
        busy = self.w["busy"]
        self.assertTrue(busy(PR, self.pr, [run(head_sha="c" * 40)]))
        self.assertTrue(busy(PR, self.pr, [run(head_branch="old", head_sha="d", pull_requests=[{"number": 42}])]))
        self.assertFalse(busy(PR, self.pr, [run(head_branch="other", head_sha="d")]))
        self.assertTrue(busy(STABLE, None, [run(pull_requests=[{"base": {"ref": "3.0.x"}}])]))
        self.assertTrue(busy(MAIN, None, [run(event="push", head_branch="3.0.x")]))
        self.assertFalse(busy(STABLE, None, [run(event="push", head_branch="main")]))

    def test_dry_run_inventory_is_complete_and_read_only(self):
        self.entries = [cache(i, ref=STABLE) for i in range(1, 202)] + [
            cache(202, age=1), cache(203, "##[warning]example\n::warning::test", ref=PR)]
        self.w["delete"] = Mock(side_effect=AssertionError("dry run attempted a deletion"))
        output = self.process()
        self.assertNotIn("##[warning]", output)
        self.assertNotIn("\n::warning::", output)
        rows = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
        self.assertEqual(len(rows), len(self.entries))
        self.assertEqual([r["id"] for r in rows if r["rule"] != "keep"], [203])
        self.assertIn("Would delete 1 caches", output)

    def test_batch_recheck_stops_if_pr_reopens(self):
        self.w["dry_run"] = False
        self.pr.update(merged_at=None)
        self.entries = [cache(i, key="unknown", ref=PR) for i in range(1, 42)]

        def remove(i):
            if i == 30:
                self.pr.update(state="open", closed_at=None, merged_at=None)
            return True

        self.w["delete"] = Mock(side_effect=remove)
        self.process()
        self.assertEqual(self.w["delete"].call_count, 30)

    def test_recheck_protects_active_recent_or_last_copy(self):
        original = [cache(1), cache(2, age=5)]
        choices = self.w["select"](MAIN, original, None, [], NOW)
        self.w["delete"] = Mock(side_effect=AssertionError("stale plan"))
        for self.entries in ([cache(1)], [cache(1, used=1), cache(2, age=5)], original):
            if self.entries == original:
                self.checks = [run(status="queued")]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(list(self.w["apply"](MAIN, {1: choices[1]})), [])

    def incomplete_listing(self, endpoint, after=0):
        deleted = []
        retries = []

        def partial(path, **params):
            if path == endpoint and len(deleted) >= after:
                field = "actions_caches" if path == "actions/caches" else "workflow_runs"
                retries.append(params["page"])
                return {"total_count": 5, field: []}
            return self.get(path, **params)

        def remove(i):
            deleted.append(i)
            return True

        self.w.update(get=partial, delete=remove)
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary"
            os.environ["GITHUB_STEP_SUMMARY"] = str(summary)
            output = self.process()
            report = summary.read_text()
        self.assertEqual(retries, [1, 1, 1])
        self.assertIn("::warning::Cleanup", output)
        self.assertEqual(output.count("::group::"), output.count("::endgroup::"))
        self.assertIn("after three attempts", report)
        self.assertEqual(len(deleted), after)
        return report

    def test_incomplete_listing_skips_the_whole_sweep(self):
        self.w["dry_run"] = False
        self.entries = [cache(1), cache(2, age=5), cache(3, ref=PR)]
        for path in ("actions/caches", "actions/runs"):
            with self.subTest(path=path):
                report = self.incomplete_listing(path)
                self.assertIn("Cleanup skipped", report)
                self.assertIn("Deleted 0 caches", report)
                self.assertNotIn("Planned", report)

    def test_dry_run_does_not_report_a_partial_plan(self):
        self.entries = [cache(1), cache(2, age=1)]
        report = self.incomplete_listing("actions/runs")
        self.assertIn("incomplete run listing", report)
        self.assertNotIn("Would delete", report)
        self.assertNotIn("Deleted", report)

    def test_incomplete_recheck_stops_remaining_batches_and_refs(self):
        self.w["dry_run"] = False
        self.entries = [dict(cache(i, ref=PR), size_in_bytes=2**20) for i in range(1, 42)]
        self.entries.extend([cache(42), cache(43, age=10)])
        for path in ("actions/caches", "actions/runs"):
            with self.subTest(path=path):
                report = self.incomplete_listing(path, after=30)
                self.assertIn("Cleanup stopped", report)
                self.assertIn("Planned 42 caches", report)
                self.assertIn("Deleted 30 caches (30.0 MiB)", report)

    def test_api_errors_still_fail_the_job(self):
        error = HTTPError("https://example.invalid", 403, "forbidden", {}, None)
        self.addCleanup(error.close)
        self.w["get"] = Mock(side_effect=error)
        with self.assertRaises(HTTPError):
            self.process()

    def test_incomplete_run_list_is_retried_before_deciding(self):
        # GitHub sometimes returns a nonzero count and no rows while jobs finish.
        partial = {"total_count": 5, "workflow_runs": []}
        complete = {"total_count": 1, "workflow_runs": [run(status="queued")]}
        self.w["get"] = Mock(side_effect=[partial, partial, complete])
        with contextlib.redirect_stdout(io.StringIO()):
            rows = self.w["pages"]("actions/runs", "workflow_runs", status="queued")
        self.assertEqual(rows, complete["workflow_runs"])
        self.assertEqual([c.args[0] for c in self.w["time"].sleep.call_args_list], [3, 10])

    def test_duplicate_ids_force_a_fresh_listing(self):
        partial = {"total_count": 1, "actions_caches": [cache(1), cache(1)]}
        complete = {"total_count": 1, "actions_caches": [cache(2)]}
        self.w["get"] = Mock(side_effect=[partial, complete])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.w["inventory"](), [cache(2)])

    def test_only_delete_by_id_and_ignore_only_404(self):
        for code in (404, 403):
            error = HTTPError("https://example.invalid", code, "test", {}, None)
            self.addCleanup(error.close)
            self.w["urlopen"].side_effect = error
            if code == 404:
                self.assertFalse(self.w["delete"](42))
            else:
                with self.assertRaises(HTTPError):
                    self.w["delete"](42)
            request = self.w["urlopen"].call_args.args[0]
            self.assertEqual(request.get_method(), "DELETE")
            self.assertEqual(request.full_url, "https://example.invalid/repos/example/project/actions/caches/42")


if __name__ == "__main__":
    unittest.main()

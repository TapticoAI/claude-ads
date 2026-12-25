import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import workflow_lint as wl  # noqa: E402


def run(text):
    return wl.check_text("w.yml", text)


class GuardTests(unittest.TestCase):
    def test_self_hosted_sequence_ok(self):
        a, m, b = run("jobs:\n  x:\n    runs-on: [self-hosted, tai-build-02]\n")
        self.assertEqual((a, m, b), ([], [], []))

    def test_self_hosted_with_hosted_looking_label_ok(self):
        a, m, b = run("jobs:\n  x:\n    runs-on: [self-hosted, ubuntu-latest-custom]\n")
        self.assertEqual((a, m, b), ([], [], []))

    def test_hosted_scalar_rejected(self):
        self.assertEqual(len(run("jobs:\n  x:\n    runs-on: ubuntu-latest\n")[2]), 1)

    def test_hosted_flow_mapping_rejected(self):
        self.assertEqual(len(run("jobs:\n  x: {runs-on: ubuntu-24.04, steps: []}\n")[2]), 1)

    def test_inline_job_mapping_rejected(self):
        self.assertEqual(len(run("jobs: {x: {runs-on: macos-14}}\n")[2]), 1)

    def test_indentless_sequence_rejected(self):
        text = "jobs:\n  x:\n    runs-on:\n    - ubuntu-22.04\n"
        self.assertEqual(len(run(text)[2]), 1)

    def test_labels_mapping_rejected(self):
        text = "jobs:\n  x:\n    runs-on:\n      labels: [windows-2022]\n"
        self.assertEqual(len(run(text)[2]), 1)

    def test_anchor_alias_rejected(self):
        text = "jobs:\n  a:\n    runs-on: &r ubuntu-latest\n  b:\n    runs-on: *r\n"
        self.assertEqual(len(run(text)[2]), 2)

    def test_expression_needs_exemption(self):
        text = "jobs:\n  x:\n    runs-on: ${{ matrix.os }}\n"
        self.assertEqual(len(run(text)[2]), 1)

    def test_expression_with_self_hosted_ok(self):
        text = "jobs:\n  x:\n    runs-on: [self-hosted, '${{ matrix.label }}']\n"
        self.assertEqual(run(text), ([], [], []))

    def test_unknown_label_needs_exemption(self):
        self.assertEqual(len(run("jobs:\n  x:\n    runs-on: ubuntu-latest-8-cores\n")[2]), 1)
        self.assertEqual(len(run("jobs:\n  x:\n    runs-on: my-large-pool\n")[2]), 1)

    def test_exemption_with_estimate_on_line(self):
        text = "jobs:\n  x:\n    runs-on: ubuntu-latest  # hosted-ok: needs docker; est-min-month: 30\n"
        a, m, b = run(text)
        self.assertEqual((len(a), m, b), (1, [], []))

    def test_exemption_with_estimate_line_above(self):
        text = "jobs:\n  x:\n    # hosted-ok: macOS build; est-min-month: 120\n    runs-on: macos-14\n"
        self.assertEqual(len(run(text)[0]), 1)

    def test_exemption_without_estimate_fails(self):
        text = "jobs:\n  x:\n    runs-on: ubuntu-latest  # hosted-ok: needs docker\n"
        a, m, b = run(text)
        self.assertEqual((a, len(m), b), ([], 1, []))

    def test_expression_with_exemption_ok(self):
        text = "jobs:\n  x:\n    # hosted-ok: matrix; est-min-month: 10\n    runs-on: ${{ matrix.os }}\n"
        self.assertEqual(len(run(text)[0]), 1)

    def test_shell_text_and_comments_ignored(self):
        text = (
            "# runs-on: ubuntu-latest in a comment\n"
            "jobs:\n  x:\n    runs-on: [self-hosted, tai-build-02]\n"
            "    steps:\n      - run: |\n          echo 'runs-on: ubuntu-latest'\n"
        )
        self.assertEqual(run(text), ([], [], []))

    def test_reusable_workflow_job_has_no_runner(self):
        self.assertEqual(run("jobs:\n  x:\n    uses: ./.github/workflows/y.yml\n"), ([], [], []))

    def test_invalid_yaml_fails(self):
        self.assertEqual(len(run("jobs: [\n")[2]), 1)

    def test_exemption_text_in_shell_block_does_not_authorize(self):
        text = (
            "jobs:\n  x:\n    steps:\n      - run: |\n"
            "          echo '# hosted-ok: fake; est-min-month: 1'\n"
            "    runs-on: ubuntu-latest\n"
        )
        self.assertEqual(len(run(text)[2]), 1)

    def test_exemption_in_quoted_scalar_does_not_authorize(self):
        text = "jobs:\n  x:\n    env: {A: '# hosted-ok: fake; est-min-month: 1'}\n    runs-on: ubuntu-latest\n"
        self.assertEqual(len(run(text)[2]), 1)

    def test_adjacent_flow_jobs_need_own_exemption(self):
        text = (
            "jobs:\n"
            "  a: {runs-on: ubuntu-latest, steps: []}  # hosted-ok: a; est-min-month: 5\n"
            "  b: {runs-on: ubuntu-latest, steps: []}\n"
        )
        a, m, b = run(text)
        self.assertEqual((len(a), len(b)), (1, 1))

    def test_one_comment_cannot_cover_two_jobs_on_one_line(self):
        text = "jobs: {a: {runs-on: ubuntu-latest}, b: {runs-on: ubuntu-latest}}  # hosted-ok: x; est-min-month: 5\n"
        a, m, b = run(text)
        self.assertEqual((a, len(b)), ([], 2))

    def test_whole_job_alias_cannot_reuse_exemption(self):
        text = (
            "jobs:\n"
            "  a: &j\n"
            "    runs-on: ubuntu-latest  # hosted-ok: a; est-min-month: 5\n"
            "  b: *j\n"
        )
        a, m, b = run(text)
        self.assertEqual((a, len(b)), ([], 2))

    def test_comment_above_must_be_comment_only_line(self):
        text = (
            "jobs:\n  a:\n    runs-on: [self-hosted, x]  # hosted-ok: a; est-min-month: 5\n"
            "  b:\n    runs-on: ubuntu-latest\n"
        )
        self.assertEqual(len(run(text)[2]), 1)

    def test_block_scalar_header_comment_literal(self):
        text = "jobs:\n  x:\n    runs-on: |  # hosted-ok: docker; est-min-month: 5\n      ubuntu-latest\n"
        a, m, b = run(text)
        self.assertEqual((len(a), m, b), (1, [], []))

    def test_block_scalar_header_comment_folded(self):
        text = "jobs:\n  x:\n    runs-on: >  # hosted-ok: docker; est-min-month: 5\n      ubuntu-latest\n"
        a, m, b = run(text)
        self.assertEqual((len(a), m, b), (1, [], []))

    def test_block_scalar_body_comment_text_not_an_exemption(self):
        text = "jobs:\n  x:\n    runs-on: ubuntu-latest\n    steps:\n      - run: |\n          echo '# hosted-ok: nope; est-min-month: 1'\n"
        self.assertEqual(len(run(text)[2]), 1)

    def test_duplicate_jobs_key_rejected(self):
        text = "jobs:\n  x:\n    runs-on: ubuntu-latest\njobs:\n  y:\n    runs-on: [self-hosted]\n"
        b = run(text)[2]
        self.assertEqual(len(b), 1)
        self.assertIn("duplicate mapping key", b[0])

    def test_duplicate_job_id_rejected(self):
        text = "jobs:\n  x:\n    runs-on: ubuntu-latest\n  x:\n    runs-on: [self-hosted]\n"
        self.assertEqual(len(run(text)[2]), 1)


class Round4Tests(unittest.TestCase):
    EX = "# hosted-ok: needs docker; est-min-month: 30"

    def test_anchored_multiline_plain_scalar_keeps_header_exemption(self):
        text = "jobs:\n  x:\n    runs-on: &r  " + self.EX + "\n      ubuntu-latest\n"
        self.assertEqual(run(text)[2], [])
        self.assertEqual(len(run(text)[0]), 1)

    def test_anchored_multiline_single_quoted_scalar_keeps_header_exemption(self):
        text = "jobs:\n  x:\n    runs-on: &r  " + self.EX + "\n      'ubuntu-latest'\n"
        self.assertEqual(run(text)[2], [])

    def test_anchored_multiline_double_quoted_scalar_keeps_header_exemption(self):
        text = 'jobs:\n  x:\n    runs-on: &r  ' + self.EX + '\n      "ubuntu-latest"\n'
        self.assertEqual(run(text)[2], [])

    def test_hash_inside_quoted_scalar_is_not_an_exemption(self):
        text = 'jobs:\n  x:\n    runs-on: "ubuntu-latest # hosted-ok: x; est-min-month: 3"\n'
        self.assertEqual(len(run(text)[2]), 1)

    def test_placeholder_reason_is_not_an_exemption(self):
        text = "jobs:\n  x:\n    runs-on: ubuntu-latest  # hosted-ok: <reason>; est-min-month: 5\n"
        a, m, b = run(text)
        self.assertEqual((a, m, len(b)), ([], [], 1))

    def test_placeholder_reason_on_line_above_is_not_an_exemption(self):
        text = "jobs:\n  x:\n    # hosted-ok: <reason>; est-min-month: 5\n    runs-on: ubuntu-latest\n"
        self.assertEqual(run(text)[0], [])

    def test_empty_reason_is_not_an_exemption(self):
        text = "jobs:\n  x:\n    runs-on: ubuntu-latest  # hosted-ok: ; est-min-month: 5\n"
        self.assertEqual(run(text)[0], [])

    def test_literal_header_exemption_still_works(self):
        text = "jobs:\n  x:\n    runs-on: |  " + self.EX + "\n      ubuntu-latest\n"
        self.assertEqual(run(text)[2], [])

    def test_folded_header_exemption_still_works(self):
        text = "jobs:\n  x:\n    runs-on: >  " + self.EX + "\n      ubuntu-latest\n"
        self.assertEqual(run(text)[2], [])

    def test_runner_group_alone_rejected(self):
        text = "jobs:\n  x:\n    runs-on:\n      group: larger-runners\n"
        self.assertEqual(len(run(text)[2]), 1)

    def test_runner_group_with_estimate_allowed(self):
        text = "jobs:\n  x:\n    runs-on:  " + self.EX + "\n      group: larger-runners\n"
        self.assertEqual((run(text)[1], run(text)[2]), ([], []))

    def test_group_with_self_hosted_labels_ok(self):
        text = "jobs:\n  x:\n    runs-on:\n      group: pool\n      labels: [self-hosted, linux]\n"
        self.assertEqual(run(text), ([], [], []))

    def test_indentless_sequence_self_hosted_ok(self):
        text = "jobs:\n  x:\n    runs-on:\n    - self-hosted\n    - tai-build-02\n"
        self.assertEqual(run(text), ([], [], []))

    def test_run_script_yaml_example_in_self_hosted_job_ignored(self):
        text = ("jobs:\n  x:\n    runs-on: [self-hosted, tai-build-02]\n    steps:\n"
                "      - run: |\n          cat <<EOF\n          runs-on: ubuntu-latest\n          EOF\n")
        self.assertEqual(run(text), ([], [], []))


class WorkflowFileTests(unittest.TestCase):
    def test_trigger_and_path_filters(self):
        import yaml
        path = os.path.join(os.path.dirname(__file__), "..", "workflows", "workflow-lint.yml")
        with open(path, encoding="utf-8") as handle:
            doc = yaml.safe_load(handle)
        triggers = doc.get(True, doc.get("on"))  # PyYAML reads a bare `on` as True
        for event in ("pull_request", "push"):
            paths = triggers[event]["paths"]
            self.assertIn(".github/workflows/**", paths)
            self.assertIn(".github/scripts/workflow_lint.py", paths)
            self.assertIn(".github/scripts/test_workflow_lint.py", paths)
        self.assertEqual(triggers["push"]["branches"], ["main"])
        job = doc["jobs"]["hosted-runner-guard"]
        cond = job["if"]
        self.assertEqual(
            cond,
            "github.event_name != 'pull_request' || github.event.pull_request.head.repo.full_name == github.repository",
        )

        def allowed(event, head_repo):
            # Evaluate the exact condition for one event: push, same-repo PR, fork PR.
            return event != "pull_request" or head_repo == "o/r"

        self.assertTrue(allowed("push", None))
        self.assertTrue(allowed("pull_request", "o/r"))
        self.assertFalse(allowed("pull_request", "fork/r"))
        self.assertEqual(len(triggers["push"]["branches"]), 1)

    def test_fork_job_routing_and_trusted_guard(self):
        import yaml
        path = os.path.join(os.path.dirname(__file__), "..", "workflows", "workflow-lint.yml")
        with open(path, encoding="utf-8") as handle:
            doc = yaml.safe_load(handle)
        fork = doc["jobs"]["hosted-runner-guard-fork"]
        self.assertEqual(
            fork["if"],
            "github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name != github.repository",
        )
        self.assertEqual(fork["runs-on"], "ubuntu-latest")
        steps = fork["steps"]
        trusted = [s for s in steps if s.get("with", {}).get("path") == "trusted"]
        cand = [s for s in steps if s.get("with", {}).get("path") == "candidate"]
        self.assertEqual(len(trusted), 1)
        self.assertEqual(len(cand), 1)
        self.assertEqual(trusted[0]["with"]["ref"], "${{ github.event.pull_request.base.sha }}")
        self.assertEqual(cand[0]["with"]["ref"], "${{ github.event.pull_request.head.sha }}")
        # Every guard invocation must come from trusted/, never the candidate tree.
        for step in steps:
            run = step.get("run", "")
            if "workflow_lint.py" in run or "unittest" in run:
                self.assertIn("trusted/.github/scripts", run)
                self.assertNotIn("candidate/.github/scripts", run)
        # Same-repo job never runs fork code: its condition excludes forks.
        self.assertIn("head.repo.full_name == github.repository", doc["jobs"]["hosted-runner-guard"]["if"])

    def test_workflow_lint_runs_on_is_checked_for_its_own_file(self):
        base = os.path.join(os.path.dirname(__file__), "..", "workflows", "workflow-lint.yml")
        import importlib.util
        spec = importlib.util.spec_from_file_location("wl", os.path.join(os.path.dirname(__file__), "workflow_lint.py"))
        wl = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wl)
        with open(base, encoding="utf-8") as handle:
            allowed, missing, bad = wl.check_text("workflow-lint.yml", handle.read())
        self.assertEqual((missing, bad), ([], []))
        self.assertEqual(len(allowed), 1)


class BareMarkerTests(unittest.TestCase):
    def test_bare_and_blank_markers_are_invalid_not_inherited(self):
        for marker in ("# hosted-ok:", "# hosted-ok:   ", "#hosted-ok:"):
            for position in ("same-line", "above"):
                if position == "same-line":
                    text = f"jobs:\n  x:\n    # hosted-ok: valid; est-min-month: 5\n    runs-on: ubuntu-latest  {marker}\n"
                else:
                    text = f"jobs:\n  x:\n    {marker}\n    runs-on: ubuntu-latest\n"
                allowed, missing, bad = run(text)
                self.assertEqual(allowed, [], (marker, position))
                self.assertEqual(len(bad), 1, (marker, position))
                self.assertIn("empty or still", bad[0])


class Round5Tests(unittest.TestCase):
    def _cli(self, workflow):
        import subprocess
        import tempfile
        script = os.path.join(os.path.dirname(__file__), "workflow_lint.py")
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, ".github", "workflows"))
            with open(os.path.join(tmp, ".github", "workflows", "w.yml"), "w", encoding="utf-8") as handle:
                handle.write(workflow)
            done = subprocess.run([sys.executable, script], cwd=tmp, capture_output=True, text=True)
        return done.returncode, done.stdout

    def test_shell_block_final_comment_above_runs_on_does_not_authorize(self):
        text = (
            "jobs:\n  x:\n    steps:\n      - run: |\n"
            "          echo hi\n"
            "          # hosted-ok: fake; est-min-month: 5\n"
            "    runs-on: ubuntu-latest\n"
        )
        a, m, b = run(text)
        self.assertEqual((a, m, len(b)), ([], [], 1))

    def test_cli_empty_reason_is_reported_as_invalid_reason(self):
        code, out = self._cli("jobs:\n  x:\n    runs-on: ubuntu-latest  # hosted-ok: ; est-min-month: 5\n")
        self.assertEqual(code, 1)
        self.assertIn("reason is empty or still the <reason> placeholder", out)
        self.assertNotIn("missing a monthly minute estimate", out)

    def test_cli_placeholder_reason_is_reported_as_invalid_reason(self):
        code, out = self._cli("jobs:\n  x:\n    runs-on: ubuntu-latest  # hosted-ok: <reason>; est-min-month: 5\n")
        self.assertEqual(code, 1)
        self.assertIn("reason is empty or still the <reason> placeholder", out)
        self.assertNotIn("missing a monthly minute estimate", out)

    def test_cli_missing_estimate_still_reported_as_missing(self):
        code, out = self._cli("jobs:\n  x:\n    runs-on: ubuntu-latest  # hosted-ok: needs docker\n")
        self.assertEqual(code, 1)
        self.assertIn("missing a monthly minute estimate", out)

    def _lines(self, comment, above):
        if above:
            return "jobs:\n  x:\n    " + comment + "\n    runs-on: ubuntu-latest\n"
        return "jobs:\n  x:\n    runs-on: ubuntu-latest  " + comment + "\n"

    def test_estimate_edge_cases_in_both_comment_positions(self):
        for above in (False, True):
            cases = [
                ("# hosted-ok: needs docker; est-min-month: 5", "ok", None),
                ("# hosted-ok: needs docker; est-min-month: 5; est-min-month: 6", 1, "more than once"),
                ("# hosted-ok: ; est-min-month: 5; est-min-month: 6", 1, "empty or still"),
                ("# hosted-ok: <reason>; est-min-month: <N>", 1, "empty or still"),
                ("# hosted-ok: ; est-min-month: abc", 1, "empty or still"),
                ("# hosted-ok: est-min-month: 5", 1, "empty or still"),
                ("# hosted-ok: est-min-month: 5; est-min-month: 6", 1, "empty or still"),
                ("# hosted-ok: needs docker; est-min-month: -5", 1, "missing a monthly"),
                ("# hosted-ok: needs docker; est-min-month: 2.5", 1, "missing a monthly"),
                ("# hosted-ok: needs docker; est-min-month: abc", 1, "missing a monthly"),
                ("# hosted-ok: needs docker; est-min-month:", 1, "missing a monthly"),
            ]
            for comment, want, text_in in cases:
                code, out = self._cli(self._lines(comment, above))
                label = (comment, above)
                if want == "ok":
                    self.assertEqual(code, 0, label)
                else:
                    self.assertEqual(code, 1, label)
                    self.assertIn(text_in, out, label)
                    if text_in != "missing a monthly":
                        self.assertNotIn("missing a monthly", out, label)

    def test_reason_may_contain_semicolons(self):
        code, _ = self._cli(self._lines("# hosted-ok: docker; needs buildx; est-min-month: 5", False))
        self.assertEqual(code, 0)


    def test_redundant_delimiters_do_not_authorize_empty_or_placeholder_reasons(self):
        for above in (False, True):
            for comment in (
                "# hosted-ok: ;; est-min-month: 5",
                "# hosted-ok: ; ; est-min-month: 5",
                "# hosted-ok: <reason>;; est-min-month: 5",
                "# hosted-ok: ; <reason>; est-min-month: 5",
            ):
                code, out = self._cli(self._lines(comment, above))
                self.assertEqual(code, 1, (comment, above))
                self.assertIn("empty or still", out, (comment, above))

    def test_unicode_whitespace_does_not_authorize_empty_or_placeholder_reasons(self):
        for above in (False, True):
            for space in ("\u00a0", "\u2003"):
                for comment in (
                    "# hosted-ok: <reason>" + space + "; est-min-month: 5",
                    "# hosted-ok: " + space + "<reason>" + space + ";; est-min-month: 5",
                    "# hosted-ok: " + space + "; est-min-month: 5",
                ):
                    code, out = self._cli(self._lines(comment, above))
                    self.assertEqual(code, 1, (comment, above))
                    self.assertIn("empty or still", out, (comment, above))

    def test_unicode_whitespace_keeps_internal_semicolons(self):
        code, _ = self._cli(self._lines("# hosted-ok:\u00a0docker; needs buildx\u2003; est-min-month: 5", False))
        self.assertEqual(code, 0)

    def test_dot_prefixed_workflow_files_are_checked(self):
        import subprocess
        import tempfile
        script = os.path.join(os.path.dirname(__file__), "workflow_lint.py")
        for name in (".hidden.yml", ".hidden.yaml", "UPPER.YML"):
            with tempfile.TemporaryDirectory() as tmp:
                os.makedirs(os.path.join(tmp, ".github", "workflows"))
                with open(os.path.join(tmp, ".github", "workflows", name), "w", encoding="utf-8") as handle:
                    handle.write("jobs:\n  x:\n    runs-on: ubuntu-latest\n")
                done = subprocess.run([sys.executable, script], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(done.returncode, 1, name)

    def test_non_yaml_files_in_workflows_directory_are_ignored(self):
        import subprocess
        import tempfile
        script = os.path.join(os.path.dirname(__file__), "workflow_lint.py")
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, ".github", "workflows"))
            with open(os.path.join(tmp, ".github", "workflows", "notes.txt"), "w", encoding="utf-8") as handle:
                handle.write("runs-on: ubuntu-latest\n")
            done = subprocess.run([sys.executable, script], cwd=tmp, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0)


if __name__ == "__main__":
    unittest.main()

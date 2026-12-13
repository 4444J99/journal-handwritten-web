"""Regression tests for tools/workflow_audit.py (issue #755)."""
import json
from pathlib import Path
import tempfile
import unittest

from tools import workflow_audit


GOOD = """name: fixture
on: push
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python3 tools/check.py
"""


class WorkflowAuditTests(unittest.TestCase):
    def audit(self, source, allow=None):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            workflow = root / "fixture.yml"
            workflow.write_text(source)
            allow_path = root / "allow.json"
            allow_path.write_text(json.dumps(allow or {}))
            return workflow_audit.audit([workflow], allow_path)

    def test_clean_workflow_passes(self):
        self.assertEqual([], self.audit(GOOD))

    def test_rule_one_requires_least_privilege_permissions(self):
        missing = GOOD.replace("permissions:\n  contents: read\n", "")
        self.assertTrue(any("no top-level or per-job permissions" in p for p in self.audit(missing)))

        broad = GOOD.replace("contents: read", "contents: write")
        self.assertTrue(any("unneeded write permission: contents" in p for p in self.audit(broad)))

    def test_rule_two_rejects_pr_target_checkout_of_pr_code(self):
        source = GOOD.replace("on: push", "on: pull_request_target").replace(
            "- uses: actions/checkout@v4", "- uses: actions/checkout@v4\n        with:\n          ref: ${{ github.event.pull_request.head.sha }}"
        )
        self.assertTrue(any("checks out pull-request code" in p for p in self.audit(source)))

    def test_rule_three_rejects_unpinned_third_party_action(self):
        source = GOOD.replace("actions/checkout@v4", "vendor/example@v2")
        self.assertTrue(any("unpinned or unlisted action" in p for p in self.audit(source)))
        self.assertEqual([], self.audit(source, {"vendor/example@v2": "Upstream does not publish immutable refs."}))

    def test_rule_four_rejects_echo_and_command_line_secrets(self):
        for command, expected in (
            ('echo "$TOKEN"', "echoes secret"),
            ('curl -H "Authorization: $TOKEN" https://example.invalid', "passes secret"),
        ):
            with self.subTest(command=command):
                source = GOOD.replace(
                    "- run: python3 tools/check.py",
                    "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          " + command,
                )
                self.assertTrue(any(expected in p for p in self.audit(source)))

    def test_workflow_level_secret_env_is_checked(self):
        source = GOOD.replace(
            "jobs:", "env:\n  TOKEN: ${{ secrets.TOKEN }}\njobs:"
        ).replace("- run: python3 tools/check.py", '- run: echo "$TOKEN"')
        self.assertTrue(any("echoes secret" in p for p in self.audit(source)))

    def test_reusable_workflow_reference_is_validated(self):
        source = GOOD.replace(
            "    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n      - run: python3 tools/check.py\n",
            "    uses: vendor/repo/.github/workflows/build.yml@main\n",
        )
        self.assertTrue(any("unpinned or unlisted action" in p for p in self.audit(source)))
        pinned = source.replace("@main", "@" + "a" * 40)
        self.assertEqual([], self.audit(pinned))

    def test_compound_and_indexed_secret_expressions_are_detected(self):
        for expr in (
            "${{ secrets.TOKEN || '' }}",
            "${{ secrets['TOKEN'] }}",
            "${{ format('{0}', secrets.TOKEN) }}",
            "${{ toJSON(SECRETS) }}",
            "${{ secrets }}",
            "${{ format('}} {0}', toJSON(secrets)) }}",
        ):
            with self.subTest(expr=expr):
                env = GOOD.replace(
                    "- run: python3 tools/check.py",
                    "- env:\n          TOKEN: " + expr + "\n        run: |\n          curl -H \"Authorization: $TOKEN\" https://example.invalid",
                )
                self.assertTrue(any("passes secret" in p for p in self.audit(env)))
                direct = GOOD.replace("- run: python3 tools/check.py", "- run: echo '" + expr + "'")
                self.assertTrue(any("secrets expression directly" in p for p in self.audit(direct)))
        self.assertEqual([], self.audit(GOOD.replace("- run: python3 tools/check.py", "- run: echo ${{ github.sha }}")))

    def test_secret_words_outside_context_references_are_allowed(self):
        for expr in (
            "${{ 'it''s secrets.TOKEN' }}",
            "${{ inputs . secrets }}",
            "${{ inputs['secrets'] }}",
            "secrets.TOKEN ${{ github.sha }}",
        ):
            with self.subTest(expr=expr):
                source = GOOD.replace("- run: python3 tools/check.py", '- run: echo "' + expr + '"')
                self.assertEqual([], self.audit(source))

    def test_pr_target_head_ref_and_repository_checkouts_are_rejected(self):
        base = GOOD.replace("on: push", "on: pull_request_target")
        for key, value in (("ref", "${{ github.head_ref }}"),
                           ("repository", "${{ github.event.pull_request.head.repo.full_name }}"),
                           ("ref", "${{ github.event.pull_request.head.ref }}")):
            with self.subTest(key=key, value=value):
                source = base.replace("- uses: actions/checkout@v4",
                                      f"- uses: actions/checkout@v4\n        with:\n          {key}: {value}")
                self.assertTrue(any("checks out pull-request code" in p for p in self.audit(source)))
        plain = base.replace("- uses: actions/checkout@v4", "- uses: actions/checkout@v4\n        with:\n          ref: main")
        self.assertEqual([], self.audit(plain))

    def test_pr_target_base_checkout_is_allowed_and_pull_refs_rejected(self):
        base = GOOD.replace("on: push", "on: pull_request_target")
        for value in ("${{ github.event.pull_request.base.sha }}", "${{ github.event.pull_request.base.ref }}"):
            src = base.replace("- uses: actions/checkout@v4", f"- uses: actions/checkout@v4\n        with:\n          ref: {value}")
            self.assertEqual([], self.audit(src), value)
        for value in ("refs/pull/${{ github.event.number }}/merge", "${{ github.event.pull_request.merge_commit_sha }}"):
            src = base.replace("- uses: actions/checkout@v4", f"- uses: actions/checkout@v4\n        with:\n          ref: {value}")
            self.assertTrue(any("checks out pull-request code" in p for p in self.audit(src)), value)
        for cmd in ("gh pr checkout ${{ github.event.number }}", "git fetch origin pull/${{ github.event.number }}/head"):
            src = base.replace("- run: python3 tools/check.py", f"- run: {cmd}")
            self.assertTrue(any("checks out pull-request code" in p for p in self.audit(src)), cmd)

    def test_docker_references_need_digest_or_allow_entry(self):
        src = GOOD.replace("- run: python3 tools/check.py", "- uses: docker://vendor/action:latest")
        self.assertTrue(any("unpinned or unlisted" in p for p in self.audit(src)))
        digest = "docker://vendor/action@sha256:" + "a" * 64
        self.assertEqual([], self.audit(src.replace("docker://vendor/action:latest", digest)))
        self.assertEqual([], self.audit(src, {"docker://vendor/action:latest": "Vendor publishes no digests."}))

    def test_assignment_prefixed_commands_are_inspected(self):
        for cmd in ('MODE=ci echo "$TOKEN"', 'FOO=bar curl -H "Authorization: $TOKEN" https://example.invalid'):
            src = GOOD.replace("- run: python3 tools/check.py",
                               "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          " + cmd)
            self.assertTrue(any("secret environment variable" in p for p in self.audit(src)), cmd)
        ok = GOOD.replace("- run: python3 tools/check.py",
                          "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          FOO=$TOKEN")
        self.assertEqual([], self.audit(ok))

    def test_unquoted_yaml_11_boolean_keys_do_not_crash(self):
        src = GOOD.replace("- run: python3 tools/check.py",
                           "- env:\n          ON: enabled\n          TOKEN: ${{ secrets.TOKEN }}\n        run: python3 tools/check.py")
        self.assertEqual([], self.audit(src))
        pr_target = GOOD.replace("on: push", "on:\n  pull_request_target:\n").replace(
            "- uses: actions/checkout@v4",
            "- uses: actions/checkout@v4\n        with:\n          ref: ${{ github.event.pull_request.head.sha }}")
        self.assertTrue(any("checks out pull-request code" in p for p in self.audit(pr_target)))
        # Unquoted `on` stays a string. A boolean key would hide pull_request_target,
        # and the checkout above would not be flagged.
        loaded = workflow_audit.yaml.load(
            "on:\n  pull_request_target:\n    types: [opened]\n",
            Loader=workflow_audit.WorkflowLoader,
        )
        self.assertEqual(["on"], list(loaded))
        self.assertNotIn(True, loaded)
        self.assertIn("pull_request_target", loaded["on"])

    def test_other_write_scopes_need_a_visible_use_or_allow_entry(self):
        src = GOOD.replace("contents: read", "contents: read\n  issues: write\n  id-token: write")
        problems = self.audit(src)
        self.assertTrue(any("unneeded write permission: issues" in p for p in problems))
        self.assertTrue(any("unneeded write permission: id-token" in p for p in problems))
        allow = {"permission:fixture.yml:test:issues": "helper files issues",
                 "permission:fixture.yml:test:id-token": "helper uses OIDC"}
        self.assertEqual([], self.audit(src, allow))
        self.assertTrue(any("stale" in p for p in self.audit(GOOD, allow)))

    def test_env_assignments_are_not_command_arguments(self):
        head = "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          "
        for cmd in ('API_KEY="$TOKEN" python3 tool.py', 'FOO="a b" python3 tool.py', 'API_KEY=$TOKEN python3 tool.py'):
            src = GOOD.replace("- run: python3 tools/check.py", head + cmd)
            self.assertEqual([], self.audit(src), cmd)
        bad = GOOD.replace("- run: python3 tools/check.py", head + 'FOO="a b" curl $TOKEN')
        self.assertTrue(any("passes secret" in p for p in self.audit(bad)))

    def test_prefix_assignment_is_environment_and_quoted_values_stay_whole(self):
        # Issue #771. FOO=$TOKEN cmd puts the secret in the command's environment.
        # A space inside quotes must not split the value, or the line is flagged
        # because the cut left $TOKEN in the command text.
        head = "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          "
        for cmd in ('FOO=$TOKEN some-command', 'FOO="a $TOKEN" python3 tool.py'):
            src = GOOD.replace("- run: python3 tools/check.py", head + cmd)
            self.assertEqual([], self.audit(src), cmd)
        quoted = 'FOO="a b" curl $TOKEN'
        self.assertEqual(([("FOO", '"a b"')], "curl $TOKEN"), workflow_audit.split_assignments(quoted))
        flagged = self.audit(GOOD.replace("- run: python3 tools/check.py", head + quoted))
        self.assertTrue(any("passes secret environment variable TOKEN on a command line" in p for p in flagged), flagged)

    def test_assignment_shaped_arguments_and_presence_tests_do_not_hide_secrets(self):
        head = "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n          GH_TOKEN: ${{ github.token }}\n        run: |\n          "
        for cmd in ('curl --data token=$TOKEN https://example.invalid',
                    'python3 tool.py --token="$TOKEN" --verbose',
                    'curl -H "x=$TOKEN" https://example.invalid',
                    '[ -n "$TOKEN" ] && curl -H "Authorization: $TOKEN" https://example.invalid',
                    'curl -H "Authorization: ${TOKEN:-}" https://example.invalid',
                    'curl --oauth2-bearer "$GH_TOKEN" https://example.invalid'):
            with self.subTest(cmd=cmd):
                src = GOOD.replace("- run: python3 tools/check.py", head + cmd)
                self.assertTrue(any("passes secret" in p for p in self.audit(src)))
        for cmd in ('[ -n "$TOKEN" ] && MODE=ci curl "$TOKEN"', 'echo "${{ github.token }}"'):
            with self.subTest(cmd=cmd):
                src = GOOD.replace("- run: python3 tools/check.py", head + cmd)
                self.assertTrue(self.audit(src), cmd)
        ok = GOOD.replace("- run: python3 tools/check.py", head + '[ -n "$TOKEN" ] || exit 1')
        self.assertEqual([], self.audit(ok))

    def test_standalone_and_conditional_presence_tests_are_not_command_arguments(self):
        head = "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          "
        for cmd in ('[ -n "$TOKEN" ]', 'test -n "$TOKEN"', '[[ -n "$TOKEN" ]]',
                    '[[ -n "$TOKEN" && -n "$OTHER" ]]',
                    'if [ -z "$TOKEN" ]; then exit 1; fi', 'echo "${TOKEN:+configured}"'):
            with self.subTest(cmd=cmd):
                self.assertEqual([], self.audit(GOOD.replace("- run: python3 tools/check.py", head + cmd)), cmd)
        for cmd in ('if [ -n "$TOKEN" ]; then curl "$TOKEN"; fi', 'echo "${TOKEN:+$TOKEN}"', 'echo "${TOKEN:-configured}"'):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.audit(GOOD.replace("- run: python3 tools/check.py", head + cmd)), cmd)

    def test_substring_and_parameter_expansions(self):
        head = "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n          GH_TOKEN: ${{ github.token }}\n        run: |\n          "
        for cmd in ('curl -H "Authorization: ${TOKEN:0}" https://example.invalid',  # allow-secret
                    'curl -H "${TOKEN: -8}" https://example.invalid',  # allow-secret
                    'echo "${TOKEN:0:4}"',  # allow-secret
                    'echo "${TOKEN@Q}"',
                    'echo "${TOKEN:+${TOKEN:0:4}}"',  # allow-secret
                    'echo "${TOKEN:+$GH_TOKEN}"'):  # allow-secret
            with self.subTest(flagged=cmd):
                self.assertTrue(self.audit(GOOD.replace("- run: python3 tools/check.py", head + cmd)), cmd)
        for cmd in ('echo "${TOKEN:+configured}"', 'echo "${TOKEN+configured}"', 'echo "${TOKEN:+"$OTHER"}"'):  # allow-secret
            with self.subTest(allowed=cmd):
                self.assertEqual([], self.audit(GOOD.replace("- run: python3 tools/check.py", head + cmd)), cmd)

    def test_command_substitutions_inside_presence_tests_are_flagged(self):
        head = "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          "
        for cmd in ('test -n "$(curl --oauth2-bearer "$TOKEN" https://example.invalid)"',
                    '[ -n "$(curl -d "$TOKEN" https://example.invalid)" ]',
                    'test -n "`curl -d $TOKEN https://example.invalid`"',
                    'if [ -n "$(curl -d "$TOKEN" https://example.invalid)" ]; then echo ok; fi',
                    'test -s <(curl "$TOKEN")'):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.audit(GOOD.replace("- run: python3 tools/check.py", head + cmd)), cmd)

    def test_secret_assignment_propagation_and_rhs_substitutions(self):
        head = "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n"
        for block in ('          COPY="$TOKEN"\n          curl --oauth2-bearer "$COPY" https://example.invalid',
                      '          COPY=$TOKEN\n          echo "$COPY"',
                      '          COPY="$TOKEN"; curl "$COPY"',
                      '          export COPY="$TOKEN" && echo "$COPY"',
                      '          A="$TOKEN"\n          B="$A"\n          curl "$B"',
                      '          COPY="${TOKEN:0:8}"\n          echo "$COPY"',  # allow-secret
                      '          OUT="$(curl --oauth2-bearer "$TOKEN" https://example.invalid)"',
                      '          OUT="$(curl "$TOKEN")" python3 tool.py'):
            with self.subTest(flagged=block):
                self.assertTrue(self.audit(GOOD.replace("- run: python3 tools/check.py", head + block)), block)
        for block in ('          FLAG="${TOKEN:+configured}"\n          echo "$FLAG"',  # allow-secret
                      '          API_KEY="$TOKEN" python3 tool.py'):
            with self.subTest(allowed=block):
                self.assertEqual([], self.audit(GOOD.replace("- run: python3 tools/check.py", head + block)), block)

    def test_indexed_pr_head_expression_is_rejected(self):
        source = GOOD.replace("- uses: actions/checkout@v4", "- uses: actions/checkout@v4\n        with:\n          ref: ${{ github.event['pull_request']['head']['sha'] }}")
        source = source.replace("on: push", "on: pull_request_target", 1)
        self.assertTrue(any("checks out pull-request code" in p for p in self.audit(source)), self.audit(source))

    def test_env_context_expressions_of_secret_variables_are_detected(self):
        head = "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          "
        echo = GOOD.replace("- run: python3 tools/check.py", head + 'echo "${{ env.TOKEN }}"')
        self.assertTrue(any("echoes secret" in p for p in self.audit(echo)))
        arg = GOOD.replace("- run: python3 tools/check.py", head + "python3 tool.py ${{ env.TOKEN }}")
        self.assertTrue(any("passes secret" in p for p in self.audit(arg)))

    def test_discovery_includes_yaml_extension(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.yml").write_text(GOOD)
            (root / "b.yaml").write_text(GOOD.replace("permissions:\n  contents: read\n", ""))
            (root / "c.txt").write_text("x")
            found = workflow_audit.discover(root)
            self.assertEqual(["a.yml", "b.yaml"], [p.name for p in found])
            allow = root / "allow.json"
            allow.write_text("{}")
            self.assertTrue(any("b.yaml" in p and "no top-level or per-job permissions" in p
                                for p in workflow_audit.audit(found, allow)))

    def test_ci_workflows_install_pyyaml(self):
        root = Path(__file__).resolve().parent.parent / ".github/workflows"
        for name in ("check.yml", "pages.yml"):
            self.assertIn("PyYAML", (root / name).read_text(), name)


    def run_step(self, script):
        body = "\n".join("          " + l for l in script.splitlines())
        return self.audit(GOOD.replace("      - run: python3 tools/check.py",
            "      - env:\n          TOKEN: ${{ secrets.T }}\n        run: |\n" + body))

    def test_background_separator_splits_presence_test(self):
        self.assertTrue(self.run_step('test -n "$TOKEN" & curl --oauth2-bearer "$TOKEN" https://example.invalid'))
        self.assertEqual([], self.run_step('curl https://example.invalid 2>&1 | tee out; [ -n "$TOKEN" ] &'))

    def test_ansi_c_quotes_with_escaped_quote_do_not_hide_commands(self):
        self.assertTrue(self.run_step("printf '%s\\n' $'it\\'s # text'; curl --oauth2-bearer \"$TOKEN\" https://example.invalid"))

    def test_single_quoted_literal_is_not_secret_provenance(self):
        self.assertEqual([], self.run_step("COPY='$TOKEN'\necho \"$COPY\""))
        self.assertTrue(self.run_step('COPY="$TOKEN"\necho "$COPY"'))

    def test_indented_presence_test_with_keyword(self):
        self.assertEqual([], self.run_step('  if [ -z "$TOKEN" ]; then exit 1; fi'))

    def test_definite_overwrite_clears_provenance(self):
        self.assertEqual([], self.run_step('COPY="$TOKEN"\nCOPY=public\necho "$COPY"'))
        self.assertTrue(self.run_step('COPY="$TOKEN"\nCOPY+=public\necho "$COPY"'))
        self.assertTrue(self.run_step('COPY="$TOKEN"\n[ -z "$X" ] && COPY=public\necho "$COPY"'))
        self.assertTrue(self.run_step('COPY="$TOKEN"\nif [ -z "$X" ]; then\n  COPY=public\nfi\necho "$COPY"'))

    def test_assignment_after_line_ending_in_operator_or_brace_is_conditional(self):
        self.assertTrue(self.run_step('[ -n "$TOKEN" ] || {\n  TOKEN="$OTHER"\n}\ncurl -H "Authorization: $TOKEN" https://example.invalid'))
        self.assertTrue(self.run_step('[ "$CI" = true ] &&\n  TOKEN="$OTHER"\ncurl -d "$TOKEN" https://example.invalid'))
        self.assertTrue(self.run_step('false ||\n  TOKEN=x\ncurl -d "$TOKEN" https://example.invalid'))
        self.assertTrue(self.run_step('true |\n  TOKEN=x\ncurl -d "$TOKEN" https://example.invalid'))
        self.assertEqual([], self.run_step('TOKEN=x\ncurl -d "$TOKEN" https://example.invalid'))


    def test_expression_provenance_survives_shell_overwrite_and_background(self):
        self.assertTrue(self.run_step('TOKEN=public\necho "${{ env.TOKEN }}"'))
        self.assertTrue(self.run_step('TOKEN=public &\necho "$TOKEN"'))
        self.assertTrue(self.run_step('TOKEN=public & wait\necho "$TOKEN"'))

    def test_escaped_dollar_is_literal(self):
        self.assertEqual([], self.run_step('echo "\\$TOKEN"\nCOPY="\\$TOKEN"\necho "$COPY"'))

    def test_date_like_values_stay_strings(self):
        src = GOOD.replace("    runs-on: ubuntu-latest\n", "    runs-on: ubuntu-latest\n    env:\n      BUILD_DATE: 2026-12-09\n")
        self.assertEqual([], self.audit(src))

    def test_selected_workflows_skip_stale_check(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wf = root / "f.yml"
            wf.write_text(GOOD)
            allow = root / "a.json"
            allow.write_text(json.dumps({"vendor/x@v1": "reason"}))
            self.assertTrue(workflow_audit.audit([wf], allow))
            self.assertEqual([], workflow_audit.audit([wf], allow, check_stale=False))

    def test_multiline_string_text_is_not_an_assignment(self):
        self.assertTrue(self.run_step('MESSAGE="start\nTOKEN=public\nend"\ncurl "$TOKEN"'))
        self.assertTrue(self.run_step("cat <<EOF\nTOKEN=public\nEOF\ncurl \"$TOKEN\""))

    def test_powershell_env_var_is_secret_provenance(self):
        head = "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          "
        # $env:TOKEN passed on a command line is secret provenance.
        cmd = 'curl -H "Authorization: $env:TOKEN" https://example.invalid'
        self.assertTrue(any("passes secret environment variable TOKEN on a command line" in p
                            for p in self.audit(GOOD.replace("- run: python3 tools/check.py", head + cmd))), cmd)
        # echo $env:TOKEN writes it to the step log.
        self.assertTrue(any("echoes secret environment variable TOKEN" in p
                            for p in self.audit(GOOD.replace("- run: python3 tools/check.py", head + "echo $env:TOKEN"))))

    def test_echoing_secret_text_to_a_file_is_a_secret_write(self):
        head = "- env:\n          TOKEN: ${{ secrets.TOKEN }}\n        run: |\n          "
        for cmd in ('echo "$TOKEN" > /tmp/tok', 'printf "%s" "$TOKEN" > /tmp/tok', 'echo "$TOKEN" >> /tmp/tok'):
            with self.subTest(cmd=cmd):
                src = GOOD.replace("- run: python3 tools/check.py", head + cmd)
                self.assertTrue(any("writes secret environment variable TOKEN to a file" in p
                                    for p in self.audit(src)), cmd)
        # A plain echo (no redirect) is still just an echo; an fd duplicate is not a file write.
        self.assertTrue(any("echoes secret environment variable TOKEN" in p
                            for p in self.audit(GOOD.replace("- run: python3 tools/check.py", head + 'echo "$TOKEN"'))))
        self.assertTrue(any("echoes secret environment variable TOKEN" in p
                            for p in self.audit(GOOD.replace("- run: python3 tools/check.py", head + 'echo "$TOKEN" 2>&1'))))

    def test_stale_entry_scoped_to_all_workflows_not_single_file(self):
        # An allow entry used by workflow A is not stale when only workflow B is audited.
        allow = {"vendor/x@v1": "used by workflow A"}
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wf_a = root / "a.yml"
            wf_b = root / "b.yml"
            wf_a.write_text(GOOD.replace("actions/checkout@v4", "vendor/x@v1"))
            wf_b.write_text(GOOD)
            allow_path = root / "allow.json"
            allow_path.write_text(json.dumps(allow))
            problems = workflow_audit.audit([wf_b], allow_path, check_stale=True, all_paths=[wf_a, wf_b])
            self.assertFalse(any("stale action allow-list entry" in p for p in problems), problems)

    def test_env_resolved_checkout_input_under_pull_request_target(self):
        src = ("name: prt\non:\n  pull_request_target:\n    types: [opened]\npermissions:\n  contents: read\njobs:\n  status:\n    runs-on: ubuntu-latest\n    env:\n      PR_REF: ${{ github.event.pull_request.head.sha }}\n    steps:\n      - uses: actions/checkout@v7\n        with:\n          ref: ${{ env.PR_REF }}\n")
        self.assertTrue(any("checks out pull-request code under pull_request_target" in p
                            for p in self.audit(src)))
        # Resolving to the default branch is base-side and is allowed.
        src_default = ("name: prt\non:\n  pull_request_target:\n    types: [opened]\npermissions:\n  contents: read\njobs:\n  status:\n    runs-on: ubuntu-latest\n    env:\n      DEFAULT_BRANCH: ${{ github.event.repository.default_branch }}\n    steps:\n      - uses: actions/checkout@v7\n        with:\n          ref: ${{ env.DEFAULT_BRANCH }}\n")
        self.assertEqual([], self.audit(src_default))

    def test_indexed_env_and_secret_repository_checkout(self):
        head = "name: prt\non:\n  pull_request_target:\n    types: [opened]\npermissions:\n  contents: read\njobs:\n  status:\n    runs-on: ubuntu-latest\n    env:\n      PR_REF: ${{ github.event.pull_request.head.sha }}\n    steps:\n      - uses: actions/checkout@v7\n        with:\n"
        for ref in ("${{ env['PR_REF'] }}", '${{ env["PR_REF"] }}'):
            src = head + "          ref: " + ref + "\n"
            self.assertTrue(any("checks out pull-request code under pull_request_target" in p
                                for p in self.audit(src)), ref)
        fixed = head.replace("PR_REF: ${{ github.event.pull_request.head.sha }}", "X: y") + "          repository: ${{ secrets.TRUSTED_REPOSITORY }}\n          ref: main\n"
        self.assertFalse(any("checks out pull-request code" in p for p in self.audit(fixed)))


if __name__ == "__main__":
    unittest.main()

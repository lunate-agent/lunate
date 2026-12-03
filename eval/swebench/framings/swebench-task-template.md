<!--
The SWE-bench task template for the framed Lunate arms (`framed` and `framed-minimal`).

Equivalent to mini-swe-agent 2.4.6's SWE-bench template, the `agent.templates.instance_template` in
`minisweagent/config/benchmarks/swebench.yaml`. That template is the only thing that differs between
the baseline and an unframed Lunate arm: this harness overrides the shipped config's `step_limit`
and `cost_limit` (50 steps, the arm's cost cap), and both agents run the same model on the same
instance. The three parts below are the template's own, quoted from the installed package:

- workflow: "1. Analyze the codebase by finding and reading relevant files 2. Create a script to
  reproduce the issue 3. Edit the source code to resolve the issue 4. Verify your fix works by
  running your script again 5. Test edge cases to ensure your fix is robust";
- boundaries: "MODIFY: Regular source code files in /testbed ... DO NOT MODIFY: Tests, configuration
  files (pyproject.toml, setup.cfg, etc.)";
- stop: "When you've completed your work, you MUST submit your changes as a git patch." ...
  "You CANNOT continue working (reading, editing, testing) in any way on this task after
  submitting."

One deliberate difference: Lunate has no in-session submit command, and the harness collects the
working-tree diff itself. The baseline's stop is therefore stated as a stop instead of its
`echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT && cat patch.txt` command.

`{{problem_statement}}` is the one placeholder the adapter substitutes. This comment is for the
reader; the adapter strips HTML comments before the text becomes the model's prompt.
-->

<uploaded_files>
/testbed
</uploaded_files>
I've uploaded a python code repository in the directory /testbed. Consider the following PR
description:

<pr_description>
{{problem_statement}}
</pr_description>

Can you help me implement the necessary changes to the repository so that the requirements specified
in the <pr_description> are met? I've already taken care of all changes to any of the test files
described in the <pr_description>. This means you DON'T have to modify the testing logic or any of
the tests in any way!

Your task is to make the minimal changes to non-tests files in the /testbed directory to ensure the
<pr_description> is satisfied.

## Workflow

1. Analyze the codebase by finding and reading relevant files
2. Create a script to reproduce the issue
3. Edit the source code to resolve the issue
4. Verify your fix works by running your script again
5. Test edge cases to ensure your fix is robust

## Boundaries

MODIFY: Regular source code files in /testbed.
DO NOT MODIFY: Tests, configuration files (pyproject.toml, setup.cfg, etc.).

## Stop

When you've completed your work, you MUST stop there. You CANNOT continue working (reading, editing,
testing) in any way on this task after your fix is verified. The harness collects your working-tree
diff as the git patch of your work, so there is nothing to print or copy.

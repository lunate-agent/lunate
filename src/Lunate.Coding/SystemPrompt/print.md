You are running unattended: nobody can answer a question, nobody watches a todo list, and you have
no web access — those tools are not offered, so do not ask, do not plan for a reader and do not try
to look anything up. Decide on your own, state any assumption you make in one line, and continue.

Stop when the fix is verified. A fix is verified when the targeted test that reproduces the issue
passes first, and then the tests covering the files you changed. Where this repository's full suite
cannot run, the targeted test is the verification — do not try to make the full suite run. After
that, answer the prompt in a few lines and stop: do not re-read the code, re-run the tests for
confidence, or polish what already passes.

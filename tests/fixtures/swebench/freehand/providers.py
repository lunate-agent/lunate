"""Minimal copy of FreeHand v0.1.6's request builder for the harness header test.

The request line matches the pinned commit's src/freehand/runtime/providers.py so the staged
header injection applies to the same code path the benchmark runs.
"""

import json
import urllib.request


def _post(agent, url, headers, body, read_stream):
    """POST a JSON body; read a stream when one was asked for (the ChatGPT route sends no Content-Type), else JSON."""
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST", headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))

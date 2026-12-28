r"""Ask one question through the gateway with OpenAI's own library.

Only the address and the key differ from ordinary OpenAI code. Get a token on the page at
http://localhost:8000. Then run this in the project folder, with the Python in .venv, because
the library is installed there.

macOS and Linux:
    GATEWAY_TOKEN=sgw_... .venv/bin/python examples/chat.py
Windows, in PowerShell:
    $env:GATEWAY_TOKEN="sgw_..."; .venv\Scripts\python examples\chat.py
"""

import os
import sys

from openai import OpenAI

token = os.environ.get("GATEWAY_TOKEN")
if not token:
    sys.exit("Set GATEWAY_TOKEN to your gateway token first. The top of this file shows how.")

client = OpenAI(base_url="http://localhost:8000/v1", api_key=token)

reply = client.chat.completions.create(
    model="demo-model",
    messages=[{"role": "user", "content": "Hello"}],
)
print(reply.choices[0].message.content)

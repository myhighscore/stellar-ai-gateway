r"""An agent that asks until the gateway refuses, with OpenAI's own library.

The agent holds only a gateway token. Its limit is the permission that the wallet gave on
Stellar: when that no longer covers a request, the gateway answers 402 and the agent stops.
Get a token on the page at http://localhost:8000. Then run this in the project folder, with the
Python in .venv, because the library is installed there.

macOS and Linux:
    GATEWAY_TOKEN=sgw_... .venv/bin/python examples/agent.py
Windows, in PowerShell:
    $env:GATEWAY_TOKEN="sgw_..."; .venv\Scripts\python examples\agent.py
"""

import json
import os
import sys
import urllib.request
from decimal import Decimal

from openai import APIStatusError, OpenAI

token = os.environ.get("GATEWAY_TOKEN")
if not token:
    sys.exit("Set GATEWAY_TOKEN to your gateway token first. The top of this file shows how.")

GATEWAY = "http://localhost:8000"
MOST_QUESTIONS = 20  # the agent stops by itself, also when the permission would allow more

client = OpenAI(base_url=f"{GATEWAY}/v1", api_key=token)

answered = []  # the ids of the answers, which /v1/usage shows again
refusal = None
for number in range(1, MOST_QUESTIONS + 1):
    try:
        reply = client.chat.completions.create(
            model="demo-model",
            messages=[{"role": "user", "content": f"What is {number} plus {number}?"}],
        )
    except APIStatusError as error:
        if error.status_code != 402:
            raise
        refusal = error.body["message"]
        break
    answered.append(reply.id)

request = urllib.request.Request(
    f"{GATEWAY}/v1/usage", headers={"Authorization": f"Bearer {token}"}
)
with urllib.request.urlopen(request, timeout=60) as response:
    usage = json.load(response)
paid = [
    Decimal(record["total"])
    for record in usage["records"]
    if record["id"] in answered and record["state"] == "paid"
]

print(f"Got {len(answered)} answers.")
# The payment for the newest answer can still be on its way to Stellar.
print(f"Paid for {len(paid)} of them so far: {sum(paid)} {usage['asset']}")
print(f"Left of the permission: {usage['cap_remaining']} {usage['asset']}")
if refusal:
    print(f"Then the gateway refused: {refusal}")
else:
    print(f"Stopped after {MOST_QUESTIONS} questions. The permission still covers a request.")

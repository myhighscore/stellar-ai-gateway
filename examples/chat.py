"""Ask one question through the gateway with OpenAI's own library.

Only the address and the key differ from ordinary OpenAI code. Get a token on the page at
http://localhost:8000, then run:  GATEWAY_TOKEN=sgw_... python examples/chat.py
"""

import os

from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key=os.environ["GATEWAY_TOKEN"])

reply = client.chat.completions.create(
    model="demo-model",
    messages=[{"role": "user", "content": "Hello"}],
)
print(reply.choices[0].message.content)

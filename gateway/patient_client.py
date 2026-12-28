"""The HTTP client for all our calls to Stellar. It asks again when Stellar's server is busy."""

import time
from typing import Any

from stellar_sdk.client.requests_client import RequestsClient
from stellar_sdk.client.response import Response

# Stellar's RPC server gives this error when it has no room for one more simulation. It did not
# run the simulation, and a simulation changes nothing, so asking again is safe. The SDK's own
# retries look only at the HTTP status and never see it.
# https://github.com/stellar/stellar-rpc/blob/v30.0.1/CHANGELOG.md
SERVER_BUSY = -32004
WAITS_SECONDS = (0.5, 1, 1.5, 2, 2.5, 3, 4)  # 14.5 in total


class PatientClient(RequestsClient):
    def post(
        self,
        url: str,
        data: dict[str, str] | None = None,
        json_data: dict[str, Any] | None = None,
    ) -> Response:
        reply = super().post(url, data, json_data)
        for seconds in WAITS_SECONDS:
            if error_code(reply) != SERVER_BUSY:
                break
            time.sleep(seconds)
            reply = super().post(url, data, json_data)
        return reply


def error_code(reply: Response) -> int | None:
    """The error number in the server's answer. None if there is no error, or no such answer."""
    try:
        return reply.json()["error"]["code"]
    except (ValueError, KeyError, TypeError):
        return None

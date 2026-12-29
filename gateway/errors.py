"""Refusals, in the same JSON shape that OpenAI uses."""

ERROR_TYPES = {
    400: "invalid_request_error",
    401: "authentication_error",
    402: "payment_required",
    409: "invalid_request_error",
    413: "invalid_request_error",
    429: "rate_limit_error",
}


class GatewayError(Exception):
    """A refusal shown to the user. The message says what happened and what to do next."""

    def __init__(self, status: int, code: str, message: str, headers: dict[str, str] | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers

    def body(self) -> dict:
        error_type = ERROR_TYPES.get(self.status, "api_error")
        return {"error": {"message": self.message, "type": error_type, "code": self.code}}


def invalid_request(message: str) -> GatewayError:
    return GatewayError(400, "invalid_request", message)

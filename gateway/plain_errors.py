"""How our programs end when Stellar or the gateway lets them down: a sentence, no traceback."""

import sys
import textwrap
from collections.abc import Iterator
from contextlib import contextmanager

import openai
import requests
from stellar_sdk.exceptions import ConnectionError as StellarNotReached
from stellar_sdk.exceptions import Ed25519SecretSeedInvalidError, SdkError

from gateway.settings import no_permission


@contextmanager
def plain_errors() -> Iterator[None]:
    """Put this around a program's main(). A mistake in our own code keeps its traceback."""
    try:
        yield
    except KeyboardInterrupt:  # Ctrl+C
        raise SystemExit(130) from None  # the usual exit code for it. demo.py says that it stops
    except (openai.APIStatusError, requests.HTTPError) as error:
        raise no_answer("The gateway", error.response.json()["error"]["message"]) from error
    except (openai.APIConnectionError, requests.RequestException) as error:
        raise no_answer("The gateway", error) from error
    except PermissionError as error:
        raise no_permission(error) from None
    except Ed25519SecretSeedInvalidError:
        # "from None", because the SDK's own error text contains the key.
        raise SystemExit(
            "A secret key in .env is missing or not valid: GATEWAY_SECRET or DEMO_ISSUER_SECRET. "
            "Correct it. Or leave its value empty and run python3 demo.py, which makes a new one."
        ) from None
    except SdkError as error:
        if isinstance(error, ValueError):
            raise  # a malformed address, which is not Stellar's doing
        raise no_answer("Stellar testnet", error) from error
    finally:
        sys.stdout.flush()  # so that the steps come before the reason in a log file too


def no_answer(who: str, reason: object) -> SystemExit:
    """Raise what this returns. Python then prints the text and ends with exit code 1."""
    advice = "Wait a minute and run the same command again."
    if isinstance(reason, StellarNotReached):  # not even an answer, so it can also be our side
        advice = f"Check this computer's internet connection. {advice}"
    return SystemExit(
        f"{who} did not answer as expected. {advice}\nReason: {textwrap.shorten(str(reason), 300)}"
    )

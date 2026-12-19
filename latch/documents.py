"""Strict JSON input for proposal, checkpoint and replay boundaries."""

import json

MAX_BYTES = 256 * 1024


class DocumentError(ValueError):
    """Safe for presentation to the submitting operator."""


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise DocumentError("Duplicate JSON keys are forbidden.")
        obj[key] = value
    return obj


def _reject_number(_):
    raise DocumentError("Only integer numbers are accepted.")


def decode(data: bytes, *, limit=MAX_BYTES):
    if type(data) is not bytes or len(data) > limit:
        raise DocumentError(f"Expected at most {limit} bytes of UTF-8 JSON.")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=_reject_number, parse_float=_reject_number)
    except DocumentError:
        raise
    except (ValueError, RecursionError):
        raise DocumentError("Expected a valid UTF-8 JSON document.") from None

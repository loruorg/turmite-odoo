import hashlib
import hmac
import re

TOLERANCE_SECONDS = 300


def is_valid_signature(body, timestamp, header, secret, now):
    """Check `x-turmite-signature`: `v1=` and the hex HMAC-SHA256 of `<timestamp>.<raw body>`.

    The header can hold more than one value, separated by commas. One match is sufficient.

    :param bytes body: The raw body of the request.
    :param str timestamp: The value of `x-turmite-timestamp`.
    :param str header: The value of `x-turmite-signature`.
    :param str secret: The IPN secret of the Turmite project.
    :param float now: The current Unix time.
    :rtype: bool
    """
    timestamp = timestamp.strip()
    if not secret or not re.fullmatch(r"[0-9]{1,12}", timestamp):
        return False
    if abs(now - int(timestamp)) > TOLERANCE_SECONDS:
        return False
    signed = timestamp.encode() + b"." + body
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest().encode()
    is_valid = False
    for value in re.split(r"[\s,]+", header):
        if value.startswith("v1=") and hmac.compare_digest(expected, value[3:].lower().encode()):
            is_valid = True
    return is_valid

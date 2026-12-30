import json
from decimal import Decimal


class InvalidBody(ValueError):
    """The body of an IPN is not a JSON object."""


def _plain_decimal(number):
    return format(Decimal(number), "f")


def parse_ipn(body):
    """Return the payment object of an IPN.

    Numbers become plain decimal text, so an ID of more than 32 bits and a small amount such as
    `1.5e-7` keep all their digits.

    :param bytes body: The raw body of the request.
    :rtype: dict
    :raise InvalidBody: If the body is not a JSON object.
    """
    try:
        payment = json.loads(body, parse_int=str, parse_float=_plain_decimal)
    except ValueError as error:
        raise InvalidBody("The body is not valid JSON.") from error
    if not isinstance(payment, dict):
        raise InvalidBody("The body is not a JSON object.")
    return payment


def is_older_payment(payment_id, other_id):
    """Tell if a payment was created before another one. Turmite counts the IDs up."""
    return (len(payment_id), payment_id) < (len(other_id), other_id)

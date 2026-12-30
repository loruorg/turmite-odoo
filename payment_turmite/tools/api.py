from urllib.parse import urlsplit

import requests

TIMEOUT_SECONDS = 20


class TurmiteError(Exception):
    """A request to the Turmite server failed. The text is for the log, not for the customer."""


def is_http_url(url):
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def create_invoice(site_url, api_key, values):
    """Create an invoice on the Turmite server.

    :param str site_url: The site URL of the server. It can have a path.
    :param str api_key: The API key of the project.
    :param dict values: The fields of the invoice.
    :return: The ID and the checkout URL of the invoice.
    :rtype: tuple[str, str]
    :raise TurmiteError: If the server cannot be reached, refuses the request or gives no invoice.
    """
    try:
        response = requests.post(
            f"{site_url.strip().rstrip('/')}/v1/invoice",
            json=values,
            headers={"x-api-key": api_key.strip(), "Accept": "application/json"},
            timeout=TIMEOUT_SECONDS,
            allow_redirects=False,
        )
    except (requests.RequestException, ValueError) as error:
        raise TurmiteError(f"no answer from the server ({type(error).__name__})") from error
    try:
        answer = response.json()
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        answer = {}
    if not 200 <= response.status_code < 300:
        code = answer.get("code", "")
        message = answer.get("message", "")
        raise TurmiteError(f"HTTP {response.status_code} {code} {message}".rstrip())
    invoice_id = answer.get("id")
    invoice_url = answer.get("invoice_url")
    if not invoice_id or not isinstance(invoice_url, str) or not is_http_url(invoice_url):
        raise TurmiteError(f"HTTP {response.status_code}, but the answer has no invoice")
    return str(invoice_id), invoice_url

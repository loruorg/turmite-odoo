import logging
import time

from odoo import http
from odoo.http import request

from ..tools.ipn import InvalidBody, parse_ipn
from ..tools.signature import is_valid_signature

_logger = logging.getLogger(__name__)


class TurmiteWebhook(http.Controller):
    _webhook_url = "/payment/turmite/webhook"

    # No CSRF token and no user: the signature proves the sender.
    @http.route(
        f"{_webhook_url}/<int:provider_id>",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
    )
    def turmite_webhook(self, provider_id, **_params):
        """Take a payment update from Turmite.

        Turmite sends an update again after each answer other than 2xx.
        """
        body = request.httprequest.get_data()
        headers = request.httprequest.headers
        provider_sudo = request.env["payment.provider"].sudo().browse(provider_id).exists()
        secret = provider_sudo.turmite_ipn_secret if provider_sudo.code == "turmite" else ""
        timestamp = headers.get("x-turmite-timestamp", "")
        signature = headers.get("x-turmite-signature", "")
        if not is_valid_signature(body, timestamp, signature, secret or "", time.time()):
            _logger.warning("Refused a Turmite IPN for provider %s: wrong signature.", provider_id)
            return self._answer(401, "The signature is missing or wrong.")
        try:
            payment = parse_ipn(body)
        except InvalidBody as error:
            return self._answer(400, str(error))
        if not payment.get("payment_id") or not payment.get("payment_status"):
            return self._answer(200)  # A test event has no payment.
        tx_sudo = provider_sudo._turmite_find_transaction(payment)
        if not tx_sudo:
            _logger.warning("Turmite payment %s has no transaction here.", payment["payment_id"])
            return self._answer(404, "The order was not found.")
        tx_sudo._process_notification_data(payment)
        return self._answer(200)

    def _answer(self, status, error=None):
        body = {"ok": False, "error": error} if error else {"ok": True}
        return request.make_json_response(body, status=status)

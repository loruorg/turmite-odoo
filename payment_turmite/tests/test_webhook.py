import hashlib
import hmac
import json
import time

from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment.tests.http_common import PaymentHttpCommon

from .common import IPN_SECRET, PAYMENT_ID, TurmiteCommon

CONTROLLER = "odoo.addons.payment_turmite.controllers.webhook"


@tagged("post_install", "-at_install")
class TestWebhook(TurmiteCommon, PaymentHttpCommon):
    def send(self, body, secret=IPN_SECRET, timestamp=None, provider_id=None, **headers):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        timestamp = str(timestamp or int(time.time()))
        signature = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
        return self.url_open(
            f"/payment/turmite/webhook/{provider_id or self.turmite.id}",
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-turmite-timestamp": timestamp,
                "x-turmite-signature": f"v1={signature}",
                **headers,
            },
        )

    def make_body(self, status):
        payment = self.make_payment(status)
        return {
            **payment,
            "payment_id": int(payment["payment_id"]),
            "invoice_id": int(payment["invoice_id"]),
            "price_amount": 1111.11,
            "pay_amount": 0.00123,
            "actually_paid": 0.00123,
        }

    def test_two_deliveries_pay_the_transaction_one_time(self):
        tx = self.create_turmite_transaction()
        for _delivery in range(2):
            response = self.send(self.make_body("finished"))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"ok": True})
        self._run_processing()
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.provider_reference, PAYMENT_ID)

    @mute_logger(CONTROLLER)
    def test_a_wrong_signature_is_refused(self):
        tx = self.create_turmite_transaction()
        body = self.make_body("finished")
        for changes in (
            {"secret": "another"},
            {"timestamp": int(time.time()) - 400},
            {"x-turmite-signature": ""},
            {"x-turmite-timestamp": ""},
            {"provider_id": self.dummy_provider.id},
            {"provider_id": 999999},
        ):
            with self.subTest(changes):
                self.assertEqual(self.send(body, **changes).status_code, 401)
        self.assertFalse(tx.payment_data_ids)

    def test_a_body_that_is_not_json_is_refused(self):
        self.assertEqual(self.send(b"{").status_code, 400)
        self.assertEqual(self.send(b"[]").status_code, 400)

    @mute_logger(CONTROLLER)
    def test_an_unknown_order_is_not_found(self):
        self.assertEqual(self.send(self.make_body("finished")).status_code, 404)
        self._create_transaction("redirect", provider_id=self.dummy_provider.id)
        self.assertEqual(self.send(self.make_body("finished")).status_code, 404)

    def test_a_test_event_changes_nothing(self):
        self.assertEqual(self.send({"message": "Test event from Turmite."}).status_code, 200)

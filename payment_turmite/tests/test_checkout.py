from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models import payment_transaction
from ..tools.api import TurmiteError
from .common import INVOICE_ID, TurmiteCommon

INVOICE_URL = "https://pay.example.com/shop/i/abc"


@tagged("post_install", "-at_install")
class TestCheckout(TurmiteCommon):
    def test_the_customer_goes_to_the_invoice(self):
        tx = self._create_transaction("redirect")
        with patch.object(payment_transaction, "create_invoice", return_value=(INVOICE_ID, INVOICE_URL)) as create:
            values = tx._get_processing_values()
        form = self._extract_values_from_html_form(values["redirect_form_html"])
        self.assertEqual(form["action"], INVOICE_URL)
        self.assertEqual(form["method"], "get")
        self.assertEqual(tx.turmite_invoice_id, INVOICE_ID)
        self.assertEqual(tx.turmite_invoice_url, INVOICE_URL)
        self.assertEqual(tx.state, "draft")
        base_url = self.turmite.get_base_url()
        site_url, api_key, invoice = create.call_args.args
        self.assertEqual((site_url, api_key), ("https://pay.example.com/shop/", "tm_test"))
        self.assertEqual(
            invoice,
            {
                "price_amount": "1111.11",
                "price_currency": "eur",
                "order_id": self.reference,
                "order_description": f"Payment {self.reference}",
                "ipn_callback_url": f"{base_url}/payment/turmite/webhook/{self.turmite.id}",
                "success_url": f"{base_url}/payment/status",
                "cancel_url": f"{base_url}/payment/status",
            },
        )

    def test_the_price_has_the_decimals_of_the_currency(self):
        yen = self._enable_currency("JPY")
        tx = self._create_transaction("redirect", amount=5000, currency_id=yen.id)
        self.assertEqual(tx._turmite_get_price(), "5000")

    def test_a_failed_request_gives_the_customer_a_plain_sentence(self):
        tx = self._create_transaction("redirect")
        error = TurmiteError("HTTP 401 INVALID_API_KEY Invalid api key")
        with (
            patch.object(payment_transaction, "create_invoice", side_effect=error),
            self.assertLogs(payment_transaction.__name__, "ERROR") as logs,
        ):
            values = tx._get_processing_values()
        self.assertEqual(values["state"], "error")
        self.assertIn("could not start", values["state_message"])
        self.assertNotIn("401", values["state_message"])
        self.assertIn("HTTP 401 INVALID_API_KEY Invalid api key", logs.output[0])

    def test_the_provider_is_hidden_without_its_credentials(self):
        def find():
            return self.env["payment.provider"]._find_available_providers(
                self.company_id, self.partner.id, self.amount, currency_id=self.currency.id
            )

        self.assertIn(self.turmite, find())
        # Odoo refuses to save a provider like this, but a neutralized database has one.
        self.patch(type(self.turmite), "_check_required_if_provider", lambda _providers: None)
        for field in ("turmite_url", "turmite_api_key", "turmite_ipn_secret"):
            with self.subTest(field):
                value = self.turmite[field]
                self.turmite[field] = False
                self.assertNotIn(self.turmite, find())
                self.turmite[field] = value

    @mute_logger("odoo.sql_db")
    def test_the_url_must_be_a_web_address(self):
        for url in ("pay.example.com", "ftp://pay.example.com", "https://"):
            with self.subTest(url), self.assertRaises(ValidationError):
                self.turmite.turmite_url = url

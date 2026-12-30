import json
from unittest.mock import Mock, patch

import requests

from odoo.tests import BaseCase, tagged
from odoo.tools.misc import file_open

from ..tools import api
from ..tools.ipn import InvalidBody, is_older_payment, parse_ipn
from ..tools.signature import is_valid_signature


@tagged("post_install", "-at_install")
class TestSignature(BaseCase):
    """The fixtures come from the signing code of the Turmite server."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with file_open("payment_turmite/tests/fixtures/signatures.json") as fixtures:
            cls.cases = json.load(fixtures)

    def check(self, case, **changes):
        values = {
            "body": case["body"].encode(),
            "timestamp": str(case["timestamp"]),
            "header": case["signature_v1"],
            "secret": case["secret"],
            "now": case["timestamp"],
            **changes,
        }
        return is_valid_signature(**values)

    def test_a_signature_of_the_server_is_valid(self):
        self.assertTrue(self.cases)
        for case in self.cases:
            with self.subTest(case["name"]):
                self.assertTrue(self.check(case))
                self.assertTrue(self.check(case, now=case["timestamp"] + 300))
                self.assertTrue(self.check(case, now=case["timestamp"] - 300))
                self.assertTrue(self.check(case, header=case["signature_v1"].upper().replace("V1", "v1")))

    def test_one_of_two_values_is_sufficient(self):
        for case in self.cases:
            header = f"v1={'0' * 64}, {case['signature_v1']}"
            self.assertTrue(self.check(case, header=header))

    def test_a_wrong_signature_is_refused(self):
        for case in self.cases:
            with self.subTest(case["name"]):
                self.assertFalse(self.check(case, now=case["timestamp"] + 301))
                self.assertFalse(self.check(case, now=case["timestamp"] - 301))
                self.assertFalse(self.check(case, timestamp=str(case["timestamp"] + 1)))
                self.assertFalse(self.check(case, timestamp=""))
                self.assertFalse(self.check(case, timestamp="1e9"))
                self.assertFalse(self.check(case, header=""))
                self.assertFalse(self.check(case, header="v1="))
                self.assertFalse(self.check(case, header="v1=é"))
                self.assertFalse(self.check(case, header=case["signature_v1"][3:]))
                self.assertFalse(self.check(case, secret="another"))
                self.assertFalse(self.check(case, secret=""))
                self.assertFalse(self.check(case, body=case["body_pretty"].encode()))


@tagged("post_install", "-at_install")
class TestIpn(BaseCase):
    def test_numbers_keep_all_digits(self):
        payment = parse_ipn(b'{"payment_id":90071992547409931,"pay_amount":1.5e-7,"actually_paid":0.10,"id":null}')
        self.assertEqual(payment["payment_id"], "90071992547409931")
        self.assertEqual(payment["pay_amount"], "0.00000015")
        self.assertEqual(payment["actually_paid"], "0.10")
        self.assertIsNone(payment["id"])

    def test_a_body_that_is_not_an_object_is_refused(self):
        for body in (b"", b"{", b"[]", b"1", b"null", b'"\xff"'):
            with self.subTest(body), self.assertRaises(InvalidBody):
                parse_ipn(body)

    def test_ids_are_compared_as_numbers(self):
        self.assertTrue(is_older_payment("999", "1000"))
        self.assertFalse(is_older_payment("1000", "999"))
        self.assertFalse(is_older_payment("1000", "1000"))


@tagged("post_install", "-at_install")
class TestApi(BaseCase):
    def answer(self, status, body):
        response = Mock(status_code=status)
        if isinstance(body, Exception):
            response.json.side_effect = body
        else:
            response.json.return_value = body
        return patch.object(api.requests, "post", return_value=response)

    def test_the_request(self):
        invoice = {"id": 4522625843, "invoice_url": "https://pay.example.com/shop/i/abc"}
        with self.answer(201, invoice) as post:
            result = api.create_invoice(" https://pay.example.com/shop/ ", "tm_test ", {"order_id": "S1"})
        self.assertEqual(result, ("4522625843", "https://pay.example.com/shop/i/abc"))
        self.assertEqual(post.call_args.args, ("https://pay.example.com/shop/v1/invoice",))
        self.assertEqual(post.call_args.kwargs["headers"]["x-api-key"], "tm_test")
        self.assertEqual(post.call_args.kwargs["timeout"], 20)
        self.assertFalse(post.call_args.kwargs["allow_redirects"])

    def test_an_error_has_the_status_the_code_and_the_message(self):
        with (
            self.answer(401, {"code": "INVALID_API_KEY", "message": "Invalid api key"}),
            self.assertRaises(api.TurmiteError) as error,
        ):
            api.create_invoice("https://pay.example.com", "tm_test", {})
        self.assertEqual(str(error.exception), "HTTP 401 INVALID_API_KEY Invalid api key")

    def test_an_answer_without_an_invoice_is_an_error(self):
        for status, body in (
            (201, {}),
            (201, []),
            (201, {"id": "1", "invoice_url": "javascript:alert(1)"}),
            (201, ValueError()),
            (302, ValueError()),
        ):
            with self.subTest(body=body), self.answer(status, body), self.assertRaises(api.TurmiteError):
                api.create_invoice("https://pay.example.com", "tm_test", {})

    def test_a_server_that_does_not_answer_is_an_error(self):
        with (
            patch.object(api.requests, "post", side_effect=requests.ConnectTimeout()),
            self.assertRaises(api.TurmiteError),
        ):
            api.create_invoice("https://pay.example.com", "tm_test", {})

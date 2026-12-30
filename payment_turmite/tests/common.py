from odoo.addons.payment.tests.common import PaymentCommon

INVOICE_ID = "4522625843"
# More than 32 bits, as in production.
PAYMENT_ID = "5077125051"
NEXT_PAYMENT_ID = "5077125052"
IPN_SECRET = "ipn-secret-for-tests"


class TurmiteCommon(PaymentCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.turmite = cls._prepare_provider(
            "turmite",
            update_values={
                "turmite_url": "https://pay.example.com/shop/",
                "turmite_api_key": "tm_test",
                "turmite_ipn_secret": IPN_SECRET,
            },
        )
        cls.provider = cls.turmite
        cls.payment_method = cls.turmite.with_context(active_test=False).payment_method_ids
        cls.payment_method.active = True
        cls.payment_method_id = cls.payment_method.id
        cls.payment_method_code = cls.payment_method.code
        cls.enable_process_patcher = False

    def create_turmite_transaction(self, **values):
        return self._create_transaction("redirect", **{"turmite_invoice_id": INVOICE_ID, **values})

    def make_payment(self, status, **values):
        return {
            "payment_id": PAYMENT_ID,
            "payment_status": status,
            "invoice_id": INVOICE_ID,
            "order_id": self.reference,
            "price_amount": "1111.11",
            "price_currency": "eur",
            "pay_amount": "0.00123",
            "actually_paid": "0.00123",
            "pay_currency": "btc",
            "network": "btc",
            "payin_hash": None,
            **values,
        }

    def apply_payment(self, tx, status, **values):
        tx.with_context(payment_safe_write=True)._process(self.make_payment(status, **values))

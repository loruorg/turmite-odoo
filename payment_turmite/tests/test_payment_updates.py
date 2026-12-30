from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import NEXT_PAYMENT_ID, PAYMENT_ID, TurmiteCommon

MODEL = "odoo.addons.payment.models.payment_transaction"
TURMITE_MODEL = "odoo.addons.payment_turmite.models.payment_transaction"


@tagged("post_install", "-at_install")
class TestPaymentUpdates(TurmiteCommon):
    def test_a_payment_goes_from_draft_to_done(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "waiting", actually_paid="0")
        self.assertEqual(tx.state, "draft")
        self.apply_payment(tx, "confirming")
        self.assertEqual(tx.state, "pending")
        self.apply_payment(tx, "confirmed")
        self.assertEqual(tx.state, "pending")
        self.apply_payment(tx, "finished")
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.provider_reference, PAYMENT_ID)
        self.assertEqual(tx.turmite_payment_status, "finished")
        self.assertEqual(tx.turmite_amount_received, "0.00123 BTC")

    def test_a_partial_payment_is_pending(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "confirming", actually_paid="0.0005")
        self.apply_payment(tx, "partially_paid", actually_paid="0.0005")
        self.assertEqual(tx.state, "pending")
        self.assertIn("0.0005 BTC of 0.00123 BTC", tx.state_message)
        self.apply_payment(tx, "finished")
        self.assertEqual(tx.state, "done")

    def test_a_late_delivery_does_not_change_a_newer_status(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "partially_paid", updated_at="2026-10-23T12:14:03.512Z")
        self.apply_payment(tx, "confirming", updated_at="2026-10-23T12:13:59.001Z")
        self.assertEqual(tx.turmite_payment_status, "partially_paid")
        self.apply_payment(tx, "confirming", updated_at="2026-10-23T12:20:00.000Z")
        self.assertEqual(tx.turmite_payment_status, "confirming")
        self.apply_payment(tx, "finished", updated_at="2026-10-23T12:19:00.000Z")
        self.assertEqual(tx.state, "done")

    def test_an_expired_payment_can_still_finish(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "expired", actually_paid="0")
        self.assertEqual(tx.state, "cancel")
        self.apply_payment(tx, "confirming")
        self.assertEqual(tx.state, "cancel")
        self.apply_payment(tx, "finished")
        self.assertEqual(tx.state, "done")

    @mute_logger(MODEL)
    def test_an_expired_payment_with_funds_can_become_partially_paid(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "expired", actually_paid="0")
        self.apply_payment(tx, "partially_paid", actually_paid="0.0005")
        self.assertEqual(tx.state, "pending")

    def test_a_late_delivery_does_not_undo_a_paid_transaction(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "finished")
        for status in ("waiting", "confirming", "partially_paid", "expired", "failed"):
            with self.subTest(status):
                self.apply_payment(tx, status)
                self.assertEqual(tx.state, "done")
                self.assertEqual(tx.turmite_payment_status, "finished")

    def test_an_older_payment_changes_nothing_until_it_finishes(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "waiting", actually_paid="0")
        self.apply_payment(tx, "waiting", payment_id=NEXT_PAYMENT_ID, actually_paid="0")
        self.apply_payment(tx, "expired", actually_paid="0")
        self.assertEqual(tx.state, "draft")
        self.assertEqual(tx.provider_reference, NEXT_PAYMENT_ID)
        self.apply_payment(tx, "finished")
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.provider_reference, PAYMENT_ID)
        self.apply_payment(tx, "expired", payment_id=NEXT_PAYMENT_ID, actually_paid="0")
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.provider_reference, PAYMENT_ID)

    def test_a_payment_that_does_not_agree_is_an_error(self):
        for values in (
            {"price_amount": "1111.10"},
            {"price_amount": None},
            {"price_amount": "NaN"},
            {"price_currency": "usd"},
            {"invoice_id": "1"},
            {"invoice_id": None},
        ):
            with self.subTest(values), mute_logger(TURMITE_MODEL):
                tx = self.create_turmite_transaction(reference=f"Test {values}")
                self.apply_payment(tx, "finished", **values)
                self.assertEqual(tx.state, "error")
                self.assertIn(next(iter(values)), tx.state_message)
                self.assertFalse(tx.provider_reference)

    @mute_logger(MODEL, TURMITE_MODEL)
    def test_a_payment_that_does_not_agree_keeps_a_paid_transaction(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "finished")
        self.apply_payment(tx, "refunded", price_amount="1")
        self.assertEqual(tx.state, "done")
        self.assertFalse(tx.child_transaction_ids)

    def test_a_price_with_other_decimals_agrees(self):
        tx = self.create_turmite_transaction(amount=100)
        self.apply_payment(tx, "finished", price_amount="100.0")
        self.assertEqual(tx.state, "done")

    def test_a_refund_is_one_child_transaction(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "finished")
        for _delivery in range(2):
            self.apply_payment(tx, "refunded")
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.turmite_payment_status, "refunded")
        refund = tx.child_transaction_ids
        self.assertEqual(len(refund), 1)
        self.assertEqual(refund.operation, "refund")
        self.assertEqual(refund.state, "done")
        self.assertEqual(refund.amount, -tx.amount)
        self.assertEqual(refund.provider_reference, PAYMENT_ID)

    def test_a_late_finished_after_a_refund_does_not_pay_the_transaction(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "refunded")
        self.assertEqual(tx.state, "cancel")
        self.apply_payment(tx, "finished")
        self.assertEqual(tx.state, "cancel")

    def test_a_refund_after_finished_and_a_late_finished(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "finished")
        self.apply_payment(tx, "refunded")
        self.apply_payment(tx, "finished")
        self.assertEqual(len(tx.child_transaction_ids), 1)
        self.assertEqual(tx.turmite_payment_status, "refunded")

    def test_more_funds_after_finished_are_saved(self):
        tx = self.create_turmite_transaction()
        self.apply_payment(tx, "finished")
        self.apply_payment(tx, "finished", actually_paid="0.002")
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.turmite_amount_received, "0.002 BTC")

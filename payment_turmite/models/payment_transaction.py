import logging
from decimal import Decimal, InvalidOperation

from odoo import fields, models

from ..tools.api import TurmiteError, create_invoice
from ..tools.ipn import is_older_payment

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    turmite_invoice_id = fields.Char(copy=False, readonly=True)
    turmite_invoice_url = fields.Char(string="Turmite Checkout", copy=False, readonly=True)
    turmite_payment_status = fields.Char(string="Turmite Status", copy=False, readonly=True)
    turmite_amount_received = fields.Char(string="Amount Received", copy=False, readonly=True)
    turmite_updated_at = fields.Char(string="Updated in Turmite", copy=False, readonly=True)

    # === Checkout === #

    def _get_specific_rendering_values(self, processing_values):
        """Override of `payment` to create the Turmite invoice and return the URL of its checkout."""
        if self.provider_code != "turmite":
            return super()._get_specific_rendering_values(processing_values)

        try:
            invoice_id, invoice_url = self._turmite_create_invoice()
        except TurmiteError as error:
            _logger.error("The Turmite invoice of transaction %s failed: %s.", self.reference, error)
            self._set_error(
                self.env._("The crypto payment could not start. Try again, or select a different payment method.")
            )
            return {}
        self.write({"turmite_invoice_id": invoice_id, "turmite_invoice_url": invoice_url})
        return {"api_url": invoice_url}

    def _turmite_create_invoice(self):
        status_url = self.provider_id._turmite_build_url("/payment/status")
        return create_invoice(
            self.provider_id.turmite_url,
            self.provider_id.turmite_api_key,
            {
                "price_amount": self._turmite_get_price(),
                "price_currency": self.currency_id.name.lower(),
                "order_id": self.reference,
                "order_description": self.env._("Payment %s", self.reference),
                "ipn_callback_url": self.provider_id._turmite_get_webhook_url(),
                "success_url": status_url,
                "cancel_url": status_url,
            },
        )

    def _turmite_get_price(self):
        return f"{self.amount:.{self.currency_id.decimal_places}f}"

    # === Payment updates === #

    def _extract_amount_data(self, payment_data):
        """Override of `payment` to skip its amount check.

        `_apply_updates` checks the amount, the currency and the invoice before it changes the state.
        """
        if self.provider_code != "turmite":
            return super()._extract_amount_data(payment_data)
        return None

    def _apply_updates(self, payment_data):
        """Override of `payment` to update the transaction from a Turmite payment object."""
        if self.provider_code != "turmite":
            super()._apply_updates(payment_data)
            return

        self._turmite_lock()
        differences = self._turmite_find_differences(payment_data)
        if differences:
            self._turmite_report_differences(payment_data, differences)
        elif self.state == "done":
            self._turmite_update_paid(payment_data)
        else:
            self._turmite_update_unpaid(payment_data)
        if self.state != "draft" and not self.is_post_processed:
            self._turmite_trigger_post_processing()

    def _turmite_lock(self):
        """Let two payment updates that arrive at the same moment change the transaction one by one.

        When the first one changed the row, PostgreSQL stops the second one with a serialization error,
        and Odoo runs that request again.
        """
        self.env.cr.execute(
            "SELECT 1 FROM payment_transaction WHERE id = %s FOR NO KEY UPDATE", [self.id], log_exceptions=False
        )

    def _turmite_find_differences(self, payment):
        """Return the names of the fields of a payment that do not agree with the transaction."""
        differences = []
        try:
            is_same_price = Decimal(payment.get("price_amount") or "") == Decimal(self._turmite_get_price())
        except InvalidOperation:
            is_same_price = False
        if not is_same_price:
            differences.append("price_amount")
        if (payment.get("price_currency") or "").lower() != self.currency_id.name.lower():
            differences.append("price_currency")
        if payment.get("invoice_id") != self.turmite_invoice_id:
            differences.append("invoice_id")
        return differences

    def _turmite_report_differences(self, payment, differences):
        message = self.env._(
            "Turmite payment %(payment)s (%(status)s) does not agree with this transaction: %(fields)s."
            " Examine it in the Turmite dashboard.",
            payment=payment["payment_id"],
            status=payment["payment_status"],
            fields=", ".join(differences),
        )
        _logger.warning("Transaction %s: %s", self.reference, message)
        if self.state != "error" and not self._set_error(message):
            self._log_message_on_linked_documents(message)

    def _turmite_update_paid(self, payment):
        """Change a paid transaction only for a refund or for more funds."""
        payment_id, status = payment["payment_id"], payment["payment_status"]
        amount_received = self._turmite_format_received(payment)
        if payment_id != self.provider_reference:
            if status == "finished":
                self._log_message_on_linked_documents(
                    self.env._(
                        "Transaction %(reference)s is already paid. Turmite payment %(payment)s also finished with"
                        " %(amount)s. Examine it for a double payment.",
                        reference=self.reference,
                        payment=payment_id,
                        amount=amount_received,
                    )
                )
        elif status == "finished" and amount_received != self.turmite_amount_received:
            self.turmite_amount_received = amount_received
            self._log_message_on_linked_documents(
                self.env._(
                    "Turmite payment %(payment)s received more funds: %(amount)s in total.",
                    payment=payment_id,
                    amount=amount_received,
                )
            )
        elif status == "refunded" and self.turmite_payment_status != "refunded":
            self.turmite_payment_status = status
            self._turmite_create_refund()

    def _turmite_create_refund(self):
        """Record the refund that was made in Turmite as a child transaction."""
        # Odoo books no payment for a transaction that has a confirmed child, so book this one first.
        if not self.is_post_processed:
            self._post_process()
        refund_tx = self._create_child_transaction(
            self.amount, is_refund=True, provider_reference=self.provider_reference
        )
        refund_tx._set_done()
        self._turmite_trigger_post_processing()

    def _turmite_trigger_post_processing(self):
        # The status page does this step, but the customer can be gone.
        self.env.ref("payment.cron_post_process_payment_tx")._trigger()

    def _turmite_update_unpaid(self, payment):
        payment_id, status = payment["payment_id"], payment["payment_status"]
        current_id = self.provider_reference
        if current_id and is_older_payment(payment_id, current_id) and status != "finished":
            return  # The customer selected another coin after this payment.
        updated_at = payment.get("updated_at") or ""
        if payment_id == current_id:
            is_late = updated_at < (self.turmite_updated_at or "")  # Updates can arrive in the wrong order.
            if self.turmite_payment_status == "refunded" or (is_late and status != "finished"):
                return

        amount_received = self._turmite_format_received(payment)
        self.write(
            {
                "provider_reference": payment_id,
                "turmite_payment_status": status,
                "turmite_amount_received": amount_received,
                "turmite_updated_at": updated_at,
            }
        )
        if status in ("confirming", "confirmed"):
            if self.state == "draft":
                self._set_pending()
        elif status == "partially_paid":
            self._turmite_set_partially_paid(payment, amount_received)
        elif status == "finished":
            # Turmite accepts a deposit for one day after the payment window.
            self._set_done(extra_allowed_states=("cancel",))
            self._log_message_on_linked_documents(self._turmite_get_paid_note(payment, amount_received))
        elif status in ("expired", "failed"):
            self._set_canceled(
                self.env._(
                    "Turmite payment %(payment)s: %(status)s. Received: %(amount)s.",
                    payment=payment_id,
                    status=status,
                    amount=amount_received,
                )
            )
        elif status == "refunded":
            self._set_canceled(self.env._("Turmite payment %s is refunded.", payment_id), ("error",))

    def _turmite_set_partially_paid(self, payment, amount_received):
        message = self.env._(
            "Turmite payment %(payment)s is partially paid: %(received)s of %(due)s received.",
            payment=payment["payment_id"],
            received=amount_received,
            due=self._turmite_format_amount(payment, "pay_amount"),
        )
        if self.state == "pending":
            if message != self.state_message:
                self.state_message = message
                self._log_message_on_linked_documents(message)
        else:
            self._set_pending(state_message=message, extra_allowed_states=("cancel",))

    def _turmite_get_paid_note(self, payment, amount_received):
        note = self.env._(
            "Turmite payment %(payment)s finished: %(amount)s received on %(network)s.",
            payment=payment["payment_id"],
            amount=amount_received,
            network=(payment.get("network") or "").upper(),
        )
        if payment.get("payin_hash"):
            note += " " + self.env._("Blockchain transaction: %s.", payment["payin_hash"])
        return note

    def _turmite_format_received(self, payment):
        return self._turmite_format_amount(payment, "actually_paid")

    def _turmite_format_amount(self, payment, field):
        return f"{payment.get(field) or '0'} {(payment.get('pay_currency') or '').upper()}".strip()

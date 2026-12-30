from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.payment import utils as payment_utils

from ..controllers.webhook import TurmiteWebhook
from ..tools.api import is_http_url


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    code = fields.Selection(selection_add=[("turmite", "Turmite")], ondelete={"turmite": "set default"})
    turmite_url = fields.Char(
        string="Turmite URL",
        help="The site URL of your Turmite server. It can have a path.",
        required_if_provider="turmite",
        copy=False,
        groups="base.group_system",
    )
    turmite_api_key = fields.Char(
        string="Turmite API Key",
        help="An API key of the Turmite project. It starts with tm_.",
        required_if_provider="turmite",
        copy=False,
        groups="base.group_system",
    )
    turmite_ipn_secret = fields.Char(
        string="Turmite IPN Secret",
        help="The IPN secret of the same project. It proves that a payment update comes from your server.",
        required_if_provider="turmite",
        copy=False,
        groups="base.group_system",
    )

    @api.constrains("turmite_url")
    def _check_turmite_url(self):
        for provider in self:
            if provider.turmite_url and not is_http_url(provider.turmite_url.strip()):
                raise ValidationError(self.env._("The Turmite URL must start with https:// or http://."))

    def _get_default_payment_method_codes(self):
        """Override of `payment` to turn on the Turmite payment method with the provider."""
        self.ensure_one()
        if self.code != "turmite":
            return super()._get_default_payment_method_codes()
        return {"turmite"}

    def _get_reset_values(self):
        """Override of `payment` to remove the Turmite credentials on a reset."""
        if self.code != "turmite":
            return super()._get_reset_values()
        return {"turmite_url": False, "turmite_api_key": False, "turmite_ipn_secret": False}

    @api.model
    def _get_compatible_providers(self, *args, report=None, **kwargs):
        """Override of `payment` to hide a Turmite provider without its credentials at checkout."""
        providers = super()._get_compatible_providers(*args, report=report, **kwargs)
        incomplete = providers.filtered(lambda p: p.code == "turmite" and not p._turmite_has_credentials())
        payment_utils.add_to_report(
            report,
            incomplete,
            available=False,
            reason=self.env._("Turmite URL, API key or IPN secret missing"),
        )
        return providers - incomplete

    def _turmite_has_credentials(self):
        provider_sudo = self.sudo()
        return bool(provider_sudo.turmite_url and provider_sudo.turmite_api_key and provider_sudo.turmite_ipn_secret)

    def _turmite_get_webhook_url(self):
        # Each company has its own provider and secret, so the ID in the URL selects the secret.
        return self._turmite_build_url(f"{TurmiteWebhook._webhook_url}/{self.id}")

    def _turmite_build_url(self, path):
        return self.get_base_url().rstrip("/") + path

    def _turmite_find_transaction(self, payment):
        """Return the transaction that a Turmite payment object is for, or an empty recordset."""
        reference = payment.get("order_id")
        if not reference:
            return self.env["payment.transaction"]
        return self.env["payment.transaction"].search(
            [("reference", "=", reference), ("provider_id", "=", self.id)], limit=1
        )

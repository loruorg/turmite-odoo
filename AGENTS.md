# payment_turmite

Odoo payment provider for Turmite, a self-hosted crypto payment gateway. Public repository, LGPL-3.

- One branch for each Odoo version: `18.0`, `19.0`, `20.0`. The Odoo Apps Store reads them. The newest is the
  default branch. Make a change on `20.0` first, then cherry-pick it to `19.0` and `18.0`.
- The versions differ in how `payment` takes an update: `_record` and a queue in 20, `_process` in 19,
  `_process_notification_data` in 18. `tools/` in the module and the `_turmite_*` methods are the same.
- `payment_turmite/tests/fixtures/signatures.json` comes from the signing code of the Turmite server.

## Test

- `tools/lint`, then `tools/test` (Docker, the Odoo image of the branch).
- After a change of the checkout or the webhook, pay an order in a real shop against a Turmite server in demo
  mode: paid, half paid and then the rest, refunded, wrong signature, wrong amount, the same IPN two times.
- After a change of a text, export `i18n/payment_turmite.pot` again in a database with the module:
  `odoo i18n export -d DATABASE payment_turmite` in 19 and 20, `odoo -d DATABASE --modules=payment_turmite
  --i18n-export=payment_turmite.pot --stop-after-init` in 18.

## Release

1. Raise the version in `__manifest__.py` on each branch.
2. Tag each branch with its version, for example `20.0.1.0.0`, and push the tag. CI attaches the zip to a GitHub
   release.
3. In the Odoo Apps dashboard, scan the repository again.

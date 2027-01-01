# Turmite for Odoo

Take Bitcoin, Monero, USDT and USDC in Odoo through your own [Turmite](https://turmite.com) server. The module
adds a payment provider for eCommerce orders, invoices and sales orders. The customer pays on the Turmite
checkout, and a signed payment update (IPN) from your server confirms the payment in Odoo.

[Turmite](https://github.com/turmitehq/turmite) is a free, open-source crypto payment gateway that you run on
your own server.

## Requirements

- Odoo 18, 19 or 20, Community or Enterprise, on Odoo.sh or your own server. Odoo Online does not accept
  modules like this one.
- A Turmite server that Odoo can reach, and that can reach Odoo.
- An API key and the IPN secret of a Turmite project.

Each Odoo version has its own branch: `18.0`, `19.0` and `20.0`. The module needs no other Python package.

## Install

1. Download the module from the [Odoo Apps Store](https://apps.odoo.com/apps/modules/19.0/payment_turmite), or use the
   branch for your version. Put the folder `payment_turmite` in your addons folder. On Odoo.sh, add
   this repository as a submodule.
2. In **Apps**, click **Update Apps List** and activate **Turmite Crypto Payments**.

## Settings

Open **Website > Configuration > Payment Providers > Turmite**. In Odoo 20, the menu is **Website > Configuration >
Payments**. Without the Website app, the providers are in **Invoicing > Configuration**.

| Setting | Value |
| --- | --- |
| Turmite URL | The site URL of your server, for example `https://pay.example.com`. It can have a path |
| API Key | The project API key (`tm_...`) |
| IPN Secret | The project IPN secret |
| State (Odoo 18 and 19) or Live (Odoo 20) | Enabled or on. This also turns on the payment method |
| Published | On, so that customers see it |

Customers see the payment method only when the URL, the key and the secret are set. Its name is "Crypto". To
change it, open the payment method from the provider. The text below it is the **Help Message** in **Messages**.

Each company has its own provider and settings. The module has no list of currencies: Turmite needs a rate for the
currency of the order, and without one the payment does not start.

## Statuses

| Turmite | Payment transaction in Odoo |
| --- | --- |
| `waiting` | Draft. No change |
| `confirming`, `confirmed` | Pending |
| `partially_paid` | Pending, with the amount received in the message |
| `finished` | Confirmed. Odoo confirms the order and books the payment |
| `expired` | Canceled. A late payment that finishes still confirms the transaction |
| `refunded` | A refund transaction for the full amount. Canceled when the payment was not confirmed |

When the price, the currency or the invoice of an update does not agree with the transaction, an unpaid
transaction gets the state Error with a message, and Odoo does not confirm the order.

To refund a customer, send the funds from Turmite or your wallet, then click **Mark as refunded** in Turmite.
Odoo then books the refund. The module sends no funds.

## Test

Connect the module to a Turmite server with `TURMITE_MODE=testnet` or in
[demo mode](https://turmite.com/docs/quick-start/), place an order and pay it. In Turmite, **Webhooks >
Deliveries** shows the answer of Odoo to each update.

- `401`: the IPN secret is wrong, or the clock of the server is wrong.
- `404`: the transaction does not exist, or Odoo does not know the database from the host name. On a server with
  more than one database, set `dbfilter`.

The Odoo log has the reason when a payment does not start.

The full guide is at <https://turmite.com/docs/odoo/>. Report a problem in the
[issues](https://github.com/turmitehq/turmite-odoo/issues).

## Development

`tools/lint` needs [uv](https://docs.astral.sh/uv/). `tools/test` runs the tests in the Odoo image of the
branch and needs Docker. `tools/package` writes the zip.

## License

[LGPL-3](LICENSE)

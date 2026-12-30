{
    "name": "Turmite Crypto Payments",
    "summary": "Take Bitcoin, Monero, USDT and USDC in Odoo through your own Turmite server",
    "version": "20.0.1.0.0",
    "category": "Accounting/Payment Providers",
    "author": "Turmite",
    "website": "https://turmite.com",
    "support": "contact@turmite.com",
    "license": "LGPL-3",
    "depends": ["payment"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "views/payment_turmite_templates.xml",
        "views/payment_provider_views.xml",
        "views/payment_transaction_views.xml",
        "data/payment_provider_data.xml",
        "data/payment_method_data.xml",
    ],
    "assets": {
        "web.assets_frontend": ["payment_turmite/static/src/**/*"],
    },
    "images": [
        "static/description/banner.png",
        "static/description/main_screenshot.png",
    ],
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
}

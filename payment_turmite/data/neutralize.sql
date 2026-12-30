-- disable the Turmite payment provider
UPDATE payment_provider
   SET turmite_url = NULL,
       turmite_api_key = NULL,
       turmite_ipn_secret = NULL;

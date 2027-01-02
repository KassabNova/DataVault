# E24 WhatsApp notifications — Design

- `app/notify/whatsapp.py` (Graph API send template, webhook verify token + signature), `notification` log table,
  customer `whatsapp_opt_in`, `phone_e164`. Notification router picks channels by preference.
- Costs: Meta charges per template message (utility ≈ US$0.01–0.03 in Mexico, to verify); setting to disable.

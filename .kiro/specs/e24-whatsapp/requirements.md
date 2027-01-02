# E24 WhatsApp notifications — Requirements

Owner (2027-01-02): "I have a whatsapp business number, we can work it out".

## R1. Channel
1. Use the WhatsApp Business Platform (Cloud API, Meta) with the store's number. Outbound notifications outside a
   24-h conversation SHALL use Meta-approved templates (category utility), in Spanish.
2. Customers SHALL opt in per channel (email / WhatsApp) in /cuenta and at checkout; phone stored in E.164.
3. Every send is logged (template, status via webhook: sent/delivered/read/failed) and falls back to email on failure.

## R2. Messages (templates)
Order ready for pickup; order shipped + tracking (E20); reservation/visit reminder (E12); stock alert (E11); preorder
arrived (E22); online buylist quote summary (E14); tournament starting soon (E3). Marketing messages are out of scope.

## R3. Replies
Incoming messages SHALL appear in a simple staff inbox (who, last message, link to the customer/order) and can be
answered within the 24-h window. No chatbot.

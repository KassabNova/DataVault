"""Render every email template with sample data to HTML files (and an index) for review.

    python -m scripts.email_previews [--out data/email-previews] [--base http://localhost]

Nothing is sent. `--base` is the site the images and links point to.
"""
from __future__ import annotations

import argparse
from html import escape
from pathlib import Path

URL = "/mis-pedidos/128"
ITEMS = [{"name": "Jinx, Demolitionist", "set": "OGN", "number": 251, "finish": "foil", "price_cents": 45000,
          "url": "/cartas/riftbound/ogn-251", "remove": "/avisos/quitar?t=abc"},
         {"name": "Sheoldred, the Apocalypse", "set": "DMU", "number": 107, "finish": "normal", "price_cents": 185000,
          "url": "/cartas/mtg/dmu-107", "remove": "/avisos/quitar?t=def"}]
QUOTE = {"id": 42, "cash_total_cents": 91000, "credit_total_cents": 104650,
         "lines": [{"quantity": 1, "name": "Sheoldred, the Apocalypse", "set_code": "dmu", "number": 107, "finish": "normal",
                    "condition": "NM", "offer_cents": 80000},
                   {"quantity": 2, "name": "Lightning Bolt", "set_code": "2x2", "number": 117, "finish": "foil",
                    "condition": "LP", "offer_cents": 5500}]}
EVENT = {"title": "Riftbound · Nexus Night", "when": "viernes 8 de enero, 19:00", "place": "Mesa grande"}

STORE = {"name": "Sector Seven", "address": "Av Guadalupe 5347-Loc 9, Arcos de Guadalupe, 45037 Zapopan, Jal.",
         "maps_url": "https://maps.google.com/?q=Sector+Seven", "whatsapp": "5213300000000", "instagram": "sectorseven.mx"}

SAMPLES: dict[str, dict] = {
    "set_password": {"name": "Carlos", "url": "/contrasena/tok"},
    "set_password (staff)": {"name": "Luis", "url": "/contrasena/tok", "staff": True},
    "reset_password": {"name": "Carlos", "url": "/contrasena/tok"},
    "welcome": {"name": "Ana", "url": "/verificar/tok"},
    "verify_email": {"name": "Ana", "url": "/verificar/tok"},
    "event_signup": {"name": "Ana", "url": "/eventos/12", **EVENT},
    "event_signup (espera)": {"name": "Ana", "url": "/eventos/12", "waitlist": True, **EVENT},
    "event_spot": {"name": "Ana", "url": "/eventos/12", **EVENT},
    "event_reminder": {"name": "Ana", "url": "/eventos/12", **EVENT},
    "event_cancelled": {"name": "Ana", "url": "/eventos", **EVENT},
    "private_received": {"name": "Ana", "url": "/cuenta", "when": "sábado 16 de enero, 16:00", "place": "Sala privada", "people": 12},
    "private_accepted": {"name": "Ana", "url": "/cuenta", "when": "sábado 16 de enero, 16:00", "place": "Sala privada",
                         "reply": "Les dejamos la mesa grande y los juegos de la ludoteca."},
    "private_proposed": {"name": "Ana", "url": "/cuenta", "when": "domingo 17 de enero, 13:00", "place": "Sala privada"},
    "private_declined": {"name": "Ana", "url": "/eventos-privados", "when": "sábado 16 de enero, 16:00"},
    "taller_received": {"name": "Ana", "url": "/taller", "request_id": 7},
    "taller_quote": {"name": "Ana", "url": "/taller", "request_id": 7, "price": "$350.00", "days": 4,
                     "reply": "La imprimimos en PLA morado, 12 cm."},
    "taller_rejected": {"name": "Ana", "url": "/taller", "request_id": 7, "reply": "El archivo trae partes muy delgadas."},
    "order_ready": {"name": "Ana López", "url": URL, "order_id": 128, "pickup_date": "2027-01-03"},
    "order_ready (pagado)": {"name": "Ana", "url": URL, "order_id": 128, "pickup_date": "2027-01-03", "paid": True},
    "order_paid": {"name": "Ana", "url": URL, "order_id": 128, "pickup_date": "2027-01-03"},
    "order_cancelled": {"name": "Ana", "url": URL, "order_id": 128},
    "order_cancelled (reembolso)": {"name": "Ana", "url": URL, "order_id": 128, "refund_cents": 46400, "refund_to": "mercadopago"},
    "payment_alert": {"name": "Carlos", "url": "/tienda/pedidos", "order_id": 128,
                      "what": "el cliente desconoció el cargo (contracargo); revísalo en Mercado Pago"},
    "redeem_code": {"name": "Ana", "url": "", "code": "483920"},
    "reengagement": {"name": "Ana", "url": "/", "days": 60, "credit_cents": 12500, "points": 340, "unsubscribe": "/baja?t=abc"},
    "stock_alert": {"name": "Ana", "url": "/cuenta/avisos", "items": ITEMS},
    "buylist_quote": {"name": "Ana", "url": "/vende/42", "quote": QUOTE, "valid_until": "martes 5 de enero"},
}


def _absolute(ctx: dict, base: str) -> dict:
    def fix(v):
        if isinstance(v, str) and v.startswith("/"):
            return base + v
        if isinstance(v, dict):
            return {k: fix(x) for k, x in v.items()}
        if isinstance(v, list):
            return [fix(x) for x in v]
        return v
    return {k: fix(v) for k, v in ctx.items()}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/email-previews")
    ap.add_argument("--base", default="http://localhost")
    ap.add_argument("--locale", default="es")
    args = ap.parse_args(argv)
    from app.config import settings
    settings.public_base_url = args.base
    from app.email.templates import render
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for label, ctx in SAMPLES.items():
        name = label.split(" ")[0]
        subject, text, html = render(name, args.locale, store=STORE, **_absolute(ctx, args.base))
        fn = label.replace(" ", "_").replace("(", "").replace(")", "") + ".html"
        (out / fn).write_text(html, encoding="utf-8")
        (out / fn.replace(".html", ".txt")).write_text(f"Subject: {subject}\n\n{text}", encoding="utf-8")
        rows.append(f'<li><a href="{fn}">{escape(label)}</a> — {escape(subject)}</li>')
    (out / "index.html").write_text("<meta charset=utf-8><h1>Correos</h1><ul>" + "".join(rows) + "</ul>", encoding="utf-8")
    print(f"{len(rows)} previews in {out}")


if __name__ == "__main__":
    main()

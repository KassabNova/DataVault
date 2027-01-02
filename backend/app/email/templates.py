"""Email templates per locale. Plain Python so there is no template engine to
configure; each returns (subject, text, html)."""
from html import escape

_BRAND = "Sector Seven"


def _html(title: str, paragraphs: list[str], button: tuple[str, str] | None, footer: str) -> str:
    body = "".join(f'<p style="margin:0 0 14px">{p}</p>' for p in paragraphs)
    cta = ""
    if button:
        label, url = button
        cta = (f'<p style="margin:24px 0"><a href="{escape(url)}" style="background:#5d00ff;color:#fff;'
               f'padding:12px 22px;text-decoration:none;font-weight:600;display:inline-block">{escape(label)}</a></p>'
               f'<p style="font-size:12px;color:#8a7fa8;word-break:break-all">{escape(url)}</p>')
    return (f'<div style="background:#07050d;padding:32px;font-family:system-ui,sans-serif;color:#e4def5">'
            f'<div style="max-width:520px;margin:auto;background:#160e29;border:1px solid #2c1b52;padding:28px">'
            f'<p style="font-family:monospace;letter-spacing:.3em;color:#22e6ff;font-size:11px;margin:0 0 8px">// {_BRAND.upper()}</p>'
            f'<h1 style="color:#fff;font-size:22px;margin:0 0 16px">{escape(title)}</h1>{body}{cta}'
            f'<p style="font-size:12px;color:#8a7fa8;margin-top:24px">{footer}</p></div></div>')


TEMPLATES = {
    ("set_password", "es"): lambda name, url, staff=False: (
        f"{'Activa tu cuenta de staff' if staff else 'Crea tu contraseña'} · {_BRAND}",
        ["Hola " + escape(name) + ",",
         ("Te dieron de alta como staff en Sector Seven." if staff else "Te creamos una cuenta en Sector Seven.")
         + " Elige tu contraseña con este enlace. Vence en 48 horas y solo se puede usar una vez."],
        ("Crear contraseña", url),
        "Si no esperabas este correo, ignóralo."),
    ("set_password", "en"): lambda name, url, staff=False: (
        f"{'Activate your staff account' if staff else 'Set your password'} · {_BRAND}",
        ["Hi " + escape(name) + ",",
         ("You were added as staff at Sector Seven." if staff else "We created an account for you at Sector Seven.")
         + " Choose your password with this link. It expires in 48 hours and works once."],
        ("Set password", url),
        "If you weren't expecting this, ignore it."),
    ("reset_password", "es"): lambda name, url, staff=False: (
        f"Restablece tu contraseña · {_BRAND}",
        ["Hola " + escape(name) + ",",
         "Pediste cambiar tu contraseña. Usa este enlace; vence en 48 horas y solo se puede usar una vez."],
        ("Cambiar contraseña", url),
        "Si no lo pediste tú, ignora este correo: tu contraseña no cambia."),
    ("reset_password", "en"): lambda name, url, staff=False: (
        f"Reset your password · {_BRAND}",
        ["Hi " + escape(name) + ",",
         "You asked to change your password. Use this link; it expires in 48 hours and works once."],
        ("Change password", url),
        "If you didn't ask for this, ignore this email: your password stays the same."),
    ("welcome", "es"): lambda name, url, staff=False: (
        f"¡Bienvenido a {_BRAND}!",
        ["Hola " + escape(name) + ", tu cuenta ya está lista.",
         "Con ella puedes apartar cartas y producto en línea para recogerlos en tienda, seguir tus pedidos "
         "y, muy pronto, inscribirte a torneos y juntar puntos en cada compra.",
         "Te esperamos en la tienda: pregunta por los torneos de la semana.",
         "Confirma tu correo con este botón (el enlace vence en 7 días)."],
        ("Confirmar mi correo", url),
        "Recibes este correo porque creaste una cuenta en Sector Seven."),
    ("welcome", "en"): lambda name, url, staff=False: (
        f"Welcome to {_BRAND}!",
        ["Hi " + escape(name) + ", your account is ready.",
         "Reserve cards and products online and pick them up in store, follow your orders and, soon, "
         "sign up for tournaments and earn points on every purchase.",
         "Please confirm your email with this button (the link expires in 7 days)."],
        ("Confirm my email", url),
        "You get this email because you created a Sector Seven account."),
    ("verify_email", "es"): lambda name, url, staff=False: (
        f"Confirma tu correo · {_BRAND}",
        ["Hola " + escape(name) + ",",
         "Confirma que este correo es tuyo para que te lleguen tus pedidos, puntos y avisos de la tienda. "
         "El enlace vence en 7 días y solo se puede usar una vez."],
        ("Confirmar mi correo", url),
        "Si no tienes cuenta en Sector Seven, ignora este correo."),
    ("verify_email", "en"): lambda name, url, staff=False: (
        f"Confirm your email · {_BRAND}",
        ["Hi " + escape(name) + ",",
         "Confirm this email is yours so your orders, points and store notices reach you. "
         "The link expires in 7 days and works once."],
        ("Confirm my email", url),
        "If you don't have a Sector Seven account, ignore this email."),
    ("event_signup", "es"): lambda name, url, title="", when="", place="", waitlist=False, staff=False: (
        (f"Estás en la lista de espera · {escape(title)}" if waitlist else f"Te inscribiste · {escape(title)}"),
        ["Hola " + escape(name) + ",",
         (f"El evento <b>{escape(title)}</b> está lleno, así que quedaste en la <b>lista de espera</b>. "
          "Si se libera un lugar te avisamos por correo." if waitlist else
          f"Quedaste inscrito en <b>{escape(title)}</b>."),
         f"Cuándo: <b>{escape(when)}</b>" + (f"<br>Dónde: {escape(place)}" if place else ""),
         "Si ya no puedes venir, cancela desde el evento o desde Mi cuenta para que alguien más tome tu lugar."],
        ("Ver el evento", url),
        "Recibes este correo porque te inscribiste a un evento de Sector Seven."),
    ("event_spot", "es"): lambda name, url, title="", when="", place="", staff=False: (
        f"¡Se liberó un lugar! · {escape(title)}",
        ["Hola " + escape(name) + ",",
         f"Se liberó un lugar en <b>{escape(title)}</b> y ya es tuyo: pasaste de la lista de espera a inscrito.",
         f"Cuándo: <b>{escape(when)}</b>" + (f"<br>Dónde: {escape(place)}" if place else ""),
         "Si ya no puedes venir, cancela para que pase la siguiente persona."],
        ("Ver el evento", url),
        "Recibes este correo porque estabas en la lista de espera de un evento de Sector Seven."),
    # E9 task 9: private events. `when` is the requested (or proposed) date and time, `place` the space.
    ("private_received", "es"): lambda name, url, when="", place="", people=0, **_: (
        f"Recibimos tu solicitud · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Recibimos tu solicitud de evento privado para el <b>{escape(when)}</b>" + (f" en {escape(place)}" if place else "") + f", {people} personas.",
         "Te respondemos por correo en cuanto la revisemos. Puedes ver su estado en Mi cuenta."],
        ("Ver mi solicitud", url),
        "Recibes este correo porque pediste un evento privado en Sector Seven."),
    ("private_accepted", "es"): lambda name, url, when="", place="", reply="", **_: (
        f"¡Tu evento está confirmado! · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Confirmamos tu evento privado el <b>{escape(when)}</b>" + (f" en {escape(place)}" if place else "") + ".",
         *([escape(reply)] if reply else []),
         "Si necesitas cambiar algo, responde a este correo o escríbenos por WhatsApp."],
        ("Ver en Mi cuenta", url),
        "Recibes este correo porque pediste un evento privado en Sector Seven."),
    ("private_proposed", "es"): lambda name, url, when="", place="", reply="", **_: (
        f"Te proponemos otra fecha · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"No tenemos lugar a la hora que pediste. Te proponemos el <b>{escape(when)}</b>" + (f" en {escape(place)}" if place else "") + ".",
         *([escape(reply)] if reply else []),
         "Si te funciona, acéptala desde Mi cuenta y queda confirmada."],
        ("Aceptar o rechazar", url),
        "Recibes este correo porque pediste un evento privado en Sector Seven."),
    ("private_declined", "es"): lambda name, url, when="", place="", reply="", **_: (
        f"Sobre tu solicitud de evento · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Lo sentimos: no podemos recibir tu evento del <b>{escape(when)}</b>.",
         *([escape(reply)] if reply else []),
         "Con gusto vemos otra fecha: pídela de nuevo o escríbenos por WhatsApp."],
        ("Ver otras opciones", url),
        "Recibes este correo porque pediste un evento privado en Sector Seven."),
    ("event_reminder", "es"): lambda name, url, title="", when="", place="", staff=False: (
        f"Mañana: {escape(title)} · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Te recordamos que mañana es <b>{escape(title)}</b> y estás inscrito.",
         f"Cuándo: <b>{escape(when)}</b>" + (f"<br>Dónde: {escape(place)}" if place else ""),
         "¿Ya no puedes venir? Cancela desde el evento para dejarle tu lugar a alguien más."],
        ("Ver el evento", url),
        "Recibes este correo porque te inscribiste a un evento de Sector Seven."),
    ("event_cancelled", "es"): lambda name, url, title="", when="", place="", staff=False: (
        f"Se canceló: {escape(title)} · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Lo sentimos: el evento <b>{escape(title)}</b> del {escape(when)} se canceló.",
         "Consulta la cartelera para ver los próximos eventos."],
        ("Ver la cartelera", url),
        "Recibes este correo porque estabas inscrito a este evento de Sector Seven."),
    ("taller_received", "es"): lambda name, url, request_id=0, staff=False: (
        f"Recibimos tu solicitud del Taller #{request_id} · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Recibimos tu solicitud <b>#{request_id}</b> para una pieza impresa en 3D. La revisamos y te respondemos "
         "por correo con el precio y el tiempo de entrega. No pagas nada hasta que aceptes."],
        ("Ver mi solicitud", url),
        "Recibes este correo porque pediste una pieza al Taller de Sector Seven."),
    ("taller_quote", "es"): lambda name, url, request_id=0, price="", days=0, reply="", staff=False: (
        f"Tu cotización del Taller #{request_id} · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Ya revisamos tu solicitud <b>#{request_id}</b>: <b>{escape(str(price))}</b> (IVA incluido), "
         f"lista en unos <b>{int(days)} días</b> después de que aceptes.",
         *([escape(reply)] if reply else []),
         "Si te late, acéptala desde tu cuenta y la ponemos en la impresora. Pagas al recogerla."],
        ("Ver y aceptar", url),
        "Recibes este correo porque pediste una pieza al Taller de Sector Seven."),
    ("taller_rejected", "es"): lambda name, url, request_id=0, reply="", staff=False: (
        f"Sobre tu solicitud del Taller #{request_id} · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Revisamos tu solicitud <b>#{request_id}</b> y por ahora no podemos hacerla.",
         *([escape(reply)] if reply else []),
         "Si quieres, escríbenos y lo platicamos."],
        ("Ver el Taller", url),
        "Recibes este correo porque pediste una pieza al Taller de Sector Seven."),
    ("order_ready", "es"): lambda name, url, order_id=0, pickup_date="", paid=False, staff=False: (
        f"Tu pedido #{order_id} está listo · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Tu pedido <b>#{order_id}</b> ya está apartado y listo para recoger en tienda"
         + (f" a partir del {escape(str(pickup_date))}" if pickup_date else "") + ".",
         "Ya está pagado; sólo menciona tu número de pedido en caja." if paid else
         "Pagas al recogerlo, en efectivo, tarjeta o transferencia. Menciona tu número de pedido en caja."],
        ("Ver mi pedido", url),
        "Recibes este correo porque hiciste un pedido en Sector Seven."),
    ("order_ready", "en"): lambda name, url, order_id=0, pickup_date="", paid=False, staff=False: (
        f"Your order #{order_id} is ready · {_BRAND}",
        ["Hi " + escape(name) + ",",
         f"Your order <b>#{order_id}</b> is set aside and ready for pickup in store"
         + (f" from {escape(str(pickup_date))}" if pickup_date else "") + ".",
         "It is already paid; just give your order number at the counter." if paid else
         "You pay at pickup, by cash, card or transfer. Give your order number at the counter."],
        ("See my order", url),
        "You get this email because you placed an order at Sector Seven."),
    ("order_paid", "es"): lambda name, url, order_id=0, pickup_date="", staff=False: (
        f"Recibimos tu pago del pedido #{order_id} · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Mercado Pago nos confirmó el pago de tu pedido <b>#{order_id}</b>. ¡Gracias!",
         "Te avisamos cuando esté listo para recoger"
         + (f" (lo apartamos para el {escape(str(pickup_date))})" if pickup_date else "") + "."],
        ("Ver mi pedido", url),
        "Recibes este correo porque hiciste un pedido en Sector Seven."),
    ("order_paid", "en"): lambda name, url, order_id=0, pickup_date="", staff=False: (
        f"We received your payment for order #{order_id} · {_BRAND}",
        ["Hi " + escape(name) + ",",
         f"Mercado Pago confirmed the payment for your order <b>#{order_id}</b>. Thank you!",
         "We will let you know when it is ready for pickup"
         + (f" (set aside for {escape(str(pickup_date))})" if pickup_date else "") + "."],
        ("See my order", url),
        "You get this email because you placed an order at Sector Seven."),
    ("order_cancelled", "es"): lambda name, url, order_id=0, pickup_date="", staff=False: (
        f"Pedido #{order_id} cancelado · {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Cancelamos tu pedido <b>#{order_id}</b> y liberamos los artículos. No se te cobró nada.",
         "Si fue un error o quieres hacer otro pedido, escríbenos o visítanos en tienda."],
        ("Ver mi pedido", url),
        "Recibes este correo porque hiciste un pedido en Sector Seven."),
    ("order_cancelled", "en"): lambda name, url, order_id=0, pickup_date="", staff=False: (
        f"Order #{order_id} cancelled · {_BRAND}",
        ["Hi " + escape(name) + ",",
         f"We cancelled your order <b>#{order_id}</b> and released the items. You were not charged.",
         "If this was a mistake or you want to order again, write to us or visit the store."],
        ("See my order", url),
        "You get this email because you placed an order at Sector Seven."),
    ("redeem_code", "es"): lambda name, url, code="", staff=False: (
        f"Tu código para canjear puntos: {code} · {_BRAND}",
        ["Hola " + escape(name) + ",", f"Dale este código al personal en caja para canjear tus puntos: <b style=\"font-size:22px;letter-spacing:4px\">{escape(code)}</b>",
         "Vence en 10 minutos. Si no estás en la tienda, ignora este correo."],
        None, "Recibes este correo porque alguien pidió canjear puntos de tu cuenta en Sector Seven."),
    ("redeem_code", "en"): lambda name, url, code="", staff=False: (
        f"Your code to redeem points: {code} · {_BRAND}",
        ["Hi " + escape(name) + ",", f"Give this code to the staff at the counter to redeem your points: <b>{escape(code)}</b>",
         "It expires in 10 minutes. If you're not at the store, ignore this email."],
        None, "You get this email because someone asked to redeem points on your Sector Seven account."),
    ("reengagement", "es"): lambda name, url, days=60, credit_cents=0, points=0, unsubscribe="", staff=False: (
        f"Te extrañamos en {_BRAND}",
        ["Hola " + escape(name) + ",",
         f"Hace {days} días que no te vemos por la tienda. Hay torneos cada semana y producto nuevo.",
         (f"Tienes <b>${credit_cents / 100:,.2f}</b> de crédito de tienda y <b>{points}</b> puntos para usar en caja. No vencen."
          if credit_cents > 0 or points > 0 else "Cada compra te da puntos para canjear en caja."),
         f'<span style="font-size:12px">¿No quieres más correos como este? Date de baja: <a href="{escape(unsubscribe)}">{escape(unsubscribe)}</a></span>'],
        ("Ver la tienda", url), "Recibes este correo porque aceptaste noticias de Sector Seven."),
    ("reengagement", "en"): lambda name, url, days=60, credit_cents=0, points=0, unsubscribe="", staff=False: (
        f"We miss you at {_BRAND}",
        ["Hi " + escape(name) + ",", f"We haven't seen you at the store in {days} days. There are tournaments every week and new product.",
         (f"You have <b>${credit_cents / 100:,.2f}</b> of store credit and <b>{points}</b> points to use at the counter. They don't expire."
          if credit_cents > 0 or points > 0 else "Every purchase earns points you can redeem at the counter."),
         f'<span style="font-size:12px">Don\'t want these emails? Unsubscribe: <a href="{escape(unsubscribe)}">{escape(unsubscribe)}</a></span>'],
        ("Visit the shop", url), "You get this email because you agreed to news from Sector Seven."),
}


_FIN = {"normal": "", "foil": "Foil", "etched": "Etched", "reverse": "Reverse Holo", "cold": "Cold Foil", "rainbow": "Rainbow Foil",
        "limited": "Limited", "first": "1st Edition", "first_foil": "1st Ed. Foil", "first_cold": "1st Ed. Cold Foil",
        "first_rainbow": "1st Ed. Rainbow Foil"}


def _alert_lines(items, remove_word):
    out = []
    for i in items:
        fin = _FIN.get(i["finish"], i["finish"])
        label = f'{escape(i["name"])} ({escape(i["set"])} {escape(str(i["number"]))}{" / " + fin if fin else ""})'
        # the URLs are also written out, so the plain-text part keeps them
        out.append(f'<a href="{escape(i["url"])}" style="color:#22e6ff">{label}</a> · <b>${i["price_cents"] / 100:,.2f}</b><br>\n'
                   f'<span style="font-size:11px;color:#8a7fa8;word-break:break-all">{escape(i["url"])}</span><br>\n'
                   f'<span style="font-size:12px">{remove_word}: <a href="{escape(i["remove"])}" style="color:#8a7fa8">{escape(i["remove"])}</a></span>')
    return out


def _stock_alert_es(name, items, url, staff=False):
    first = items[0]["name"] if items else ""
    subject = f"Llegó {first}" + (f" y {len(items) - 1} más" if len(items) > 1 else "") + f" · {_BRAND}"
    return (subject, ["Hola " + escape(name) + ",", "Nos pediste avisarte cuando llegara. Ya está en la tienda en línea:",
                      *_alert_lines(items, "Ya no me avises de esta"),
                      "Las piezas se apartan al pedirlas, así que puede agotarse. Este aviso ya se cerró; si la quieres seguir esperando, pídelo de nuevo en la carta."],
            ("Ver mis avisos", url), "Recibes este correo porque pediste un aviso de existencia en Sector Seven.")


def _stock_alert_en(name, items, url, staff=False):
    first = items[0]["name"] if items else ""
    subject = f"{first}" + (f" and {len(items) - 1} more" if len(items) > 1 else "") + f" is in stock · {_BRAND}"
    return (subject, ["Hi " + escape(name) + ",", "You asked us to tell you when it arrived. It's in the online store now:",
                      *_alert_lines(items, "Stop telling me about this one"),
                      "Copies are held when ordered, so it can sell out. This alert is now closed; ask again on the card page to keep waiting."],
            ("My alerts", url), "You get this email because you asked for a stock alert at Sector Seven.")


TEMPLATES[("stock_alert", "es")] = _stock_alert_es
TEMPLATES[("stock_alert", "en")] = _stock_alert_en


def _quote_lines(lines):
    out = []
    for ln in lines:
        fin = _FIN.get(ln["finish"], ln["finish"])
        out.append(f'{ln["quantity"]} × {escape(ln["name"])} ({escape(str(ln.get("set_code") or "").upper())} '
                   f'{escape(str(ln.get("number") or ""))}{" / " + fin if fin else ""}, {escape(ln["condition"])}) · '
                   f'<b>${ln["offer_cents"] * ln["quantity"] / 100:,.2f}</b>')
    return "<br>\n".join(out)


def _buylist_quote_es(name, quote, valid_until, url):
    return (f"Tu cotización #{quote['id']} · {_BRAND}",
            ["Hola " + escape(name) + ",",
             f"Recibimos tu lista. Te la compramos por <b>${quote['cash_total_cents'] / 100:,.2f}</b> en efectivo o "
             f"<b>${quote['credit_total_cents'] / 100:,.2f}</b> en crédito de tienda, si las cartas están en la condición que indicaste.",
             _quote_lines(quote["lines"]),
             f"La cotización vale hasta el <b>{escape(valid_until)}</b>. Trae las cartas a la tienda y di tu número de "
             f"cotización (#{quote['id']}). Las revisamos en el mostrador; si alguna está en otra condición, su precio cambia."],
            ("Ver mi cotización", url), "Recibes este correo porque enviaste una lista en sectorseven.mx/vende.")


def _buylist_quote_en(name, quote, valid_until, url):
    return (f"Your quote #{quote['id']} · {_BRAND}",
            ["Hi " + escape(name) + ",",
             f"We got your list. We'll buy it for <b>${quote['cash_total_cents'] / 100:,.2f}</b> cash or "
             f"<b>${quote['credit_total_cents'] / 100:,.2f}</b> in store credit, if the cards are in the condition you chose.",
             _quote_lines(quote["lines"]),
             f"The quote is valid until <b>{escape(valid_until)}</b>. Bring the cards to the store and give us your quote "
             f"number (#{quote['id']}). We check them at the counter; a card in another condition gets another price."],
            ("See my quote", url), "You get this email because you sent a list at sectorseven.mx/vende.")


TEMPLATES[("buylist_quote", "es")] = _buylist_quote_es
TEMPLATES[("buylist_quote", "en")] = _buylist_quote_en


def render(template: str, locale: str, **ctx) -> tuple[str, str, str]:
    fn = TEMPLATES.get((template, locale)) or TEMPLATES[(template, "es")]
    subject, paragraphs, button, footer = fn(**ctx)
    import re
    plain = [re.sub(r"<[^>]+>", "", p) for p in paragraphs]
    text = "\n\n".join(plain + ([f"{button[0]}: {button[1]}"] if button else []) + [footer])
    return subject, text, _html(subject.split(" · ")[0], paragraphs, button, footer)

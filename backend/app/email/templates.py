"""Email templates per locale, with the Sector Seven look (docs/DESIGN.md): dark panels, the violet logo purple, cyan
`// kickers`, the red-panda mascot in a pose that fits the message, a details card, one clear button and a footer
with the store's address and contacts.

Each template returns a `Mail`; `render` turns it into (subject, text, html). The plain-text part is built from the
same pieces, so every link and amount is also readable without HTML. Email HTML is tables and inline styles only
(Gmail, Outlook and Apple Mail strip <style> and most CSS); images are PNG on the public site (`/brand/email/`) with
alt text, and the message still reads when a client blocks images.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from html import escape, unescape

_BRAND = "Sector Seven"

INK, NIGHT, PANEL, LINE, WALL = "#07050d", "#0e0919", "#160e29", "#2c1b52", "#3a1780"
VIOLET, NEON, CYAN, PINK, LIME = "#5d00ff", "#a27bff", "#22e6ff", "#ff2bd6", "#ceff05"
TEXT, MUTED = "#e4def5", "#8a7fa8"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
MONO = "'SFMono-Regular',Menlo,Consolas,'Liberation Mono',monospace"


@dataclass
class Item:
    """One row of a list (a card that arrived, a line of a buylist quote)."""
    title: str                     # plain text; escaped when rendered
    right: str = ""                # amount, plain text
    sub: str = ""                  # small second line, plain text
    link: str | None = None        # the title links here
    extra_links: list[tuple[str, str]] = field(default_factory=list)   # (label, url) small links under it


@dataclass
class Mail:
    subject: str
    kicker: str                    # small cyan line over the headline, e.g. "pedido #128"
    title: str                     # headline (plain text)
    intro: list[str]               # paragraphs (may hold <b>; values already escaped)
    mascot: str = "thumbsup"       # pose in /brand/email/mascot-<pose>.png
    accent: str = VIOLET           # top edge of the hero
    details: list[tuple[str, str]] = field(default_factory=list)   # (label, value html)
    items: list[Item] = field(default_factory=list)
    after: list[str] = field(default_factory=list)
    button: tuple[str, str] | None = None
    code: str | None = None        # a big code to read out at the counter
    signoff: str = ""
    footer: str = ""               # why you get this email
    unsubscribe: tuple[str, str] | None = None   # (label, url)
    preheader: str = ""            # inbox preview text


def _first(name: str) -> str:
    return escape((name or "").strip().split(" ")[0] or "")


_DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
           "noviembre", "diciembre"]


def _day(value) -> str:
    """'2027-01-03' → 'domingo 3 de enero'; anything else is returned as given."""
    try:
        d = date.fromisoformat(str(value))
    except ValueError:
        return escape(str(value))
    return f"{_DAYS[d.weekday()]} {d.day} de {_MONTHS[d.month - 1]}"


def _money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


# --- layout --------------------------------------------------------------------------------------------------------

def _button(label: str, url: str) -> str:
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:26px 0 8px">'
            f'<tr><td bgcolor="{VIOLET}" style="background:{VIOLET};border-bottom:3px solid {CYAN}">'
            f'<a href="{escape(url)}" style="display:inline-block;padding:14px 28px;font-family:{FONT};font-size:16px;'
            f'font-weight:700;color:#ffffff;text-decoration:none">{escape(label)} &rarr;</a></td></tr></table>'
            f'<p style="margin:0 0 4px;font-family:{FONT};font-size:11px;line-height:16px;color:{MUTED};word-break:break-all">'
            f'¿No funciona el botón? Copia este enlace: {escape(url)}</p>')


def _details(rows: list[tuple[str, str]]) -> str:
    cells = "".join(
        f'<tr><td style="padding:10px 16px;border-top:1px solid {LINE};font-family:{MONO};font-size:10px;letter-spacing:2px;'
        f'text-transform:uppercase;color:{MUTED};white-space:nowrap;vertical-align:top;width:1%">{escape(k)}</td>'
        f'<td style="padding:10px 16px;border-top:1px solid {LINE};font-family:{FONT};font-size:15px;line-height:21px;color:#ffffff">{v}</td></tr>'
        for k, v in rows)
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{NIGHT}" '
            f'style="background:{NIGHT};border:1px solid {LINE};border-left:3px solid {VIOLET};margin:20px 0">{cells}</table>')


def _items(items: list[Item]) -> str:
    rows = []
    for i in items:
        title = (f'<a href="{escape(i.link)}" style="color:#ffffff;text-decoration:none;font-weight:600">{escape(i.title)}</a>'
                 if i.link else f'<span style="color:#ffffff;font-weight:600">{escape(i.title)}</span>')
        sub = f'<br><span style="font-size:12px;color:{MUTED}">{escape(i.sub)}</span>' if i.sub else ""
        links = "".join(f'<br><a href="{escape(u)}" style="font-size:12px;color:{MUTED}">{escape(lbl)}</a>' for lbl, u in i.extra_links)
        rows.append(f'<tr><td style="padding:12px 16px;border-top:1px solid {LINE};font-family:{FONT};font-size:15px;line-height:21px">'
                    f'{title}{sub}{links}</td>'
                    f'<td align="right" style="padding:12px 16px;border-top:1px solid {LINE};font-family:{FONT};font-size:15px;'
                    f'font-weight:700;color:{CYAN};white-space:nowrap;vertical-align:top">{escape(i.right)}</td></tr>')
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{NIGHT}" '
            f'style="background:{NIGHT};border:1px solid {LINE};margin:20px 0">{"".join(rows)}</table>')


def _code(code: str) -> str:
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:22px 0">'
            f'<tr><td align="center" bgcolor="{NIGHT}" style="background:{NIGHT};border:1px dashed {NEON};padding:20px">'
            f'<span style="font-family:{MONO};font-size:34px;font-weight:700;letter-spacing:10px;color:{LIME}">{escape(code)}</span>'
            f'</td></tr></table>')


def _paras(ps: list[str]) -> str:
    return "".join(f'<p style="margin:0 0 14px;font-family:{FONT};font-size:16px;line-height:24px;color:{TEXT}">{p}</p>' for p in ps)


def _store_lines(store: dict) -> tuple[str, list[str]]:
    """Footer contacts (html, text lines) from the store settings; empty values are left out."""
    bits, text = [], []
    link = f"color:{NEON};text-decoration:none"
    if store.get("address"):
        addr = escape(store["address"])
        bits.append(f'<a href="{escape(store["maps_url"])}" style="{link}">{addr}</a>' if store.get("maps_url") else addr)
        text.append(store["address"])
    contacts = []
    if store.get("whatsapp"):
        u = f"https://wa.me/{store['whatsapp']}"
        contacts.append(f'<a href="{u}" style="{link}">WhatsApp</a>')
        text.append(f"WhatsApp: {u}")
    if store.get("instagram"):
        u = f"https://instagram.com/{store['instagram']}"
        contacts.append(f'<a href="{u}" style="{link}">@{escape(store["instagram"])}</a>')
        text.append(f"Instagram: {u}")
    if store.get("site"):
        contacts.append(f'<a href="{escape(store["site"])}" style="{link}">{escape(re.sub(r"^https?://", "", store["site"]))}</a>')
    if contacts:
        bits.append(" &nbsp;·&nbsp; ".join(contacts))
    return "<br>".join(bits), text


def _html(m: Mail, base: str, store: dict) -> str:
    img = f"{base}/brand/email"
    name = escape(store.get("name") or _BRAND)
    contacts, _ = _store_lines(store)
    pre = escape(m.preheader or re.sub(r"<[^>]+>", "", m.intro[1] if len(m.intro) > 1 else (m.intro[0] if m.intro else "")))[:140]
    body = _paras(m.intro)
    if m.code:
        body += _code(m.code)
    if m.details:
        body += _details(m.details)
    if m.items:
        body += _items(m.items)
    body += _paras(m.after)
    if m.button:
        body += _button(*m.button)
    if m.signoff:
        body += (f'<p style="margin:26px 0 0;font-family:{FONT};font-size:15px;line-height:22px;color:{TEXT}">{m.signoff}<br>'
                 f'<span style="font-family:{MONO};font-size:11px;letter-spacing:2px;color:{CYAN}">— EL EQUIPO DE {name.upper()}</span></p>')
    unsub = (f'<br><a href="{escape(m.unsubscribe[1])}" style="color:{MUTED}">{escape(m.unsubscribe[0])}</a>' if m.unsubscribe else "")
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><meta name="supported-color-schemes" content="dark"><title>{escape(m.title)}</title></head>
<body style="margin:0;padding:0;background:{INK}">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:{INK}">{pre}&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{INK}" style="background:{INK}">
<tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:580px">
<tr><td style="padding:0 2px 16px"><a href="{escape(base)}"><img src="{img}/wordmark.png" width="150" alt="SECTOR SEVEN"
  style="display:block;border:0;width:150px;height:auto;font-family:{MONO};font-size:20px;font-weight:700;letter-spacing:4px;color:#ffffff"></a></td>
  <td align="right" style="padding:0 2px 16px;font-family:{MONO};font-size:10px;letter-spacing:3px;color:{CYAN}">TCG · JUEGOS DE MESA · GDL</td></tr>
<tr><td colspan="2" bgcolor="{WALL}" style="background:{WALL};background-image:linear-gradient(135deg,{WALL} 0%,{PANEL} 55%,{INK} 100%);
  border:1px solid {LINE};border-top:4px solid {m.accent}">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
  <td style="padding:28px 8px 24px 28px;vertical-align:middle">
    <p style="margin:0 0 10px;font-family:{MONO};font-size:11px;letter-spacing:4px;text-transform:uppercase;color:{CYAN}">// {escape(m.kicker)}</p>
    <h1 style="margin:0;font-family:{FONT};font-size:28px;line-height:34px;font-weight:800;color:#ffffff">{escape(m.title)}</h1></td>
  <td width="130" align="right" style="padding:16px 20px 0 0;vertical-align:bottom"><img src="{img}/mascot-{m.mascot}.png" width="120" alt=""
    style="display:block;border:0;width:120px;height:auto"></td></tr></table></td></tr>
<tr><td colspan="2" bgcolor="{PANEL}" style="background:{PANEL};border:1px solid {LINE};border-top:0;padding:28px">{body}</td></tr>
<tr><td colspan="2" style="padding:22px 4px 0;font-family:{FONT};font-size:12px;line-height:19px;color:{MUTED}">
  <table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>
  <td style="vertical-align:top;padding-right:12px"><img src="{img}/s77-mark.png" width="32" alt="S77" style="display:block;border:0;width:32px;height:auto"></td>
  <td style="font-family:{FONT};font-size:12px;line-height:19px;color:{MUTED}"><b style="color:{TEXT}">{name}</b> · tu sector para jugar<br>{contacts}
  {"<br>" if contacts else ""}<span>{m.footer}</span>{unsub}</td></tr></table></td></tr>
</table></td></tr></table></body></html>"""


def _text(m: Mail, store: dict) -> str:
    def strip(s: str) -> str:
        return unescape(re.sub(r"<[^>]+>", "", s.replace("<br>", "\n"))).strip()
    out = [m.title.upper(), ""]
    out += [strip(p) for p in m.intro]
    if m.code:
        out.append(f"CÓDIGO: {m.code}")
    if m.details:
        out.append("\n".join(f"{k}: {strip(v)}" for k, v in m.details))
    for i in m.items:
        line = i.title + (f" · {i.right}" if i.right else "") + (f"\n  {i.sub}" if i.sub else "")
        if i.link:
            line += f"\n  {i.link}"
        line += "".join(f"\n  {lbl}: {u}" for lbl, u in i.extra_links)
        out.append(line)
    out += [strip(p) for p in m.after]
    if m.button:
        out.append(f"{m.button[0]}: {m.button[1]}")
    if m.signoff:
        out.append(f"{strip(m.signoff)}\n— El equipo de {store.get('name') or _BRAND}")
    _, contacts = _store_lines(store)
    out.append("\n".join(["--", *contacts, strip(m.footer)] + ([f"{m.unsubscribe[0]}: {m.unsubscribe[1]}"] if m.unsubscribe else [])))
    return "\n\n".join(x for x in out if x != "")


# --- templates -----------------------------------------------------------------------------------------------------

def _set_password_es(name, url, staff=False):
    if staff:
        return Mail(f"Activa tu cuenta de staff · {_BRAND}", "staff", "Bienvenido al equipo",
                    [f"Hola {_first(name)},", "Te dieron de alta como <b>staff</b> en Sector Seven. Elige tu contraseña "
                     "y ya puedes entrar a la caja, el inventario y los eventos."],
                    mascot="welcome", button=("Crear mi contraseña", url),
                    after=["El enlace vence en 48 horas y sólo sirve una vez."], signoff="¡Nos vemos en el mostrador!",
                    footer="Si no esperabas este correo, ignóralo.")
    return Mail(f"Crea tu contraseña · {_BRAND}", "tu cuenta", "Tu pase de entrada",
                [f"Hola {_first(name)},", "Te creamos una cuenta en Sector Seven. Sólo falta que elijas tu contraseña."],
                mascot="welcome", button=("Crear mi contraseña", url), after=["El enlace vence en 48 horas y sólo sirve una vez."],
                signoff="¡Te esperamos en la mesa!", footer="Si no esperabas este correo, ignóralo.")


def _set_password_en(name, url, staff=False):
    return Mail(f"{'Activate your staff account' if staff else 'Set your password'} · {_BRAND}", "your account",
                "Welcome to the team" if staff else "Your entry pass",
                [f"Hi {_first(name)},", ("You were added as <b>staff</b> at Sector Seven." if staff else
                                          "We created a Sector Seven account for you.") + " Just choose your password."],
                mascot="welcome", button=("Set my password", url), after=["The link expires in 48 hours and works once."],
                signoff="See you at the table!", footer="If you weren't expecting this, ignore it.")


def _reset_es(name, url, staff=False):
    return Mail(f"Restablece tu contraseña · {_BRAND}", "contraseña", "¿Se te olvidó? Pasa seguido",
                [f"Hola {_first(name)},", "Pediste cambiar tu contraseña. Con este botón eliges una nueva."],
                mascot="tablet", button=("Cambiar contraseña", url), after=["El enlace vence en 48 horas y sólo sirve una vez."],
                footer="Si no lo pediste tú, ignora este correo: tu contraseña no cambia.")


def _reset_en(name, url, staff=False):
    return Mail(f"Reset your password · {_BRAND}", "password", "Forgot it? Happens to everyone",
                [f"Hi {_first(name)},", "You asked to change your password. Pick a new one with this button."],
                mascot="tablet", button=("Change password", url), after=["The link expires in 48 hours and works once."],
                footer="If you didn't ask for this, ignore this email: your password stays the same.")


def _welcome_es(name, url, staff=False):
    return Mail(f"¡Bienvenido al sector! · {_BRAND}", "nuevo jugador", f"¡Bienvenido al sector, {(name or '').split(' ')[0]}!",
                [f"Hola {_first(name)}, tu cuenta ya está lista. Esto es lo que desbloqueaste:"],
                mascot="welcome",
                details=[("Aparta", "Cartas y producto en línea; lo recoges en tienda."),
                         ("Juega", "Torneos y eventos cada semana; inscríbete desde la página."),
                         ("Junta", "Puntos en cada compra para canjear en caja."),
                         ("Vende", "Cotiza tus cartas en línea y tráelas a la tienda.")],
                after=["Primero confirma tu correo con este botón (vence en 7 días):"],
                button=("Confirmar mi correo", url), signoff="¡Que te salgan buenas cartas!",
                footer="Recibes este correo porque creaste una cuenta en Sector Seven.")


def _welcome_en(name, url, staff=False):
    return Mail(f"Welcome to {_BRAND}!", "new player", f"Welcome to the sector, {(name or '').split(' ')[0]}!",
                [f"Hi {_first(name)}, your account is ready. Here's what you unlocked:"], mascot="welcome",
                details=[("Reserve", "Cards and products online; pick them up in store."),
                         ("Play", "Tournaments and events every week."),
                         ("Earn", "Points on every purchase, redeemed at the counter."),
                         ("Sell", "Get a quote for your cards online.")],
                after=["First, confirm your email (the link expires in 7 days):"],
                button=("Confirm my email", url), signoff="May your pulls be good!",
                footer="You get this email because you created a Sector Seven account.")


def _verify_es(name, url, staff=False):
    return Mail(f"Confirma tu correo · {_BRAND}", "tu correo", "¿Este correo es tuyo?",
                [f"Hola {_first(name)},", "Confírmalo para que te lleguen tus pedidos, puntos y avisos de la tienda."],
                mascot="wink", button=("Sí, es mío", url), after=["El enlace vence en 7 días y sólo sirve una vez."],
                footer="Si no tienes cuenta en Sector Seven, ignora este correo.")


def _verify_en(name, url, staff=False):
    return Mail(f"Confirm your email · {_BRAND}", "your email", "Is this email yours?",
                [f"Hi {_first(name)},", "Confirm it so your orders, points and store notices reach you."],
                mascot="wink", button=("Yes, it's mine", url), after=["The link expires in 7 days and works once."],
                footer="If you don't have a Sector Seven account, ignore this email.")


def _event_rows(when, place):
    return [("Cuándo", f"<b>{escape(when)}</b>")] + ([("Dónde", escape(place))] if place else [])


def _event_signup_es(name, url, title="", when="", place="", waitlist=False, staff=False):
    if waitlist:
        return Mail(f"Estás en la lista de espera · {escape(title)}", "lista de espera", "Estás en la fila",
                    [f"Hola {_first(name)},", f"<b>{escape(title)}</b> está lleno, así que te apuntamos en la "
                     "<b>lista de espera</b>. Si alguien suelta su lugar, es tuyo y te avisamos por correo."],
                    mascot="tablet", accent=LIME, details=[("Evento", escape(title)), *_event_rows(when, place)],
                    button=("Ver el evento", url), signoff="Cruzamos los dedos por ti.",
                    footer="Recibes este correo porque te inscribiste a un evento de Sector Seven.")
    return Mail(f"Te inscribiste · {escape(title)}", "inscripción", "¡Estás dentro!",
                [f"Hola {_first(name)},", f"Quedaste inscrito en <b>{escape(title)}</b>. Prepara tu deck."],
                mascot="throw", accent=LIME, details=[("Evento", escape(title)), *_event_rows(when, place)],
                after=["¿Ya no puedes venir? Cancela desde el evento o desde Mi cuenta para que alguien más tome tu lugar."],
                button=("Ver el evento", url), signoff="¡Nos vemos en la mesa!",
                footer="Recibes este correo porque te inscribiste a un evento de Sector Seven.")


def _event_spot_es(name, url, title="", when="", place="", staff=False):
    return Mail(f"¡Se liberó un lugar! · {escape(title)}", "lista de espera", "¡Se abrió un lugar y es tuyo!",
                [f"Hola {_first(name)},", f"Alguien soltó su lugar en <b>{escape(title)}</b> y pasaste de la lista de "
                 "espera a <b>inscrito</b>. No tienes que hacer nada más."],
                mascot="pack", accent=LIME, details=[("Evento", escape(title)), *_event_rows(when, place)],
                after=["Si ya no puedes venir, cancela para que pase la siguiente persona."],
                button=("Ver el evento", url), signoff="¡A barajar!",
                footer="Recibes este correo porque estabas en la lista de espera de un evento de Sector Seven.")


def _event_reminder_es(name, url, title="", when="", place="", staff=False):
    return Mail(f"Mañana: {escape(title)} · {_BRAND}", "mañana se juega", "Mañana se juega",
                [f"Hola {_first(name)},", f"Te recordamos que mañana es <b>{escape(title)}</b> y tienes tu lugar apartado."],
                mascot="throw", accent=LIME, details=[("Evento", escape(title)), *_event_rows(when, place)],
                after=["Trae tu deck, tus micas y ganas de jugar. ¿Ya no puedes venir? Cancela desde el evento para "
                       "dejarle tu lugar a alguien más."],
                button=("Ver el evento", url), signoff="¡Que salgan buenas manos!",
                footer="Recibes este correo porque te inscribiste a un evento de Sector Seven.")


def _event_cancelled_es(name, url, title="", when="", place="", staff=False):
    return Mail(f"Se canceló: {escape(title)} · {_BRAND}", "evento cancelado", "Se canceló el evento",
                [f"Hola {_first(name)},", f"Lo sentimos mucho: <b>{escape(title)}</b> del {escape(when)} se canceló. "
                 "Tu inscripción queda sin efecto."],
                mascot="tableflip", accent=PINK, after=["Hay más torneos y noches de juego en la cartelera."],
                button=("Ver la cartelera", url), signoff="Perdón por el cambio de planes.",
                footer="Recibes este correo porque estabas inscrito a este evento de Sector Seven.")


def _private_rows(when, place, people=0):
    rows = [("Fecha", f"<b>{escape(when)}</b>")]
    if place:
        rows.append(("Espacio", escape(place)))
    if people:
        rows.append(("Personas", str(int(people))))
    return rows


def _private_received_es(name, url, when="", place="", people=0, **_):
    return Mail(f"Recibimos tu solicitud · {_BRAND}", "evento privado", "¡Recibimos tu solicitud!",
                [f"Hola {_first(name)},", "Ya tenemos tu solicitud de evento privado. La revisamos y te respondemos por correo."],
                mascot="tablet", accent=LIME, details=_private_rows(when, place, people),
                after=["Mientras, puedes ver su estado en Mi cuenta."], button=("Ver mi solicitud", url),
                signoff="¡Va a estar épico!", footer="Recibes este correo porque pediste un evento privado en Sector Seven.")


def _private_accepted_es(name, url, when="", place="", reply="", **_):
    return Mail(f"¡Tu evento está confirmado! · {_BRAND}", "evento privado", "¡Tu evento está confirmado!",
                [f"Hola {_first(name)},", "Apartamos el lugar para tu evento privado."],
                mascot="thumbsup", accent=LIME, details=_private_rows(when, place),
                after=([f"<i>«{escape(reply)}»</i>"] if reply else []) + ["¿Necesitas cambiar algo? Responde a este correo o escríbenos por WhatsApp."],
                button=("Ver en Mi cuenta", url), signoff="¡Los esperamos!",
                footer="Recibes este correo porque pediste un evento privado en Sector Seven.")


def _private_proposed_es(name, url, when="", place="", reply="", **_):
    return Mail(f"Te proponemos otra fecha · {_BRAND}", "evento privado", "¿Qué tal esta otra fecha?",
                [f"Hola {_first(name)},", "No tenemos lugar a la hora que pediste, pero te proponemos esta:"],
                mascot="tablet", accent=LIME, details=_private_rows(when, place),
                after=([f"<i>«{escape(reply)}»</i>"] if reply else []) + ["Si te funciona, acéptala desde Mi cuenta y queda confirmada."],
                button=("Aceptar o rechazar", url), footer="Recibes este correo porque pediste un evento privado en Sector Seven.")


def _private_declined_es(name, url, when="", place="", reply="", **_):
    return Mail(f"Sobre tu solicitud de evento · {_BRAND}", "evento privado", "Esta vez no se pudo",
                [f"Hola {_first(name)},", f"Lo sentimos: no podemos recibir tu evento del <b>{escape(when)}</b>."],
                mascot="tableflip", accent=PINK,
                after=([f"<i>«{escape(reply)}»</i>"] if reply else []) + ["Con gusto vemos otra fecha: pídela de nuevo o escríbenos por WhatsApp."],
                button=("Ver otras opciones", url), footer="Recibes este correo porque pediste un evento privado en Sector Seven.")


def _taller_received_es(name, url, request_id=0, staff=False):
    return Mail(f"Recibimos tu solicitud del Taller #{request_id} · {_BRAND}", f"taller 3d · #{request_id}",
                "Tu idea ya está en el taller",
                [f"Hola {_first(name)},", "Recibimos tu solicitud para una pieza impresa en 3D. La revisamos y te mandamos "
                 "el precio y el tiempo de entrega. <b>No pagas nada hasta que aceptes.</b>"],
                mascot="tablet", details=[("Solicitud", f"#{int(request_id)}")], button=("Ver mi solicitud", url),
                signoff="¡A calentar la impresora!", footer="Recibes este correo porque pediste una pieza al Taller de Sector Seven.")


def _taller_quote_es(name, url, request_id=0, price="", days=0, reply="", staff=False):
    return Mail(f"Tu cotización del Taller #{request_id} · {_BRAND}", f"taller 3d · #{request_id}", "Tu cotización está lista",
                [f"Hola {_first(name)},", "Ya revisamos tu solicitud. Esto es lo que te proponemos:"],
                mascot="thumbsup",
                details=[("Precio", f"<b>{escape(str(price))}</b> IVA incluido"), ("Entrega", f"unos {int(days)} días después de aceptar")],
                after=([f"<i>«{escape(reply)}»</i>"] if reply else []) + ["Si te late, acéptala desde tu cuenta y la ponemos en la impresora. Pagas al recogerla."],
                button=("Ver y aceptar", url), footer="Recibes este correo porque pediste una pieza al Taller de Sector Seven.")


def _taller_rejected_es(name, url, request_id=0, reply="", staff=False):
    return Mail(f"Sobre tu solicitud del Taller #{request_id} · {_BRAND}", f"taller 3d · #{request_id}", "Esta pieza no la podemos hacer",
                [f"Hola {_first(name)},", "Revisamos tu solicitud y por ahora no podemos imprimirla."],
                mascot="tableflip", accent=PINK,
                after=([f"<i>«{escape(reply)}»</i>"] if reply else []) + ["Si quieres, escríbenos y buscamos otra forma."],
                button=("Ver el Taller", url), footer="Recibes este correo porque pediste una pieza al Taller de Sector Seven.")


def _order_rows(order_id, pickup_date, paid=None):
    rows = [("Pedido", f"#{int(order_id)}")]
    if pickup_date:
        rows.append(("Recoger", f"desde el <b>{_day(pickup_date)}</b>"))
    if paid is not None:
        rows.append(("Pago", "✓ Pagado con Mercado Pago" if paid else "Al recoger: efectivo, tarjeta o transferencia"))
    return rows


def _order_ready_es(name, url, order_id=0, pickup_date="", paid=False, staff=False):
    return Mail(f"Tu pedido #{order_id} está listo · {_BRAND}", f"pedido #{order_id}", "¡Tu botín está listo!",
                [f"Hola {_first(name)},", f"Juntamos todo lo de tu pedido <b>#{order_id}</b> y ya te espera en el mostrador."],
                mascot="thumbsup", details=_order_rows(order_id, pickup_date, paid),
                after=["Ya está pagado; sólo menciona tu número de pedido en caja." if paid else
                       "Pagas al recogerlo. Menciona tu número de pedido en caja."],
                button=("Ver mi pedido", url), signoff="¡Que salgan buenas cartas!",
                footer="Recibes este correo porque hiciste un pedido en Sector Seven.")


def _order_ready_en(name, url, order_id=0, pickup_date="", paid=False, staff=False):
    rows = [("Order", f"#{int(order_id)}")] + ([("Pickup", f"from <b>{escape(str(pickup_date))}</b>")] if pickup_date else [])
    rows.append(("Payment", "✓ Paid with Mercado Pago" if paid else "At pickup: cash, card or transfer"))
    return Mail(f"Your order #{order_id} is ready · {_BRAND}", f"order #{order_id}", "Your loot is ready!",
                [f"Hi {_first(name)},", f"Everything in your order <b>#{order_id}</b> is waiting for you at the counter."],
                mascot="thumbsup", details=rows,
                after=["It is already paid; just give your order number at the counter." if paid else
                       "You pay at pickup. Give your order number at the counter."],
                button=("See my order", url), signoff="May your pulls be good!",
                footer="You get this email because you placed an order at Sector Seven.")


def _order_paid_es(name, url, order_id=0, pickup_date="", staff=False):
    return Mail(f"Recibimos tu pago del pedido #{order_id} · {_BRAND}", f"pedido #{order_id}", "¡Pago recibido!",
                [f"Hola {_first(name)},", f"Mercado Pago nos confirmó el pago de tu pedido <b>#{order_id}</b>. ¡Gracias!"],
                mascot="thumbsup", details=_order_rows(order_id, pickup_date, True),
                after=["Te avisamos en cuanto esté listo para recoger."], button=("Ver mi pedido", url),
                signoff="¡Gracias por jugar con nosotros!", footer="Recibes este correo porque hiciste un pedido en Sector Seven.")


def _order_paid_en(name, url, order_id=0, pickup_date="", staff=False):
    return Mail(f"We received your payment for order #{order_id} · {_BRAND}", f"order #{order_id}", "Payment received!",
                [f"Hi {_first(name)},", f"Mercado Pago confirmed the payment for your order <b>#{order_id}</b>. Thank you!"],
                mascot="thumbsup", details=[("Order", f"#{int(order_id)}"), ("Payment", "✓ Paid with Mercado Pago")],
                after=["We'll let you know when it's ready for pickup."], button=("See my order", url),
                signoff="Thanks for playing with us!", footer="You get this email because you placed an order at Sector Seven.")


def _refund_line_es(refund_cents, refund_to):
    if not refund_cents:
        return "No se te cobró nada."
    if refund_to == "store_credit":
        return f"Te dejamos <b>{_money(refund_cents)}</b> como crédito de tienda; úsalo en caja o en tu próximo pedido."
    return (f"Te devolvemos <b>{_money(refund_cents)}</b> por Mercado Pago a tu tarjeta. Según tu banco, puede tardar "
            "varios días en verse.")


def _order_cancelled_es(name, url, order_id=0, pickup_date="", refund_cents=0, refund_to="", staff=False):
    return Mail(f"Pedido #{order_id} cancelado · {_BRAND}", f"pedido #{order_id}", "Cancelamos tu pedido",
                [f"Hola {_first(name)},", f"Cancelamos tu pedido <b>#{order_id}</b> y liberamos los artículos. "
                 + _refund_line_es(refund_cents, refund_to)],
                mascot="tableflip", accent=PINK,
                after=["¿Fue un error o quieres hacer otro? Escríbenos o visítanos en tienda."],
                button=("Ver mi pedido", url), footer="Recibes este correo porque hiciste un pedido en Sector Seven.")


def _order_cancelled_en(name, url, order_id=0, pickup_date="", refund_cents=0, refund_to="", staff=False):
    refund = ("You were not charged." if not refund_cents else
              f"We left <b>{_money(refund_cents)}</b> as store credit." if refund_to == "store_credit" else
              f"We are refunding <b>{_money(refund_cents)}</b> to your card through Mercado Pago; your bank may take a few days.")
    return Mail(f"Order #{order_id} cancelled · {_BRAND}", f"order #{order_id}", "We cancelled your order",
                [f"Hi {_first(name)},", f"We cancelled your order <b>#{order_id}</b> and released the items. " + refund],
                mascot="tableflip", accent=PINK, after=["Was it a mistake? Write to us or visit the store."],
                button=("See my order", url), footer="You get this email because you placed an order at Sector Seven.")


def _redeem_es(name, url, code="", staff=False):
    return Mail(f"Tu código para canjear puntos: {code} · {_BRAND}", "canje de puntos", "Tu código para caja",
                [f"Hola {_first(name)},", "Dale este código al personal en caja para canjear tus puntos:"],
                mascot="card", code=str(code), after=["Vence en <b>10 minutos</b>. Si no estás en la tienda, ignora este correo."],
                footer="Recibes este correo porque alguien pidió canjear puntos de tu cuenta en Sector Seven.")


def _redeem_en(name, url, code="", staff=False):
    return Mail(f"Your code to redeem points: {code} · {_BRAND}", "redeem points", "Your counter code",
                [f"Hi {_first(name)},", "Give this code to the staff at the counter to redeem your points:"],
                mascot="card", code=str(code), after=["It expires in <b>10 minutes</b>. If you're not at the store, ignore this email."],
                footer="You get this email because someone asked to redeem points on your Sector Seven account.")


def _reengagement_es(name, url, days=60, credit_cents=0, points=0, unsubscribe="", staff=False):
    rows = []
    if credit_cents > 0:
        rows.append(("Crédito", f"<b>{_money(credit_cents)}</b> para usar en caja"))
    if points > 0:
        rows.append(("Puntos", f"<b>{int(points)}</b>"))
    return Mail(f"Te extrañamos en {_BRAND}", "hace rato", "La mesa no es lo mismo sin ti",
                [f"Hola {_first(name)},", f"Hace {days} días que no te vemos por la tienda. Hay torneos cada semana, "
                 "producto nuevo y siempre una mesa libre para una partida."],
                mascot="wink", details=rows,
                after=["Tu saldo te espera y no vence." if rows else "Cada compra te da puntos para canjear en caja."],
                button=("Ver qué hay de nuevo", url), signoff="¡Te guardamos un lugar!",
                footer="Recibes este correo porque aceptaste noticias de Sector Seven.",
                unsubscribe=("¿No quieres más correos como este? Date de baja", unsubscribe) if unsubscribe else None)


def _reengagement_en(name, url, days=60, credit_cents=0, points=0, unsubscribe="", staff=False):
    rows = ([("Credit", f"<b>{_money(credit_cents)}</b>")] if credit_cents > 0 else []) + ([("Points", f"<b>{int(points)}</b>")] if points > 0 else [])
    return Mail(f"We miss you at {_BRAND}", "it's been a while", "The table isn't the same without you",
                [f"Hi {_first(name)},", f"We haven't seen you at the store in {days} days. There are tournaments every week and new product."],
                mascot="wink", details=rows, after=["Your balance is waiting and doesn't expire." if rows else "Every purchase earns points."],
                button=("See what's new", url), signoff="We'll save you a seat!",
                footer="You get this email because you agreed to news from Sector Seven.",
                unsubscribe=("Don't want these emails? Unsubscribe", unsubscribe) if unsubscribe else None)


_FIN = {"normal": "", "foil": "Foil", "etched": "Etched", "reverse": "Reverse Holo", "cold": "Cold Foil", "rainbow": "Rainbow Foil",
        "limited": "Limited", "first": "1st Edition", "first_foil": "1st Ed. Foil", "first_cold": "1st Ed. Cold Foil",
        "first_rainbow": "1st Ed. Rainbow Foil"}


def _alert_items(items, remove_word):
    out = []
    for i in items:
        fin = _FIN.get(i["finish"], i["finish"])
        out.append(Item(f'{i["name"]} ({i["set"]} {i["number"]}{" / " + fin if fin else ""})', _money(i["price_cents"]),
                        link=i["url"], extra_links=[(remove_word, i["remove"])]))
    return out


def _stock_alert_es(name, items, url, staff=False):
    first = items[0]["name"] if items else ""
    subject = f"Llegó {first}" + (f" y {len(items) - 1} más" if len(items) > 1 else "") + f" · {_BRAND}"
    return Mail(subject, "aviso de existencia", "¡Llegó lo que esperabas!",
                [f"Hola {_first(name)},", "Nos pediste avisarte y ya está en la tienda en línea:"],
                mascot="pack", accent=CYAN, items=_alert_items(items, "Ya no me avises de esta"),
                after=["Se aparta al pedirla, así que puede volar. Este aviso ya se cerró; si la quieres seguir esperando, pídelo de nuevo en la carta."],
                button=("Ver mis avisos", url), signoff="¡Corre antes de que se la lleven!",
                footer="Recibes este correo porque pediste un aviso de existencia en Sector Seven.")


def _stock_alert_en(name, items, url, staff=False):
    first = items[0]["name"] if items else ""
    subject = f"{first}" + (f" and {len(items) - 1} more" if len(items) > 1 else "") + f" is in stock · {_BRAND}"
    return Mail(subject, "stock alert", "What you were waiting for is here!",
                [f"Hi {_first(name)},", "You asked us to tell you, and it's in the online store now:"],
                mascot="pack", accent=CYAN, items=_alert_items(items, "Stop telling me about this one"),
                after=["It's held when ordered, so it can sell out. This alert is now closed; ask again on the card page to keep waiting."],
                button=("My alerts", url), signoff="Hurry before someone else grabs it!",
                footer="You get this email because you asked for a stock alert at Sector Seven.")


def _quote_items(lines):
    out = []
    for ln in lines:
        fin = _FIN.get(ln["finish"], ln["finish"])
        out.append(Item(f'{ln["quantity"]} × {ln["name"]}', _money(ln["offer_cents"] * ln["quantity"]),
                        sub=f'{str(ln.get("set_code") or "").upper()} {ln.get("number") or ""}{" / " + fin if fin else ""} · {ln["condition"]}'))
    return out


def _buylist_quote_es(name, quote, valid_until, url):
    return Mail(f"Tu cotización #{quote['id']} · {_BRAND}", f"cotización #{quote['id']}", "Tus cartas valen esto",
                [f"Hola {_first(name)},", "Revisamos tu lista. Si las cartas están en la condición que indicaste, te las compramos por:"],
                mascot="wink", accent=CYAN,
                details=[("Efectivo", f"<b>{_money(quote['cash_total_cents'])}</b>"),
                         ("Crédito", f"<b>{_money(quote['credit_total_cents'])}</b> para usar en la tienda"),
                         ("Vale hasta", f"<b>{escape(valid_until)}</b>")],
                items=_quote_items(quote["lines"]),
                after=[f"Trae las cartas a la tienda y di tu número de cotización (<b>#{quote['id']}</b>). Las revisamos en el "
                       "mostrador; si alguna está en otra condición, su precio cambia."],
                button=("Ver mi cotización", url), signoff="¡Te esperamos con tu carpeta!",
                footer="Recibes este correo porque enviaste una lista en sectorseven.mx/vende.")


def _buylist_quote_en(name, quote, valid_until, url):
    return Mail(f"Your quote #{quote['id']} · {_BRAND}", f"quote #{quote['id']}", "Here's what your cards are worth",
                [f"Hi {_first(name)},", "We checked your list. If the cards are in the condition you chose, we'll buy them for:"],
                mascot="wink", accent=CYAN,
                details=[("Cash", f"<b>{_money(quote['cash_total_cents'])}</b>"),
                         ("Credit", f"<b>{_money(quote['credit_total_cents'])}</b> in store credit"),
                         ("Valid until", f"<b>{escape(valid_until)}</b>")],
                items=_quote_items(quote["lines"]),
                after=[f"Bring the cards to the store and give us your quote number (<b>#{quote['id']}</b>). We check them at the "
                       "counter; a card in another condition gets another price."],
                button=("See my quote", url), signoff="See you with your binder!",
                footer="You get this email because you sent a list at sectorseven.mx/vende.")


def _payment_alert_es(name, url, what="", order_id=0, staff=True):
    return Mail(f"Atención: pedido #{order_id} · {_BRAND}", "pagos en línea", "Un pago necesita tu revisión",
                [f"Hola {_first(name)},", f"Pedido <b>#{int(order_id)}</b>: {escape(what)}."],
                mascot="tablet", accent=PINK, button=("Ver pedidos", url),
                footer="Recibes este correo porque eres dueño en el sistema de Sector Seven.")


TEMPLATES = {
    ("set_password", "es"): _set_password_es, ("set_password", "en"): _set_password_en,
    ("reset_password", "es"): _reset_es, ("reset_password", "en"): _reset_en,
    ("welcome", "es"): _welcome_es, ("welcome", "en"): _welcome_en,
    ("verify_email", "es"): _verify_es, ("verify_email", "en"): _verify_en,
    ("event_signup", "es"): _event_signup_es, ("event_spot", "es"): _event_spot_es,
    ("event_reminder", "es"): _event_reminder_es, ("event_cancelled", "es"): _event_cancelled_es,
    ("private_received", "es"): _private_received_es, ("private_accepted", "es"): _private_accepted_es,
    ("private_proposed", "es"): _private_proposed_es, ("private_declined", "es"): _private_declined_es,
    ("taller_received", "es"): _taller_received_es, ("taller_quote", "es"): _taller_quote_es,
    ("taller_rejected", "es"): _taller_rejected_es,
    ("order_ready", "es"): _order_ready_es, ("order_ready", "en"): _order_ready_en,
    ("order_paid", "es"): _order_paid_es, ("order_paid", "en"): _order_paid_en,
    ("order_cancelled", "es"): _order_cancelled_es, ("order_cancelled", "en"): _order_cancelled_en,
    ("redeem_code", "es"): _redeem_es, ("redeem_code", "en"): _redeem_en,
    ("reengagement", "es"): _reengagement_es, ("reengagement", "en"): _reengagement_en,
    ("stock_alert", "es"): _stock_alert_es, ("stock_alert", "en"): _stock_alert_en,
    ("buylist_quote", "es"): _buylist_quote_es, ("buylist_quote", "en"): _buylist_quote_en,
    ("payment_alert", "es"): _payment_alert_es,
}


def render(template: str, locale: str, store: dict | None = None, **ctx) -> tuple[str, str, str]:
    """(subject, text, html). `store` = name, address, maps_url, whatsapp, instagram, site (see `store_info`)."""
    from app.config import settings
    fn = TEMPLATES.get((template, locale)) or TEMPLATES[(template, "es")]
    m: Mail = fn(**ctx)
    base = settings.public_base_url.rstrip("/")
    store = {"site": base, **(store or {})}
    return m.subject, _text(m, store), _html(m, base, store)


async def store_info(db) -> dict:
    """Footer contacts from the «Tienda online · Visítanos» settings."""
    from app.settings_registry import get_setting
    keys = {"name": "store_display_name", "address": "store_address", "maps_url": "store_maps_url",
            "whatsapp": "store_whatsapp", "instagram": "store_instagram"}
    out = {}
    for k, key in keys.items():
        try:
            v = await get_setting(db, key)
        except KeyError:
            v = ""
        if v:
            out[k] = str(v).strip()
    return out

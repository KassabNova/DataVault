"""Business settings: definitions, defaults and validation live here; the
`setting` table only stores overrides (E0 R7).

Secrets (signing keys, SMTP passwords, API keys) are NOT settings; they stay in
environment configuration (app.config).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.setting import Setting


@dataclass(frozen=True)
class SettingDef:
    key: str
    kind: str  # "decimal" | "int" | "str" | "bool" | "choice"
    default: Any
    label: str
    description: str = ""
    min: Decimal | int | None = None
    max: Decimal | int | None = None
    choices: tuple[str, ...] = field(default_factory=tuple)
    group: str = "general"


REGISTRY: dict[str, SettingDef] = {}


def register(d: SettingDef) -> SettingDef:
    REGISTRY[d.key] = d
    return d


register(SettingDef(
    key="usd_to_mxn", kind="decimal", default="17.50", min=Decimal("1"), max=Decimal("100"),
    label="Exchange rate (MXN per USD)",
    description="Converts TCGplayer and Scryfall USD prices to MXN. Set by hand.",
    group="pricing",
))
register(SettingDef(
    key="tcgcsv_sync_window_minutes", kind="int", default=60, min=0, max=360,
    label="TCGCSV sync window (minutes)",
    description="Downloads are spread evenly over this many minutes after 21:00 UTC.",
    group="pricing",
))
register(SettingDef(
    key="price_rounding", kind="choice", default="up_5",
    choices=("none", "up_1", "up_5", "up_10", "nearest_5", "nearest_10"),
    label="Redondeo de precios sugeridos",
    description="Cómo se redondea el precio sugerido con IVA (up_5 = hacia arriba al siguiente $5).",
    group="pricing",
))
register(SettingDef(
    key="price_alert_pct", kind="int", default=10, min=1, max=100, group="pricing",
    label="Avisar cuando el sugerido se aleja del precio (%)",
    description="En Productos se marca cualquier producto cuyo precio sugerido esté más de este porcentaje "
                "arriba o abajo de su precio actual.",
))
register(SettingDef(
    key="price_alert_min_cents", kind="int", default=1000, min=0, max=1_000_000, group="pricing",
    label="…y además por al menos (centavos)",
    description="Solo se propone cambiar el precio si la diferencia también pasa de este monto ($10 = 1000). "
                "Evita mover cartas baratas por centavos."))
register(SettingDef(
    key="markup_cost_default_bp", kind="int", default=3000, min=0, max=100000, group="pricing",
    label="Margen sobre costo por omisión (puntos base, 3000 = 30 %)",
    description="Para productos que se precian por costo (sin precio de mercado, o elegidos así). "
                "Cada producto puede usar su propio margen; 0 = vender al costo con IVA (p. ej. a precio de lista).",
))
register(SettingDef(
    key="price_floor_cents", kind="int", default=500, min=0, max=100000,
    label="Precio mínimo sugerido (centavos)",
    description="Ningún precio sugerido queda por debajo de este monto.",
    group="pricing",
))
register(SettingDef(
    key="buylist_credit_bonus_pct", kind="int", default=115, min=100, max=200,
    label="Bono de crédito en compras (%)",
    description="Oferta en crédito de tienda = oferta en efectivo × este porcentaje. El personal puede ajustar el total en el mostrador.",
    group="buylist",
))
for _cond, _pct in (("nm", 100), ("lp", 85), ("mp", 70), ("hp", 50), ("dmg", 25)):
    register(SettingDef(key=f"buylist_condition_{_cond}_pct", kind="int", default=_pct, min=0, max=100,
                        label=f"Oferta por condición {_cond.upper()} (%)", group="buylist"))
register(SettingDef(key="buylist_default_buy_pct", kind="int", default=70, min=0, max=100,
                    label="Oferta en efectivo sin regla (% del mercado)",
                    description="Se usa cuando ninguna regla de precios define el multiplicador de compra.", group="buylist"))
register(SettingDef(key="buylist_non_english_pct", kind="int", default=100, min=0, max=150,
                    label="Oferta para cartas en otro idioma (%)", description="Sobre la oferta en inglés.", group="buylist"))
register(SettingDef(key="buylist_round_cents", kind="int", default=100, min=1, max=10000,
                    label="Redondeo de ofertas hacia abajo (centavos)", group="buylist"))
from app.catalog.conditions import CONDITIONS as _CONDS, SPECIAL as _SPECIAL  # noqa: E402
for _code, _c in _CONDS.items():
    register(SettingDef(key=f"condition_{_code.lower()}_text", kind="str", default=_c["text"], group="conditions",
                        label=f"{_code} · {_c['name']} (texto)", description="Se muestra en /condiciones."))
    register(SettingDef(key=f"condition_{_code.lower()}_photo", kind="str", default="", group="conditions",
                        label=f"{_code} · foto", description="Se sube desde la guía (Configuración → Condiciones). Vacío: dibujo."))
register(SettingDef(key="condition_special_text", kind="str", default=_SPECIAL, group="conditions",
                    label="Casos especiales (texto)", description="Un caso por línea."))
register(SettingDef(key="menu_upcoming_days", kind="int", default=30, min=0, max=180, group="store",
                    label="Menú TCG: días antes del lanzamiento para «Preventa»",
                    description="Un set sale en el menú antes de su fecha solo si hay un sellado de él en existencia."))
register(SettingDef(key="menu_set_overrides", kind="str", default="{}", group="menu_internal",
                    label="Menú TCG: sets fijados y ocultos (JSON)", description="Se edita en Configuración → Menú TCG."))
register(SettingDef(key="menu_newest_sets", kind="str", default="", group="menu_internal",
                    label="Menú TCG: sets calculados (caché)", description="Lo escribe la tarea menu_newest_sets."))
register(SettingDef(key="price_drop_alert_pct", kind="int", default=15, min=1, max=90, group="pricing",
                    label="Mercado: avisar si una carta en existencia baja más de (%)", description="En /tienda/mercado → Mi stock."))
register(SettingDef(key="price_history_weeks", kind="int", default=52, min=0, max=1040, group="pricing",
                    label="Historial de precios semanal (semanas)",
                    description="Cuánto se guarda un punto por semana de cada carta (≥ US$1, en existencia o en «Buscamos»). 0 = siempre."))
register(SettingDef(key="buylist_online_enabled", kind="bool", default=True, group="buylist",
                    label="Compras en línea (/vende)", description="Apagado: /vende explica que está en pausa y no muestra ofertas."))
register(SettingDef(key="buylist_quote_days", kind="int", default=3, min=1, max=60, group="buylist",
                    label="Vigencia de las cotizaciones en línea (días)"))
register(SettingDef(key="buylist_max_per_card", kind="int", default=10, min=1, max=999, group="buylist",
                    label="Máximo de copias de una carta por cotización en línea"))
register(SettingDef(key="buylist_online_pct", kind="int", default=100, min=0, max=150, group="buylist",
                    label="Oferta en línea (% de la oferta en mostrador)", description="100 = igual que en mostrador."))
register(SettingDef(key="buylist_quotes_per_day", kind="int", default=5, min=1, max=100, group="buylist",
                    label="Cotizaciones en línea por cliente al día"))
register(SettingDef(key="buylist_flag_cents", kind="int", default=20000, min=0, max=10000000,
                    label="Revisar en persona ofertas desde (centavos)",
                    description="Las cartas con oferta igual o mayor se marcan para revisar autenticidad y condición.", group="buylist"))
for _key, _default, _max, _label in (("daily", 14, 60, "Respaldos diarios que se guardan"),
                                    ("weekly", 8, 52, "Respaldos semanales que se guardan"),
                                    ("monthly", 12, 120, "Respaldos mensuales que se guardan")):
    register(SettingDef(key=f"backup_keep_{_key}", kind="int", default=_default, min=1, max=_max, label=_label,
                        group="backup"))
# ---- E2 loyalty (group "loyalty"); changes are audited by the settings API --------
_RATE_DEFAULTS = {"single": 100, "sealed": 200, "board_game": 500, "accessory": 500, "hobby": 500, "printed_3d": 500, "drink": 500, "snack": 500,
                  "food": 500, "service": 0, "event": 0}
_RATE_LABELS = {"single": "cartas sueltas", "sealed": "producto sellado", "board_game": "juegos de mesa",
                "accessory": "accesorios", "hobby": "pintura y hobby", "printed_3d": "taller 3D", "drink": "bebidas", "snack": "snacks", "food": "comida",
                "service": "servicios", "event": "eventos"}
for _cat, _bp in _RATE_DEFAULTS.items():
    register(SettingDef(key=f"points_rate_bp.{_cat}", kind="int", default=_bp, min=0, max=5000, group="loyalty",
                        label=f"Puntos por compra en {_RATE_LABELS[_cat]} (centésimas de %)",
                        description="100 = 1 % del total pagado regresa como puntos (1 punto = $1)."))
for _key, _default, _max, _label, _desc in (
        ("points_cash_bonus_bp", 200, 5000, "Bono por pagar en efectivo (centésimas de %)", "Se suma a la tasa de la categoría."),
        ("points_cap_per_ticket", 500, 100000, "Máximo de puntos por ticket", ""),
        ("points_redeem_step", 50, 10000, "Canjear en múltiplos de (puntos)", ""),
        ("points_redeem_max_pct", 50, 100, "Canje máximo por ticket (% del total)", ""),
        ("points_redeem_confirm_above", 500, 100000, "Pedir código al cliente arriba de (puntos)", ""),
        ("points_tournament_attendance", 10, 10000, "Puntos por asistir a un torneo", ""),
        ("points_birthday", 50, 10000, "Puntos de cumpleaños (0 = apagado)", "Una vez al año, en la primera visita del mes."),
        ("credit_adjust_owner_above_cents", 50000, 10000000, "Ajustes de crédito arriba de (centavos) solo el dueño", "")):
    register(SettingDef(key=_key, kind="int", default=_default, min=0, max=_max, label=_label, description=_desc,
                        group="loyalty"))
register(SettingDef(key="reengagement_steps_days", kind="str", default="60,120,180", group="loyalty",
                    label="Correos para clientes que no vienen (días sin visita)",
                    description="Uno por cada número, solo a quien aceptó correos. Vacío = apagado."))
register(SettingDef(key="reengagement_require_balance", kind="bool", default=False, group="loyalty",
                    label="Mandar esos correos solo si tienen crédito o puntos"))
register(SettingDef(key="loyalty_terms_version", kind="str", default="2026-12", group="loyalty",
                    label="Versión de los términos", description="Cámbiala cuando cambien los términos; se pide aceptarlos de nuevo."))
register(SettingDef(key="privacy_notice_text", kind="str", group="loyalty", label="Aviso de privacidad (texto)",
                    default="Sector Seven usa tu nombre, correo, teléfono y compras para administrar tu cuenta, tus pedidos, "
                            "tus puntos y tu crédito de tienda. Solo te mandamos noticias si lo aceptas, y puedes darte de baja en "
                            "cualquier correo. Puedes pedir en tienda ver, corregir o borrar tus datos."))
register(SettingDef(key="pickup_policy_text", kind="str", group="store", label="Política de apartados (texto)",
                    default="Apartas en línea sin pagar nada y eliges el día para recoger, a partir de mañana. Te avisamos por correo "
                            "cuando tu pedido está listo. Pagas al recogerlo, en efectivo, tarjeta o transferencia, mencionando tu "
                            "número de pedido. Si ya no puedes pasar, cancélalo desde Mis pedidos o avísanos por WhatsApp para "
                            "liberar el producto."))
register(SettingDef(key="loyalty_terms_text", kind="str", group="loyalty", label="Términos del programa de puntos (texto)",
                    default="Ganas puntos en cada compra con tu cuenta (1 punto = $1 MXN al canjear). Lo que pagas con crédito de tienda "
                            "no genera puntos. Los puntos se canjean en caja como descuento, en múltiplos de 50 y hasta la mitad del ticket. "
                            "Los puntos y el crédito de tienda no vencen y no se cambian por efectivo. Sector Seven puede cambiar las tasas "
                            "avisando con anticipación."))
register(SettingDef(key="return_window_days", kind="int", default=30, min=0, max=365,
                    label="Días para aceptar devoluciones (después solo el dueño)", group="receipt"))
register(SettingDef(key="returns_damaged_only", kind="bool", default=False, group="receipt",
                    label="Solo devoluciones de producto dañado",
                    description="El personal solo puede devolver artículos marcados como dañados (dentro de los días de arriba). "
                                "El dueño puede aceptar cualquier devolución."))
for _key, _label in (("store_name", "Nombre de la tienda"), ("address", "Dirección"),
                     ("rfc", "RFC"), ("footer", "Pie del ticket (política de devoluciones, facturación)")):
    register(SettingDef(key=f"receipt_{_key}", kind="str", default="", label=_label, group="receipt"))
# Public store info, shown in the online shop's "Visítanos" section and footer.
for _key, _label, _default in (
    ("store_display_name", "Nombre en la tienda online", "Sector Seven"),
    ("store_tagline", "Frase de portada", "TCG, juegos de mesa, torneos, ludoteca y taller 3D en GDL. Tu sector para jugar."),
    ("store_address", "Dirección", ""),
    ("store_hours", "Horario (una línea por día o rango)", ""),
    ("store_phone", "Teléfono", ""),
    ("store_whatsapp", "WhatsApp (solo dígitos con lada, ej. 5215512345678)", ""),
    ("store_instagram", "Instagram (usuario, sin @)", ""),
    ("store_maps_url", "Enlace de Google Maps", ""),
):
    register(SettingDef(key=_key, kind="str", default=_default, label=_label, group="store"))
register(SettingDef(
    key="events_open_hours", kind="str", default="", group="store",
    label="Horario para el calendario de eventos",
    description="Siete rangos de lunes a domingo separados por comas, ej. 12:00-22:00,12:00-22:00,12:00-22:00,"
                "12:00-22:00,12:00-23:00,11:00-23:00,11:00-20:00. Usa 'cerrado' para un día sin servicio. "
                "Vacío: el calendario no revisa eventos fuera de horario.",
))
register(SettingDef(key="ludoteca_access_sku_id", kind="int", default=0, min=0, max=10**9, group="ludoteca",
                    label="Producto de acceso a la ludoteca (id)",
                    description="SKU de servicio que se cobra por persona. 0: se crea «Acceso ludoteca» a $70 la primera vez."))
register(SettingDef(key="ludoteca_included_drink_sku_id", kind="int", default=0, min=0, max=10**9, group="ludoteca",
                    label="Bebida incluida con el acceso (id del producto)",
                    description="Se agrega al ticket a $0 por persona (p. ej. Calpis). 0: ninguna."))
register(SettingDef(key="bgg_api_token", kind="str", default="", group="ludoteca", label="Token de la API de BoardGameGeek",
                    description="Token de aplicación registrada en boardgamegeek.com/applications. Vacío: la ficha se llena a mano."))
register(SettingDef(key="ludoteca_rules_text", kind="str", group="ludoteca", label="Reglas de la ludoteca (una por línea)",
                    default="Un juego a la vez por mesa: pide el siguiente cuando regreses el anterior.\n"
                            "Revisa que el juego esté completo al abrirlo y al regresarlo.\n"
                            "Nada de comida grasosa sobre los componentes; las bebidas, lejos de las cartas.\n"
                            "Si algo se rompe o se pierde, avísanos: no pasa nada, solo queremos saberlo.\n"
                            "Los juegos de la ludoteca no salen de la tienda."))
for _k, _d, _l, _mx in (("stack_capacity", 100, "Cartas por pila (capacidad)", 1000), ("stack_refill_below", 50, "Rellenar pilas con menos de", 1000),
                        ("drawer_capacity", 30, "Pilas por cajón (aviso de cajón lleno)", 500),
                        ("binder_special_cents", 30000, "Carpeta especial desde (centavos, mercado TCGplayer × tipo de cambio, sin IVA)", 10**8),
                        ("binder_super_cents", 150000, "Carpeta súper desde (centavos, mercado TCGplayer × tipo de cambio, sin IVA)", 10**8)):
    register(SettingDef(key=_k, kind="int", default=_d, min=0, max=_mx, label=_l, group="locations"))
register(SettingDef(
    key="currency", kind="choice", default="MXN", choices=("MXN",),
    label="Store currency", group="general",
))
register(SettingDef(
    key="default_locale", kind="choice", default="es", choices=("es", "en"),
    label="Default language", group="general",
))


class SettingError(ValueError):
    pass


def validate(d: SettingDef, raw: Any) -> Any:
    """Return the canonical stored form of `raw`, or raise SettingError."""
    if d.kind == "decimal":
        try:
            value = Decimal(str(raw).strip())
        except (InvalidOperation, ValueError):
            raise SettingError(f"{d.key}: not a number")
        if not value.is_finite():
            raise SettingError(f"{d.key}: not a number")
        if d.min is not None and value < Decimal(d.min):
            raise SettingError(f"{d.key}: must be at least {d.min}")
        if d.max is not None and value > Decimal(d.max):
            raise SettingError(f"{d.key}: must be at most {d.max}")
        return str(value)
    if d.kind == "int":
        if isinstance(raw, bool) or not isinstance(raw, int):
            try:
                raw = int(str(raw))
            except ValueError:
                raise SettingError(f"{d.key}: not an integer")
        if d.min is not None and raw < d.min:
            raise SettingError(f"{d.key}: must be at least {d.min}")
        if d.max is not None and raw > d.max:
            raise SettingError(f"{d.key}: must be at most {d.max}")
        return raw
    if d.kind == "bool":
        if not isinstance(raw, bool):
            raise SettingError(f"{d.key}: must be true or false")
        return raw
    if d.kind == "choice":
        if raw not in d.choices:
            raise SettingError(f"{d.key}: must be one of {', '.join(d.choices)}")
        return raw
    if d.kind == "str":
        if not isinstance(raw, str):
            raise SettingError(f"{d.key}: must be text")
        return raw
    raise SettingError(f"{d.key}: unknown kind {d.kind}")


def _typed(d: SettingDef, stored: Any) -> Any:
    return Decimal(stored) if d.kind == "decimal" else stored


def _definition(key: str) -> SettingDef:
    try:
        return REGISTRY[key]
    except KeyError:
        raise SettingError(f"unknown setting: {key}")


async def get_setting(db: AsyncSession, key: str) -> Any:
    """Typed value: Decimal for decimals, otherwise the JSON value."""
    d = _definition(key)
    row = await db.get(Setting, key)
    return _typed(d, json.loads(row.value) if row else d.default)


async def list_settings(db: AsyncSession) -> list[dict]:
    rows = {r.key: r for r in (await db.execute(select(Setting))).scalars()}
    out = []
    for d in REGISTRY.values():
        row = rows.get(d.key)
        out.append({
            "key": d.key, "kind": d.kind, "group": d.group, "label": d.label, "description": d.description,
            "value": json.loads(row.value) if row else d.default,
            "default": d.default,
            "overridden": row is not None,
            "min": str(d.min) if d.min is not None else None,
            "max": str(d.max) if d.max is not None else None,
            "choices": list(d.choices),
            "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
            "updated_by": row.updated_by if row else None,
        })
    return out


async def set_setting(db: AsyncSession, key: str, raw: Any, actor: str = "staff") -> tuple[Any, Any]:
    """Validate and store. Returns (old, new) canonical values. Caller commits."""
    d = _definition(key)
    new = validate(d, raw)
    row = await db.get(Setting, key)
    old = json.loads(row.value) if row else d.default
    if row:
        row.value = json.dumps(new)
        row.updated_by = actor
        row.updated_at = datetime.utcnow()
    else:
        db.add(Setting(key=key, value=json.dumps(new), updated_by=actor))
    return old, new
# E5 task 5: recognition decision thresholds (set from the calibration set; see SCANNING-WORKFLOW.md)
register(SettingDef(key="recognition_image_min", kind="decimal", default="0.56", min=Decimal("0"), max=Decimal("1"),
                    label="Escaneo: parecido mínimo con la imagen del catálogo (0–1)",
                    description="En las 15 pruebas: carta correcta ≥ 0.63, carta equivocada ≤ 0.48.", group="locations"))
register(SettingDef(key="recognition_image_margin", kind="decimal", default="0.08", min=Decimal("0"), max=Decimal("1"),
                    label="Escaneo: ventaja mínima sobre la segunda impresión",
                    description="Cuando el código coincide con varias impresiones.", group="locations"))
# E9 task 9: «Celebra en Sector Seven» texts on /eventos (R7.1)
register(SettingDef(key="private_events_included", kind="str", group="store", label="Eventos privados: qué incluye",
                    default="Mesas y sillas para tu grupo\nUso de la ludoteca\nPuedes traer pastel y decoración",
                    description="Una línea por punto."))
register(SettingDef(key="private_events_prices", kind="str", group="store", label="Eventos privados: precios",
                    default="Cotiza según la zona, el horario y las personas."))
register(SettingDef(key="private_events_rules", kind="str", group="store", label="Eventos privados: reglas de la casa",
                    default="Reserva con al menos 3 días de anticipación.\nEl horario incluye montaje y limpieza."))
# E9 task 7: Wizards Store & Event Locator id (locator.wizards.com/store/<id>); empty = no import
register(SettingDef(key="wizards_store_id", kind="str", default="", group="store", label="Número de tienda en el localizador de Wizards",
                    description="El número al final de locator.wizards.com/store/…; vacío = no se importan eventos."))
register(SettingDef(key="stock_alert_premium_multiplier", kind="int", default=3, min=1, max=100, group="store",
                    label="Avísame «cualquier impresión»: deja fuera las que cuesten más de N veces la más barata",
                    description="Las serializadas siempre quedan fuera. El cliente puede pedir aviso de esas una por una."))
# E7 image mirror. Off by default: the full mirror (~40 GB after D14) runs only on the store server (owner decision).
register(SettingDef(key="image_mirror_enabled", kind="bool", default=False, group="images",
                    label="Descargar imágenes al servidor",
                    description="Actívalo solo en el servidor de la tienda (unos 40 GB). Apagado: se planea pero no se descarga nada."))
register(SettingDef(key="image_mirror_secondary", kind="bool", default=True, group="images",
                    label="Copia de respaldo de TCGplayer para Magic",
                    description="Además de Scryfall, guarda la imagen de TCGplayer de cada carta de Magic (unos 7 GB y 14 h más de descarga). Es solo un respaldo: la tienda muestra la de Scryfall."))
register(SettingDef(key="image_mirror_game_order", kind="str", default="riftbound,mtg,pokemon,onepiece,lorcana,swu,yugioh,fab",
                    group="images", label="Orden de descarga por juego", description="Separados por coma; el primero baja primero."))
register(SettingDef(key="image_mirror_contact", kind="str", default="ckassabandre@gmail.com", group="images",
                    label="Correo de contacto en las descargas", description="Va en el User-Agent para que las fuentes sepan quién descarga."))
register(SettingDef(key="image_mirror_rate_scryfall", kind="decimal", default="5", min=Decimal("0.1"), max=Decimal("10"),
                    group="images", label="Peticiones por segundo a Scryfall"))
register(SettingDef(key="image_mirror_rate_tcgplayer", kind="decimal", default="2", min=Decimal("0.1"), max=Decimal("10"),
                    group="images", label="Peticiones por segundo a TCGplayer"))
register(SettingDef(key="image_mirror_bandwidth_kbps", kind="int", default=5000, min=100, max=200000, group="images",
                    label="Límite de descarga total (KB/s)", description="5000 = 5 MB/s. Bájalo si el internet de la tienda se pone lento."))
register(SettingDef(key="image_mirror_min_free_gb", kind="int", default=20, min=1, max=10000, group="images",
                    label="Espacio libre mínimo (GB)", description="Por debajo de esto se detienen las descargas y aparece una alerta."))
register(SettingDef(key="image_mirror_active_hours", kind="str", default="", group="images",
                    label="Horas de descarga (opcional)", description="Ej. 22-8 para descargar solo de 10 pm a 8 am. Vacío: a cualquier hora."))
register(SettingDef(key="image_mirror_paused", kind="bool", default=False, group="images",
                    label="Descargas en pausa", description="Lo cambian los botones Pausar / Reanudar del espejo de imágenes."))
register(SettingDef(key="table_hold_minutes", kind="int", default=15, min=0, max=240, group="ludoteca",
                    label="Minutos que se espera una mesa apartada",
                    description="Pasado ese tiempo desde la hora apartada sin que lleguen, la reserva queda como «no llegó»."))
register(SettingDef(key="mp_max_installments", kind="int", default=1, min=1, max=24, group="payments",
                    label="Máximo de meses en Mercado Pago",
                    description="Cuántos meses puede elegir el cliente al pagar con tarjeta de crédito. 1 = solo una exhibición. "
                                "Mercado Pago no permite quitar meses intermedios; sólo poner el máximo."))
register(SettingDef(key="mp_allow_cash", kind="bool", default=False, group="payments",
                    label="Aceptar OXXO y efectivo en Mercado Pago",
                    description="Pago en tienda de conveniencia: el pedido queda apartado sin pagar hasta que paguen o venza. "
                                "Apagado, quien quiera pagar en efectivo paga al recoger."))
register(SettingDef(key="mp_allow_spei", kind="bool", default=False, group="payments",
                    label="Aceptar transferencia SPEI en Mercado Pago",
                    description="El cliente recibe una CLABE y el pago puede tardar horas en llegar; mientras, el pedido queda "
                                "apartado sin pagar. Apagado, en línea solo se paga con tarjeta o saldo de Mercado Pago."))
register(SettingDef(key="mp_pending_days", kind="int", default=3, min=1, max=10, group="payments",
                    label="Días para pagar en OXXO / transferencia",
                    description="Mercado Pago recomienda al menos 3 (se acreditan hasta 2 horas hábiles después)."))
register(SettingDef(key="mp_binary_mode", kind="bool", default=True, group="payments",
                    label="Respuesta inmediata con tarjeta",
                    description="Mercado Pago aprueba o rechaza la tarjeta al momento y el cliente puede reintentar. Apagado, "
                                "algunos pagos quedan «en proceso» hasta por horas (se aprueban algunos más)."))

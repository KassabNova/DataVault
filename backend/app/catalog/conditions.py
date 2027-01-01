"""E15: the five card conditions as the store grades them. One source for /condiciones, tooltips and staff hints.
Texts are defaults: the owner edits them in Configuración (settings `condition_<code>_text`, `condition_special_text`)."""
from __future__ import annotations

CODES = ("NM", "LP", "MP", "HP", "DMG")

CONDITIONS = {
    "NM": {"name": "Casi nueva", "en": "Near Mint",
           "short": "Como salida del sobre. A lo mucho un desgaste mínimo en una orilla.",
           "text": "Se ve como nueva a la distancia de juego. Puede tener un desgaste mínimo en una orilla o una esquina, "
                   "visible solo de cerca. Sin rayones, marcas, dobleces ni manchas.",
           "allowed": ["Desgaste mínimo en una orilla o esquina"],
           "not_allowed": ["Rayones", "Dobleces o marcas de presión", "Manchas", "Esquinas redondeadas"]},
    "LP": {"name": "Poco jugada", "en": "Lightly Played",
           "short": "Poco uso: desgaste ligero en orillas y esquinas, algún rayón leve.",
           "text": "Se nota un poco de uso: desgaste ligero en orillas y esquinas, y a lo mucho algunos rayones leves en "
                   "la superficie. Sin dobleces ni daño de agua.",
           "allowed": ["Desgaste ligero en orillas y esquinas", "Pocos rayones leves"],
           "not_allowed": ["Dobleces", "Daño de agua", "Escritura"]},
    "MP": {"name": "Jugada", "en": "Moderately Played",
           "short": "Uso claro: orillas gastadas, rayones, quizá un doblez menor.",
           "text": "Tiene uso claro: orillas y esquinas gastadas, rayones en la superficie y quizá una curva ligera o un "
                   "doblez pequeño. Se juega sin problema en una funda.",
           "allowed": ["Orillas y esquinas gastadas", "Rayones", "Curva ligera o un doblez pequeño"],
           "not_allowed": ["Rasgaduras", "Daño de agua fuerte", "Escritura"]},
    "HP": {"name": "Muy jugada", "en": "Heavily Played",
           "short": "Mucho uso: desgaste fuerte, dobleces o curvas, aún se juega en funda.",
           "text": "Mucho uso: desgaste fuerte en toda la carta, dobleces, curvas o marcas visibles. Sigue siendo "
                   "jugable dentro de una funda.",
           "allowed": ["Desgaste fuerte", "Dobleces y curvas", "Marcas visibles"],
           "not_allowed": ["Rasgaduras", "Partes faltantes"]},
    "DMG": {"name": "Dañada", "en": "Damaged",
            "short": "Rasgaduras, daño de agua, escritura o dobleces grandes.",
            "text": "Tiene daño importante: rasgaduras, daño de agua, escritura, stickers, dobleces grandes o partes "
                    "despegadas. Puede no ser válida en torneo aunque esté enfundada.",
            "allowed": ["Rasgaduras", "Daño de agua", "Escritura o stickers", "Dobleces grandes"],
            "not_allowed": []},
}

# kind of wear → one mark per condition: "si" (OK), "poco" (a little), "no"
TABLE = [
    ("Desgaste en orillas", ["poco", "poco", "si", "si", "si"]),
    ("Esquinas gastadas", ["no", "poco", "si", "si", "si"]),
    ("Rayones en la superficie", ["no", "poco", "si", "si", "si"]),
    ("Curvas o dobleces", ["no", "no", "poco", "si", "si"]),
    ("Daño de agua", ["no", "no", "no", "poco", "si"]),
    ("Escritura, stickers, rasgaduras", ["no", "no", "no", "no", "si"]),
]

SPECIAL = (
    "Foils: una curva ligera por el foil es normal y no baja la condición; los rayones en el foil sí cuentan.\n"
    "Fundas: calificamos la carta fuera de la funda.\n"
    "Errores de impresión: no son daño; la carta se califica por su estado.\n"
    "Firmadas o alteradas: se califican por su estado físico, como cualquier carta, y se marcan como «Firmada» o "
    "«Alterada».\n"
    "Otros idiomas (español, japonés…): misma escala.\n"
    "Cartas graduadas (PSA, BGS, CGC): vendemos la calificación del estuche, no la nuestra."
)

MARKS = {"signed": "Firmada", "altered": "Alterada"}

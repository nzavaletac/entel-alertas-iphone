"""Monitor de ofertas de iPhone en Entel Perú.

Revisa el catálogo de Apple de Entel y avisa por Telegram cuando un iPhone:
  - está EN STOCK y tiene un descuento >= al mínimo configurado, o
  - está EN STOCK y su precio es <= al precio máximo que pusiste para ese modelo,
y además es una novedad (volvió a tener stock, o bajó de precio desde la última revisión).

Variables de entorno:
  TELEGRAM_TOKEN    token del bot (de @BotFather)
  TELEGRAM_CHAT_ID  tu chat id
  PRUEBA=1          envía un mensaje de prueba con el estado actual y termina
"""

import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://miportal.entel.pe"
CATALOGO = BASE + "/personas/catalogo/celulares/apple?Ns=sku.listPrice%7C0&Nrpp=200&format=json"
AQUI = Path(__file__).parent
CONFIG = AQUI / "config.json"
ESTADO = AQUI / "estado.json"

MODALIDADES = {"LN": "Línea nueva", "MG": "Portabilidad", "RN": "Renovación"}


def descargar_catalogo():
    req = urllib.request.Request(
        CATALOGO,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
            "Accept": "application/json",
            "Accept-Language": "es-PE,es;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def buscar_lista(o):
    """Encuentra el bloque de Endeca que contiene los productos."""
    if isinstance(o, dict):
        if isinstance(o.get("records"), list) and "totalNumRecs" in o:
            return o
        hijos = o.values()
    elif isinstance(o, list):
        hijos = o
    else:
        return None
    for v in hijos:
        r = buscar_lista(v)
        if r:
            return r
    return None


def num(attrs, clave):
    try:
        return float(attrs.get(clave, ["0"])[0])
    except (ValueError, TypeError):
        return 0.0


def productos(data):
    lista = buscar_lista(data)
    if not lista:
        raise RuntimeError("No encontré la lista de productos: Entel cambió su página.")
    out = {}
    for rec in lista["records"]:
        a = rec.get("attributes", {})
        nombre = (a.get("displayName") or ["?"])[0]
        if "iphone" not in nombre.lower():
            continue
        regular = num(a, "sku.listPrice")
        precios = {m: num(a, f"priceContado{m}") for m in MODALIDADES}
        precios = {m: p for m, p in precios.items() if p > 0}
        if not precios:
            continue
        minimo = min(precios.values())
        id_ = (a.get("productId") or a.get("canonical") or [nombre])[0]
        url = BASE + (a.get("seoUrl") or [""])[0]
        out[id_] = {
            "nombre": nombre,
            "regular": regular,
            "precios": precios,
            "minimo": minimo,
            "descuento": round(100 * (1 - minimo / regular)) if regular > 0 else 0,
            "stock": (a.get("inventoryStatus") or [""])[0] == "IN_STOCK",
            "url": url,
        }
    return out


def precio_maximo_para(nombre, config):
    """Busca en config['modelos'] la regla cuyo texto aparece en el nombre (la más específica)."""
    mejor = None
    for texto, maximo in config.get("modelos", {}).items():
        if texto.lower() in nombre.lower():
            if mejor is None or len(texto) > len(mejor[0]):
                mejor = (texto, maximo)
    return mejor[1] if mejor else None


def es_oferta(p, config):
    if not p["stock"]:
        return False
    maximo = precio_maximo_para(p["nombre"], config)
    if maximo is not None and p["minimo"] <= maximo:
        return True
    if config.get("solo_modelos_de_la_lista") and maximo is None:
        return False
    return p["descuento"] >= config.get("descuento_minimo", 30)


def formatear(p, motivo):
    modos = "\n".join(
        f"   • {MODALIDADES[m]}: S/ {v:,.0f}" for m, v in sorted(p["precios"].items(), key=lambda x: x[1])
    )
    return (
        f"📱 <b>{p['nombre']}</b> — {motivo}\n"
        f"💰 Desde <b>S/ {p['minimo']:,.0f}</b> (regular S/ {p['regular']:,.0f}, -{p['descuento']}%)\n"
        f"{modos}\n"
        f"👉 {p['url']}"
    )


def enviar_telegram(texto):
    token = os.environ.get("TELEGRAM_TOKEN")
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("---- (sin Telegram configurado, solo imprimo) ----\n" + texto)
        return
    data = urllib.parse.urlencode(
        {"chat_id": chat, "text": texto, "parse_mode": "HTML", "disable_web_page_preview": "true"}
    ).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=30).read()


def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    actuales = productos(descargar_catalogo())
    print(f"{len(actuales)} iPhones leídos, {sum(p['stock'] for p in actuales.values())} en stock")

    if os.environ.get("PRUEBA") == "1":
        en_stock = sorted((p for p in actuales.values() if p["stock"]), key=lambda p: p["minimo"])
        lineas = [f"✅ Monitor Entel funcionando. {len(actuales)} iPhones, {len(en_stock)} en stock ahora:"]
        lineas += [f"• {p['nombre']}: S/ {p['minimo']:,.0f} (-{p['descuento']}%)" for p in en_stock]
        enviar_telegram("\n".join(lineas))
        return

    anterior = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {}
    primera_vez = not anterior

    alertas = []
    for id_, p in actuales.items():
        if not es_oferta(p, config):
            continue
        antes = anterior.get(id_)
        if antes is None or not antes.get("stock"):
            motivo = "¡HAY STOCK!" if antes else "oferta disponible"
        elif p["minimo"] < antes.get("minimo", p["minimo"]):
            motivo = f"¡BAJÓ de S/ {antes['minimo']:,.0f}!"
        else:
            continue  # ya avisado antes, sin cambios
        alertas.append(formatear(p, motivo))

    if alertas:
        encabezado = "🔔 Ofertas actuales de iPhone en Entel" if primera_vez else "🚨 OFERTA iPhone en Entel"
        # Telegram acepta hasta ~4096 caracteres por mensaje
        bloque = encabezado
        for a in alertas:
            if len(bloque) + len(a) > 3800:
                enviar_telegram(bloque)
                bloque = ""
            bloque += "\n\n" + a
        enviar_telegram(bloque.strip())
        print(f"{len(alertas)} alerta(s) enviada(s)")
    else:
        print("Sin novedades")

    resumen = {i: {"stock": p["stock"], "minimo": p["minimo"]} for i, p in actuales.items()}
    if resumen != anterior:
        ESTADO.write_text(json.dumps(resumen, indent=1, sort_keys=True, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        raise

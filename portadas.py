"""Busca en internet (Bing Imagenes) una portada para un mod y la guarda en su carpeta."""
import html
import os
import re
import ssl
import urllib.parse
import urllib.request

import nucleo

_AGENTE = {"User-Agent": "Mozilla/5.0 (Linux; Android 9) AppleWebKit/537.36 Chrome/120 Safari/537.36"}


ANCHO_MAX = 4096          # mas grande que esto muchos celulares no la pueden dibujar


def _bajar(url, tope=8 * 1024 * 1024):
    try:
        import certifi                                  # en Android Python no trae certificados
        contexto = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        contexto = ssl.create_default_context()
    with urllib.request.urlopen(urllib.request.Request(url, headers=_AGENTE), timeout=15, context=contexto) as r:
        datos = r.read(tope + 1)
    if len(datos) > tope:
        raise OSError("imagen demasiado pesada")
    return datos


def medidas(datos):
    """(ancho, alto) de un JPEG o PNG, o (0, 0) si no lo es."""
    if datos[:8] == b"\x89PNG\r\n\x1a\n" and len(datos) > 24:
        return int.from_bytes(datos[16:20], "big"), int.from_bytes(datos[20:24], "big")
    if datos[:2] != b"\xff\xd8":
        return 0, 0
    i = 2
    while i + 9 < len(datos):
        if datos[i] != 0xFF:
            break
        marca = datos[i + 1]
        if marca == 0xFF:
            i += 1
            continue
        if 0xC0 <= marca <= 0xCF and marca not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(datos[i + 7:i + 9], "big"), int.from_bytes(datos[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(datos[i + 2:i + 4], "big")
    return 0, 0


def enlaces(pagina):
    """Direcciones de las imagenes originales (no las miniaturas) de la pagina de resultados."""
    return re.findall(r'"murl":"(https://[^"]+)"', html.unescape(pagina))


def ruta(nombre):
    return os.path.join(nucleo.mods_dir(), nombre, nucleo.COVER_NAME)


def es_hd(nombre):
    """True si el mod ya tiene una portada grande (las miniaturas viejas se vuelven a buscar)."""
    try:
        with open(ruta(nombre), "rb") as f:
            return medidas(f.read(256 * 1024))[0] >= 640
    except OSError:
        return False


def consulta_de(nombre):
    """"guns_and_explosions" -> "guns and explosions gta sa mod"."""
    return " ".join(nombre.replace("_", " ").replace("-", " ").split()) + " gta sa mod"


def buscar(nombre):
    """Guarda la primera imagen de los resultados que se pueda bajar y se vea bien (640 de ancho o mas)."""
    consulta = urllib.parse.urlencode({"q": consulta_de(nombre), "adlt": "strict", "qft": "+filterui:imagesize-large"})
    pagina = _bajar("https://www.bing.com/images/search?" + consulta).decode("utf-8", "replace")
    for url in enlaces(pagina)[:8]:
        try:
            datos = _bajar(url)
        except Exception:                                # sitio caido o direccion rara: probar la siguiente
            continue
        ancho, alto = medidas(datos)
        if 640 <= ancho <= ANCHO_MAX and 0 < alto <= ANCHO_MAX:
            temporal = ruta(nombre) + ".tmp"
            with open(temporal, "wb") as f:
                f.write(datos)
            os.replace(temporal, ruta(nombre))
            return
    raise ValueError("No encontre una imagen")

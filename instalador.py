"""Instala y quita mods en la carpeta de datos de GTA San Andreas (Android).

- Autos (.dff + .txd ya nombrados como el auto original, ej. infernus.dff): se meten dentro de
  gta3.img, reemplazando esa entrada. Antes de tocar cada una se guarda la original.
- Resto de archivos del mod: se copian a la carpeta de datos del juego con la misma ruta relativa
  (data/, cleo/, anim/, text/...). Si ya existia un archivo, se guarda una copia para poder quitarlo.
- Archivos de PC (.asi/.dll, ENB...) y documentos no se instalan.
Todo lo guardado queda en <carpeta de mods>/.respaldo y el estado en <carpeta de mods>/.instalados.json,
asi que "quitar" deja el juego como estaba (salvo que otro mod instalado use el mismo archivo).
"""
import json
import os
import shutil
import time

import imgv2
import modtipos
import nucleo

ESTADO = ".instalados.json"
ACTIVOS = ".activos.json"                    # {mod: true/false}: el circulo verde/rojo de cada mod
RESPALDO = ".respaldo"

# Archivos sueltos en la raiz del mod (sin carpeta del juego): a donde van segun su extension
_RAIZ = {".cfg": "data", ".dat": "data", ".ide": "data", ".ipl": "data", ".zon": "data",
         ".cs": "cleo", ".csa": "cleo", ".cleo": "cleo", ".ifp": "anim", ".gxt": "text", ".fxt": "text"}


def _estado_path(base):
    return os.path.join(base, ESTADO)


def cargar_estado(base=None):
    try:
        with open(_estado_path(base or nucleo.mods_dir()), "r", encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _guardar_estado(base, est):
    os.makedirs(base, exist_ok=True)
    tmp = _estado_path(base) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(est, f, indent=1, ensure_ascii=False)
    os.replace(tmp, _estado_path(base))


def cargar_activos(base=None):
    try:
        with open(os.path.join(base or nucleo.mods_dir(), ACTIVOS), "r", encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def esta_activo(name, base=None):
    return bool(cargar_activos(base).get(name))


def fijar_activo(name, valor, base=None):
    base = base or nucleo.mods_dir()
    act = cargar_activos(base)
    if valor:
        act[name] = True
    else:
        act.pop(name, None)
    os.makedirs(base, exist_ok=True)
    tmp = os.path.join(base, ACTIVOS + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(act, f, indent=1, ensure_ascii=False)
    os.replace(tmp, os.path.join(base, ACTIVOS))


def _ultimo_cambio(carpeta):
    t = 0
    for r, _d, fns in os.walk(carpeta):
        for fn in fns:
            if fn != nucleo.COVER_NAME:
                try:
                    t = max(t, os.path.getmtime(os.path.join(r, fn)))
                except OSError:
                    pass
    return t


def sincronizar(data, base=None):
    """Deja el juego igual que los circulos: los mods en verde instalados, los en rojo quitados.
    Sigue aunque uno falle. Devuelve {"instalados": [...], "quitados": [...], "errores": [(mod, texto)]}."""
    base = base or nucleo.mods_dir()
    activos = cargar_activos(base)
    est = cargar_estado(base)
    mods = set(nucleo.list_mods())
    res = {"instalados": [], "quitados": [], "errores": [], "omitidos": []}
    for name in list(est):                                  # primero quitar: libera los autos que otro mod puede querer
        if not activos.get(name) or name not in mods:
            try:
                quitar(name, data, base)
                res["quitados"].append(name)
            except Exception as ex:
                res["errores"].append((name, str(ex)))
    est = cargar_estado(base)
    for name in sorted(mods):
        if not activos.get(name):
            continue
        if name in est and _ultimo_cambio(os.path.join(base, name)) <= est[name].get("hora", 0):
            continue                                        # ya esta puesto y no cambio
        try:
            r = instalar(name, data, base)
            res["instalados"].append(name)
            if r["omitidos"]:
                res["omitidos"].append((name, r["omitidos"]))
        except Exception as ex:
            res["errores"].append((name, str(ex)))
    return res


def instalado(name, base=None):
    return name in cargar_estado(base)


def comprobar_data(data):
    """Revisa que la carpeta de datos del juego exista y se pueda escribir; si no, explica por que."""
    if not data or not os.path.isdir(data):
        raise ValueError("No encuentro la carpeta de datos del juego:\n%s\n\nRevisala en Config. En Android 11 o "
                         "mas nuevo, Android no deja a las apps entrar en Android/data de otra app." % (data or "(vacia)"))
    prueba = os.path.join(data, ".modreloader_prueba")
    try:
        with open(prueba, "w") as f:
            f.write("x")
        os.remove(prueba)
    except OSError:
        raise ValueError("No puedo escribir en la carpeta de datos del juego:\n%s\n\nEn Android 11 o mas nuevo, "
                         "Android bloquea Android/data para las apps; en Android 10 o menos revisa el permiso "
                         "de almacenamiento." % data)


def buscar_img(data, nombre="gta3.img"):
    """gta3.img dentro de la carpeta de datos (models/gta3.img o hasta 3 niveles mas abajo)."""
    for rel in (("models", nombre), (nombre,)):
        p = os.path.join(data, *rel)
        if os.path.isfile(p):
            return p
    base = data.rstrip(os.sep).count(os.sep)
    for r, dirs, fns in os.walk(data):
        if r.count(os.sep) - base >= 3:
            dirs[:] = []
        for fn in fns:
            if fn.lower() == nombre:
                return os.path.join(r, fn)
    return None


def _archivos_mod(carpeta):
    out = []
    for r, _d, fns in os.walk(carpeta):
        for fn in fns:
            if fn == nucleo.COVER_NAME:
                continue
            out.append(os.path.relpath(os.path.join(r, fn), carpeta).replace(os.sep, "/"))
    return out


_REALES = {"data", "models", "anim", "audio", "cleo", "text", "texdb", "movies"}   # carpetas reales del juego


def _indice(data):
    """(archivos, imgs): {nombre: [rutas relativas]} de la carpeta de datos y {img: entradas} de cada .img."""
    archivos, imgs = {}, {}
    for rel in _archivos_mod(data):
        nom = rel.rsplit("/", 1)[-1].lower()
        archivos.setdefault(nom, []).append(rel)
    for nom in sorted(archivos, key=lambda n: (n != "gta3.img", n)):      # gta3.img tiene prioridad
        if nom.endswith(".img"):
            ruta = buscar_img(data, nom)
            if ruta:
                try:
                    imgs[nom] = set(imgv2.nombres(ruta))
                except (imgv2.ImgError, OSError):
                    pass                                   # .img de otro formato: no se toca
    return archivos, imgs


def _clave(img, nombre):
    return nombre if img == "gta3.img" else img + "/" + nombre


def _destino(rel, archivos, imgs):
    """("archivo", ruta en la carpeta de datos), ("img", clave) o None si ese archivo no se puede instalar."""
    if modtipos.es_solo_pc(rel) or modtipos.clasificar(rel) is None:
        return None
    partes = rel.split("/")
    bajo = [p.lower() for p in partes]
    if "files" in bajo[:-1]:                               # Android/data/<juego>/files/...
        corte = bajo.index("files") + 1
        partes, bajo = partes[corte:], bajo[corte:]
    nombre = bajo[-1]
    ruta = "/".join(partes)
    en_carpeta = len(partes) > 1 and bajo[0] in _REALES
    iguales = archivos.get(nombre, [])
    exacta = next((r for r in iguales if r.lower() == ruta.lower()), None)
    if exacta:
        return "archivo", exacta
    pedido = [p for p in bajo[:-1] if p.endswith(".img")]  # carpeta "gta_int.img/..." al estilo Mod Loader
    for img in pedido + list(imgs):
        if nombre in imgs.get(img, ()):
            return "img", _clave(img, nombre)
    if len(iguales) == 1:
        return "archivo", iguales[0]
    if iguales:
        return None                                        # hay varios con ese nombre: no adivinar
    if en_carpeta:
        return "archivo", ruta
    carpeta = _RAIZ.get(os.path.splitext(nombre)[1])
    return ("archivo", carpeta + "/" + nombre) if carpeta else None


def existe_en_juego(data, nombre):
    try:
        return any(nombre.lower() in e for e in _indice(data)[1].values())
    except OSError:
        return False


def _autos(carpeta):
    """{"infernus.dff": ruta relativa en el mod, ...} de los autos que reemplazan a uno del juego."""
    res, sin_nombre = {}, []
    for a in modtipos.detectar_autos(_archivos_mod(carpeta)):
        if not a["reemplaza"]:
            sin_nombre.append(a["nombre"])
            continue
        res[a["reemplaza"] + ".dff"] = a["dff"]
        if a["txd"]:
            res[a["reemplaza"] + ".txd"] = a["txd"]
    return res, sin_nombre


def _por_img(data, claves):
    """{ruta del .img: [(clave, nombre de la entrada)]}"""
    grupos = {}
    for clave in claves:
        img, _, nom = clave.rpartition("/")
        ruta = buscar_img(data, img or "gta3.img")
        if not ruta:
            raise ValueError("No encuentro %s dentro de la carpeta de datos" % (img or "gta3.img"))
        grupos.setdefault(ruta, []).append((clave, nom))
    return grupos


def _copiar_a_img(data, base, nombres):
    """nombres = {clave: ruta de un archivo}. Guarda la original antes de cambiarla."""
    for img, lista in _por_img(data, nombres).items():
        datos = {}
        for clave, nom in lista:
            guardada = os.path.join(base, RESPALDO, "img", *clave.split("/"))
            if not os.path.exists(guardada):
                orig = imgv2.leer(img, nom)
                if orig is None:
                    raise ValueError("%s no tiene %s: eso no existe en tu juego" % (os.path.basename(img), nom))
                os.makedirs(os.path.dirname(guardada), exist_ok=True)
                with open(guardada, "wb") as f:
                    f.write(orig)
            with open(nombres[clave], "rb") as f:
                datos[nom] = f.read()
        imgv2.reemplazar(img, datos)


def _nombre_libre(stem, ocupados):
    """El nombre original si esta libre; si no, uno nuevo de hasta 7 letras (stem1, stem2...)."""
    stem = stem.encode("ascii", "ignore").decode().replace(" ", "_") or "skin"
    nuevo, n = stem[:7], 0
    while nuevo + ".dff" in ocupados or nuevo + ".txd" in ocupados:
        n += 1
        nuevo = stem[:7 - len(str(n))] + str(n)
    return nuevo


def _agregar_skins(carpeta, data):
    """Mete en gta3.img las skins del mod como entradas nuevas. Devuelve los nombres que quedaron."""
    img = buscar_img(data)
    if not img:
        raise ValueError("No encuentro gta3.img dentro de la carpeta de datos, y las skins van dentro.")
    ocupados = set(imgv2.nombres(img))
    datos, puestas = {}, []
    for stem, dff, txd in nucleo.pares_skins(carpeta):
        nombre = _nombre_libre(stem, ocupados)
        for ruta, ext in ((dff, ".dff"), (txd, ".txd")):
            with open(ruta, "rb") as f:
                datos[nombre + ext] = f.read()
            ocupados.add(nombre + ext)
        puestas.append(nombre)
    if not puestas:
        raise ValueError("El mod no tiene skins (.dff + .txd con el mismo nombre)")
    imgv2.agregar(img, datos)
    return puestas


def instalar(name, data, base=None):
    """Instala el mod en el juego. Devuelve {"archivos": n, "autos": [...], "omitidos": [...]}."""
    base = base or nucleo.mods_dir()
    carpeta = os.path.join(base, name)
    if not os.path.isdir(carpeta):
        raise ValueError("El mod no existe")
    comprobar_data(data)
    est = cargar_estado(base)
    if name in est:
        quitar(name, data, base)                       # reinstalar = quitar y volver a poner
        est = cargar_estado(base)
    if nucleo.es_mod_skins(carpeta):
        skins = _agregar_skins(carpeta, data)
        est[name] = {"archivos": [], "autos": {}, "skins": skins, "hora": time.time()}
        _guardar_estado(base, est)
        return {"archivos": 0, "autos": [], "omitidos": [], "skins": skins}
    archivos, imgs = _indice(data)
    autos, sin_nombre = _autos(carpeta)
    sin_nombre = [n for n in sin_nombre if not any(n.lower() + ".dff" in e for e in imgs.values())]
    if sin_nombre:
        raise ValueError("El auto \"%s\" no tiene nombre de un auto del juego. Reimporta el mod y elige cual "
                         "auto reemplazar." % sin_nombre[0])
    plan, a_img, omitidos = [], {}, []
    for rel in _archivos_mod(carpeta):
        d = _destino(rel, archivos, imgs)
        if not d:
            if modtipos.es_solo_pc(rel) or modtipos.clasificar(rel) is not None:
                omitidos.append(rel)
        elif d[0] == "img":
            a_img[d[1]] = rel
        else:
            plan.append((rel, d[1]))
    for nom, rel in autos.items():
        if nom not in a_img and rel not in [p[0] for p in plan]:
            a_img[nom] = rel
    if not plan and not a_img:
        raise ValueError("Nada de este mod se puede poner en el juego de Android: %s" % ", ".join(omitidos[:5]))
    reg = {"archivos": [], "autos": {}, "hora": time.time()}
    try:
        for rel, dest_rel in plan:
            dest = os.path.join(data, *dest_rel.split("/"))
            respaldo = None
            if os.path.isfile(dest):
                respaldo = os.path.join(RESPALDO, name, *dest_rel.split("/"))
                rp = os.path.join(base, respaldo)
                os.makedirs(os.path.dirname(rp), exist_ok=True)
                if not os.path.exists(rp):
                    shutil.copy2(dest, rp)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            reg["archivos"].append({"dest": dest_rel, "respaldo": respaldo})
            shutil.copy2(os.path.join(carpeta, *rel.split("/")), dest)
        if a_img:
            reg["autos"] = dict(a_img)
            _copiar_a_img(data, base, {n: os.path.join(carpeta, *r.split("/")) for n, r in a_img.items()})
    except BaseException:
        est[name] = reg                                # lo hecho hasta aqui queda registrado para poder quitarlo
        _guardar_estado(base, est)
        quitar(name, data, base)
        raise
    est[name] = reg
    _guardar_estado(base, est)
    return {"archivos": len(reg["archivos"]), "autos": sorted(n for n in autos if n.endswith(".dff")),
            "omitidos": omitidos}


def r_autos(est, mod):
    return est[mod].get("autos", {})


def quitar(name, data, base=None):
    """Quita el mod del juego y restaura lo que habia. Devuelve cuantos archivos se restauraron/borraron."""
    base = base or nucleo.mods_dir()
    est = cargar_estado(base)
    reg = est.pop(name, None)
    if reg is None:
        raise ValueError("Ese mod no esta instalado en el juego")
    comprobar_data(data)
    hechos = 0
    if reg.get("skins"):
        img = buscar_img(data)
        if not img:
            raise ValueError("No encuentro gta3.img para sacar las skins")
        imgv2.borrar(img, [s + e for s in reg["skins"] for e in (".dff", ".txd")])
        hechos += len(reg["skins"])
    for a in reversed(reg.get("archivos", [])):
        dest = os.path.join(data, *a["dest"].split("/"))
        despues = list(cargar_estado(base))
        despues = despues[despues.index(name) + 1:]        # mods puestos despues de este
        dueno = next((m for m in despues if any(x["dest"] == a["dest"] for x in est[m]["archivos"])), None)
        try:
            if dueno:                                      # el archivo en el juego es de otro: le paso mi copia
                x = next(x for x in est[dueno]["archivos"] if x["dest"] == a["dest"])
                if a.get("respaldo"):
                    shutil.copy2(os.path.join(base, a["respaldo"]), os.path.join(base, x["respaldo"]))
                else:
                    x["respaldo"] = None
                continue
            if a.get("respaldo"):
                shutil.copy2(os.path.join(base, a["respaldo"]), dest)
            elif os.path.isfile(dest):
                os.remove(dest)
            hechos += 1
        except OSError:
            pass
    shutil.rmtree(os.path.join(base, RESPALDO, name), ignore_errors=True)
    nombres = reg.get("autos", {})
    if nombres:
        resp = os.path.join(base, RESPALDO, "img")
        for img, lista in _por_img(data, nombres).items():
            datos = {}
            for clave, nom in lista:
                otro = next((m for m in reversed(list(est)) if clave in r_autos(est, m)), None)
                if otro:                               # otro mod instalado usa lo mismo: queda el suyo
                    ruta = os.path.join(base, otro, *est[otro]["autos"][clave].split("/"))
                else:
                    ruta = os.path.join(resp, *clave.split("/"))
                if os.path.isfile(ruta):
                    with open(ruta, "rb") as f:
                        datos[nom] = f.read()
            if datos:
                imgv2.reemplazar(img, datos)
                hechos += len(datos)
        for clave in nombres:
            if not any(clave in r.get("autos", {}) for r in est.values()):
                try:
                    os.remove(os.path.join(resp, *clave.split("/")))
                except OSError:
                    pass
    _guardar_estado(base, est)
    return hechos

"""Detección del tipo de contenido de un mod de GTA San Andreas (solo librería estándar).

Mira únicamente los nombres de los archivos (extensiones, nombres conocidos y carpetas)
y devuelve de qué tipo es el mod: vehículos, armas, skins, animaciones, texturas, sonidos,
scripts, mapas, plugins... Es una detección aproximada, pensada para etiquetar, no para
decidir nada crítico.

La usan la app (mod_reloader.py) y el servidor de la comunidad (servidor/).
"""
import os
import shutil

# Orden en que se muestran los tipos
TIPOS = ("Vehículos", "Armas", "Skins", "Animaciones", "Texturas", "Modelos", "Mapas",
         "Scripts", "Sonidos", "Interfaz", "Gráficos", "Textos", "Plugins",
         "Configuración", "Paquete IMG")

# Carpetas con significado dentro del juego: si un mod trae UNA sola carpeta raíz con uno de
# estos nombres, no es un "envoltorio" y no se debe aplanar.
CARPETAS_JUEGO = frozenset("""
data models anim audio cleo text texdb movies fonts files android obb gta3 player peds
vehicles vehicle cars weapons skins skin textures sounds scripts plugins maps map
animations enbseries reshade shaders gui hud radar frontend streams sfx radio
""".split())

BASURA = frozenset(("__macosx", ".ds_store", "thumbs.db", "desktop.ini"))

EJECUTABLES = frozenset((".exe", ".bat", ".cmd", ".com", ".scr", ".msi", ".apk", ".sh",
                         ".ps1", ".vbs", ".jar", ".lnk"))

_DOCS = frozenset((".txt", ".md", ".url", ".html", ".htm", ".nfo", ".pdf", ".doc", ".docx",
                   ".rtf", ".diz", ".lnk", ".log"))
_AUDIO = frozenset((".wav", ".mp3", ".ogg", ".raw", ".flac", ".m4a", ".aac", ".wma", ".mid"))
_IMAGEN = frozenset((".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"))
_TEXTURA = frozenset((".txd", ".dds", ".tga", ".dxt", ".etc", ".pvr", ".atc"))
_CONFIG = frozenset((".cfg", ".dat", ".ini", ".xml", ".json", ".conf", ".set"))
_SHADER = frozenset((".fx", ".fxh", ".hlsl", ".fxp", ".glsl"))

VEHICULOS = frozenset("""
landstal bravura buffalo linerun sentinel dumper firetruk trash stretch manana infernus
voodoo pony mule cheetah ambulan leviathn moonbeam esperant taxi washing bobcat mrwhoop
bfinject hunter premier enforcer securica banshee predator bus rhino barracks hotknife
previon coach cabbie stallion rumpo rcbandit romero packer monster admiral squalo seaspar
pizzaboy tram turismo speeder reefer tropic flatbed yankee caddy solair topfun skimmer
pcj600 faggio freeway rcbaron rcraider glendale oceanic sanchez sparrow patriot quad
coastg dinghy hermes sabre rustler zr350 walton regina comet bmx burrito camper marquis
baggage dozer maverick vcnmav rancher fbiranch virgo greenwoo jetmax hotring sandking
blistac polmav boxville benson mesa rcgoblin elegant journey bike mtbike beagle cropdust
stunt petro rdtrain nebula majestic buccanee shamal hydra fcr900 nrg500 copbike freight
streak vortex vincent bullet clover sadler firela hustler intruder primo cargobob tampa
sunrise merit utility nevada yosemite windsor uranus jester sultan stratum elegy flash
tahoma savanna bandito kart mower duneride sweeper broadway tornado at400 dft30 huntley
stafford bf400 newsvan tug emperor wayfarer euros hotdog club
feltzer blade remington slamvan picador supergt cadrona phoenix alpha willard fortune
perenniel forklift tractor combine cement tanker artict1 artict2 artict3 petrotr dodo
androm raindanc towtruck bloodra hotrina hotrinb rnchlure copcarla copcarsf copcarvg
copcarru swatvan sadlshit boxburg bagboxa bagboxb tugstair factory
""".split())

ARMAS = frozenset("""
colt45 silenced desert_eagle chromegun sawnoff shotgspa micro_uzi mp5lng ak47 m4 tec9
cuntgun sniper rocketla heatseek flame minigun grenade teargas molotov satchel spraycan
fire_ex nitestick knifecur golfclub poolcue katana chnsaw dildo1 dildo2 vibe1 vibe2
flowera gun_dildo1 gun_dildo2 gun_vibe1 gun_vibe2 gun_para camera
""".split())

# Nombres de archivo con significado propio
_NOMBRES = {
    "weapon.dat": "Armas", "melee.dat": "Armas", "fistfite.dat": "Armas", "weapon.ide": "Armas",
    "handling.cfg": "Vehículos", "vehicles.ide": "Vehículos", "carcols.dat": "Vehículos",
    "carmods.dat": "Vehículos", "vehicle.txd": "Vehículos", "vehicle.dff": "Vehículos",
    "peds.ide": "Skins", "pedstats.dat": "Skins", "ped.dat": "Skins", "pedgrp.dat": "Skins",
    "player.img": "Skins",
    "timecyc.dat": "Gráficos", "timecycp.dat": "Gráficos", "particle.cfg": "Gráficos",
    "water.dat": "Gráficos", "water1.dat": "Gráficos", "effects.fxp": "Gráficos",
    "effectspc.txd": "Gráficos", "particle.txd": "Gráficos", "blur.dat": "Gráficos",
    "fonts.dat": "Interfaz", "hud.txd": "Interfaz", "fonts.txd": "Interfaz",
    "main.scm": "Scripts", "script.img": "Scripts",
}

# Una carpeta con estos nombres indica de qué va lo que hay dentro
_CARPETA = {
    "vehicles": "Vehículos", "vehicle": "Vehículos", "vehiculos": "Vehículos",
    "vehículos": "Vehículos", "cars": "Vehículos", "car": "Vehículos", "autos": "Vehículos",
    "coches": "Vehículos",
    "weapons": "Armas", "weapon": "Armas", "armas": "Armas", "guns": "Armas",
    "peds": "Skins", "skins": "Skins", "skin": "Skins", "ped": "Skins", "personajes": "Skins",
    "anim": "Animaciones", "animations": "Animaciones", "animaciones": "Animaciones",
    "textures": "Texturas", "texturas": "Texturas", "texdb": "Texturas",
    "audio": "Sonidos", "sounds": "Sonidos", "sound": "Sonidos", "sfx": "Sonidos",
    "sonidos": "Sonidos", "radio": "Sonidos", "streams": "Sonidos",
    "cleo": "Scripts", "scripts": "Scripts",
    "maps": "Mapas", "map": "Mapas", "mapas": "Mapas",
    "fonts": "Interfaz", "hud": "Interfaz", "gui": "Interfaz", "radar": "Interfaz",
    "frontend": "Interfaz",
    "enbseries": "Gráficos", "enb": "Gráficos", "reshade": "Gráficos", "shaders": "Gráficos",
    "text": "Textos", "gxt": "Textos", "idiomas": "Textos",
    "plugins": "Plugins",
}


def _contexto(carpetas):
    for c in reversed(carpetas):
        if c in _CARPETA:
            return _CARPETA[c]
    return None


def clasificar(ruta):
    """Tipo de un archivo a partir de su ruta relativa, o None si no cuenta (documentos, basura...)."""
    partes = ruta.replace("\\", "/").strip("/").lower().split("/")
    nombre, carpetas = partes[-1], partes[:-1]
    if not nombre or nombre in BASURA or any(p in BASURA for p in carpetas):
        return None
    stem, ext = os.path.splitext(nombre)
    if ext in _DOCS:
        return None
    if nombre in _NOMBRES:
        return _NOMBRES[nombre]
    if nombre.startswith("handling") and ext in (".cfg", ".dat"):
        return "Vehículos"
    if ext == ".ifp":
        return "Animaciones"
    if ext in (".asi", ".dll", ".so", ".dylib"):
        return "Plugins"
    if ext in (".cs", ".cleo", ".csa", ".scm"):
        return "Scripts"
    if ext in (".gxt", ".fxt"):
        return "Textos"
    if ext in _AUDIO:
        return "Sonidos"
    if ext in (".img", ".dir"):
        return "Paquete IMG"
    if ext in (".ipl", ".zon", ".col"):
        return "Mapas"
    if ext == ".ide":
        return "Mapas"
    if ext in _SHADER:
        return "Gráficos"
    ctx = _contexto(carpetas)
    if ext in (".dff", ".txd", ".dds", ".tga", ".dxt", ".etc", ".pvr", ".atc") or ext in _IMAGEN:
        if stem in VEHICULOS:
            return "Vehículos"
        if stem in ARMAS:
            return "Armas"
        if stem.startswith(("hud", "font", "fronten", "radar")):
            return "Interfaz"
        if ext in _IMAGEN:                  # capturas/portadas: solo cuentan dentro de carpetas de texturas
            return "Texturas" if ctx == "Texturas" else None
        if ctx:
            return ctx
        return "Texturas" if ext in _TEXTURA else "Modelos"
    if ext in _CONFIG:
        return ctx or "Configuración"
    return ctx if ext else None

# ---------- Compatibilidad con mods de PC ----------
# Archivos que solo sirven en Windows (código nativo de PC, inyectores de gráficos, instaladores).
_SOLO_PC_EXT = frozenset((".asi", ".dll", ".exe", ".bat", ".cmd", ".com", ".scr", ".msi", ".vbs",
                          ".ps1", ".lnk", ".fx", ".fxh", ".hlsl", ".fxp"))
_SOLO_PC_NOMBRES = frozenset((
    "modloader.ini", "stream.ini", "d3d9.dll", "dinput8.dll", "enbseries.ini", "enblocal.ini",
    "reshade.ini", "vorbisfile.dll", "vorbishooked.dll", "cleo.asi", "silentpatch.asi",
))
_SOLO_PC_CARPETAS = frozenset(("enbseries", "enb", "reshade", "reshade-shaders"))
# Formatos de datos que el juego busca por nombre exacto: Android distingue mayúsculas
_MINUSCULAS_EXT = frozenset((".dat", ".cfg", ".ide", ".ipl", ".img", ".dir", ".ifp", ".zon",
                             ".col", ".scm", ".gxt", ".fxt"))


def es_solo_pc(ruta):
    """True si el archivo/carpeta solo sirve en PC (plugins .asi/.dll, ENB/ReShade, ejecutables...)."""
    partes = ruta.replace("\\", "/").strip("/").lower().split("/")
    nombre = partes[-1]
    if nombre in _SOLO_PC_NOMBRES or any(p in _SOLO_PC_CARPETAS for p in partes[:-1]):
        return True
    return os.path.splitext(nombre)[1] in _SOLO_PC_EXT


def compatibilidad_pc(rutas):
    """Evalúa un mod hecho para PC. Devuelve {"nivel", "solo_pc", "ajustes"}:
    nivel = "completo" (todo se puede usar), "parcial" (parte es solo de PC)
    o "no" (todo lo útil es de PC). "ajustes" son avisos sobre lo que se usa pero puede necesitar cambios."""
    utiles, solo_pc, exts = [], [], set()
    for r in rutas:
        if clasificar(r) is None and not es_solo_pc(r):
            continue
        (solo_pc if es_solo_pc(r) else utiles).append(r)
        exts.add(os.path.splitext(r.replace("\\", "/").rsplit("/", 1)[-1].lower())[1])
    ajustes = []
    if ".dds" in exts or (".txd" in exts and solo_pc):
        ajustes.append("Texturas de PC (DXT): en algunos celulares (Mali/PowerVR) pueden verse mal")
    if ".scm" in exts:
        ajustes.append("Reemplaza main.scm: puede romper partidas guardadas")
    if not solo_pc:
        nivel = "completo"
    elif utiles:
        nivel = "parcial"
    else:
        nivel = "no"
    return {"nivel": nivel, "solo_pc": solo_pc, "ajustes": ajustes}


def _fusionar(src, dst):
    """Mueve el contenido de la carpeta src dentro de dst (que ya existe); los archivos repetidos se reemplazan."""
    for n in os.listdir(src):
        a, b = os.path.join(src, n), os.path.join(dst, n)
        if os.path.isdir(a) and os.path.isdir(b):
            _fusionar(a, b)
        else:
            if os.path.isdir(b):
                shutil.rmtree(b)
            elif os.path.exists(b):
                os.remove(b)
            shutil.move(a, b)
    os.rmdir(src)


def _renombrar(ruta, nuevo):
    """Cambia mayúsculas/minúsculas de un nombre (también en Windows, que no distingue). Devuelve True si cambió."""
    carpeta, viejo = os.path.split(ruta)
    destino = os.path.join(carpeta, nuevo)
    if viejo == nuevo:
        return False
    if os.path.lexists(destino) and os.path.normcase(destino) != os.path.normcase(ruta):
        if os.path.isdir(ruta) and os.path.isdir(destino):
            _fusionar(ruta, destino)
            return True
        return False                       # ya hay un archivo con ese nombre: no pisar nada
    temp = os.path.join(carpeta, ".caso-" + os.urandom(3).hex())
    os.rename(ruta, temp)
    os.rename(temp, destino)
    return True


def adaptar_pc(root):
    """Deja un mod de PC listo para un sistema que distingue mayúsculas (Android): pone en minúsculas
    las carpetas del juego (Data, Models, Audio, CLEO...) y los archivos de datos que el juego busca por
    nombre (GTA.DAT, Handling.CFG, VEHICLES.IDE...). No borra ni cambia el contenido de ningún archivo.
    Devuelve la cantidad de nombres cambiados."""
    cambios = 0
    for r, dirs, fns in os.walk(root):
        for d in list(dirs):
            if d.lower() in CARPETAS_JUEGO and d != d.lower():
                if _renombrar(os.path.join(r, d), d.lower()):
                    cambios += 1
                    dirs.remove(d)
                    if d.lower() not in dirs:
                        dirs.append(d.lower())
        for n in fns:
            low = n.lower()
            base, ext = os.path.splitext(low)
            if n != low and (low in _NOMBRES or ext in _MINUSCULAS_EXT
                             or (ext in (".dff", ".txd") and base in VEHICULOS)):
                if _renombrar(os.path.join(r, n), low):
                    cambios += 1
    return cambios


# ---------- Autos (.dff + .txd) ----------
_OTROS_MODELOS = frozenset((".col", ".ipl", ".zon", ".ifp", ".img", ".scm"))
_MAX_AUTOS_SUELTOS = 4        # una carpeta con solo modelos y pocos .dff se toma por un auto/paquete de autos


def _ruta(r):
    return r.replace("\\", "/").strip("/")


def detectar_autos(rutas):
    """Busca autos: un .dff con su .txd (mismo nombre, en la misma carpeta). Devuelve una lista de
    {"nombre", "reemplaza", "dff", "txd", "supuesto"}.
      reemplaza: nombre del auto original que sustituye (infernus, bmx...) o None si el nombre no es de
                 ninguno del juego (auto nuevo: hace falta una linea en vehicles.ide).
      txd:       ruta del .txd, o None si falta.
      supuesto:  True si se tomo por auto solo por tener la pinta (carpeta de modelos sin mas), no por
                 el nombre ni por la carpeta."""
    rutas = [_ruta(r) for r in rutas]
    bajo = {r.lower(): r for r in rutas}
    todo_ext = {os.path.splitext(r.lower())[1] for r in rutas}
    dffs = [r for r in rutas if r.lower().endswith(".dff") and clasificar(r) is not None]
    clases = {clasificar(r) for r in rutas}
    hay_mapa = bool(todo_ext & _OTROS_MODELOS) or bool(clases & {"Skins", "Armas"})
    autos = []
    for d in dffs:
        carpeta, _, nombre = d.rpartition("/")
        stem = os.path.splitext(nombre)[0]
        txd = bajo.get((carpeta.lower() + "/" if carpeta else "") + stem.lower() + ".txd")
        ctx = _contexto([p for p in carpeta.lower().split("/") if p])
        orig = stem.lower() in VEHICULOS
        if orig or ctx == "Vehículos":
            supuesto = False
        elif ctx is None and not hay_mapa and len(dffs) <= _MAX_AUTOS_SUELTOS and (txd or len(dffs) == 1):
            supuesto = True
        else:
            continue
        autos.append({"nombre": stem, "reemplaza": stem.lower() if orig else None,
                      "dff": d, "txd": txd, "supuesto": supuesto})
    return autos


def renombrar_auto(carpeta, auto, objetivo):
    """Hace que un auto del mod reemplace al auto original `objetivo` (infernus, turismo...): el juego
    identifica los modelos por el nombre, asi que basta con llamar infernus.dff / infernus.txd a sus
    dos archivos. `auto` es un elemento de detectar_autos(); `carpeta` la carpeta del mod.
    No toca el contenido. Devuelve los nombres nuevos."""
    objetivo = (objetivo or "").strip().lower()
    if objetivo.endswith((".dff", ".txd")):
        objetivo = objetivo[:-4]
    if objetivo not in VEHICULOS:
        raise ValueError("\"%s\" no es el nombre de un auto del juego" % objetivo)
    pares = [(auto[k], k) for k in ("dff", "txd") if auto.get(k)]
    if not pares:
        raise ValueError("El auto no tiene archivos")
    plan = []
    for rel, k in pares:
        src = os.path.join(carpeta, *rel.split("/"))
        dst = os.path.join(os.path.dirname(src), objetivo + "." + k)
        if not os.path.isfile(src):
            raise ValueError("No se encontro " + rel)
        if os.path.normcase(src) != os.path.normcase(dst) and os.path.lexists(dst):
            raise ValueError("Ya hay un archivo llamado %s.%s en el mod" % (objetivo, k))
        plan.append((src, dst))
    for src, dst in plan:
        _renombrar(src, os.path.basename(dst))
    return [os.path.basename(d) for _s, d in plan]


def detectar(rutas):
    """Analiza una lista de rutas relativas.

    Devuelve {"tipos": [...], "avisos": [...]}: los tipos presentes (en el orden de TIPOS) y
    avisos de compatibilidad/seguridad (plugins de PC, scripts CLEO, ejecutables...)."""
    cuenta, exts = {}, set()
    for r in rutas:
        t = clasificar(r)
        if t:
            cuenta[t] = cuenta.get(t, 0) + 1
        exts.add(os.path.splitext(r.replace("\\", "/").rsplit("/", 1)[-1].lower())[1])
    autos = detectar_autos(rutas)
    for a in autos:                                   # un .dff/.txd de auto no es un "modelo/textura" cualquiera
        for f in (a["dff"], a["txd"]):
            if f:
                t = clasificar(f)
                if t and t != "Vehículos" and cuenta.get(t):
                    cuenta[t] -= 1
                    if not cuenta[t]:
                        del cuenta[t]
                    cuenta["Vehículos"] = cuenta.get("Vehículos", 0) + 1
    tipos = [t for t in TIPOS if t in cuenta]
    avisos = []
    for a in autos:
        if a["reemplaza"]:
            avisos.append("Auto: reemplaza el %s original" % a["reemplaza"])
        else:
            avisos.append("Auto \"%s\": no tiene nombre de auto del juego; elige cual reemplazar" % a["nombre"])
        if not a["txd"]:
            avisos.append("Al auto \"%s\" le falta el .txd (texturas)" % a["nombre"])
    if any(a["txd"] for a in autos):
        avisos.append("Texturas .txd de PC (DXT): en algunos celulares (Mali/PowerVR) pueden verse mal")
    for r in map(_ruta, rutas):                       # .txd de auto sin su .dff
        if r.lower().endswith(".txd") and clasificar(r) == "Vehículos" and not any(a["txd"] == r for a in autos):
            avisos.append("Al auto \"%s\" le falta el .dff (modelo)" % os.path.splitext(r.rsplit("/", 1)[-1])[0])
    ejec = sorted(exts & EJECUTABLES)
    if ejec:
        avisos.append("⚠ Incluye ejecutables (%s): revísalos antes de usarlos" % ", ".join(ejec))
    if exts & {".asi", ".dll"}:
        avisos.append("Incluye plugins de PC (.asi/.dll): no funcionan en Android")
    if ".so" in exts:
        avisos.append("Incluye plugins nativos (.so)")
    if exts & {".cs", ".cleo", ".csa"}:
        avisos.append("Usa scripts CLEO: hace falta CLEO (los que usan opcodes de PC pueden fallar)")
    pc = compatibilidad_pc(rutas)
    if pc["nivel"] == "parcial":
        avisos.insert(0, "Mod de PC: parte no funciona en Android (%d archivos solo de PC)" % len(pc["solo_pc"]))
    elif pc["nivel"] == "no":
        avisos.insert(0, "Mod solo de PC: no funcionará en Android")
    avisos.extend(pc["ajustes"])
    return {"tipos": tipos, "avisos": avisos, "pc": pc["nivel"], "solo_pc": pc["solo_pc"],
            "autos": autos}


def etiqueta(tipos, n=3, sep=" / "):
    """'Vehículos / Texturas / Armas…' (los primeros n)."""
    if not tipos:
        return ""
    return sep.join(tipos[:n]) + ("…" if len(tipos) > n else "")

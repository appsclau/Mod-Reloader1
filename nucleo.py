"""Núcleo de Mod Reloader (sin interfaz): importar mods, ordenarlos y detectar su tipo.

Es el mismo código de la versión de escritorio (mod_reloader.py), sin tkinter, para usarlo en Android.
"""
import json
import os
import re
import shutil
import subprocess
import tarfile
import time
import zipfile

import modtipos

CONFIG = os.path.join(os.path.expanduser("~"), ".modreloader.json")      # main.py lo cambia en Android
DEFAULT_MODS_DIR = os.path.join(os.path.expanduser("~"), "ModReloader", "mods")
MAX_MODS = 10
MARCA_SKINS = "modreloader_skins.txt"       # mod de skins que se AGREGAN (no reemplazan)
COVER_NAME = "modreloader_portada.png"


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0


def load_config():
    try:
        with open(CONFIG, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    os.makedirs(os.path.dirname(CONFIG) or ".", exist_ok=True)
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def mods_dir():
    p = load_config().get("mods")
    return p if p else DEFAULT_MODS_DIR


def mods_available():
    p = load_config().get("mods")
    return (not p) or os.path.isdir(p)


def list_mods():
    if not mods_available():
        return []
    root = mods_dir()
    os.makedirs(root, exist_ok=True)
    return sorted(d for d in os.listdir(root)
                  if not d.startswith(".") and os.path.isdir(os.path.join(root, d)))


def mod_meta(name, base=None):
    files = size = 0
    for root, _d, fnames in os.walk(os.path.join(base or mods_dir(), name)):
        for fn in fnames:
            if fn == COVER_NAME:
                continue
            files += 1
            try:
                size += os.path.getsize(os.path.join(root, fn))
            except OSError:
                pass
    return files, size


def safe_name(name):
    """Nombre válido como carpeta (sin / \\ : * ? " < > | ni puntos/espacios al borde)."""
    n = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(name)).strip(" .")
    return n[:80] or "mod"


ARCHIVE_EXT = (".zip", ".rar", ".7z", ".tar", ".tgz", ".tar.gz", ".tbz2", ".tar.bz2", ".txz", ".tar.xz")
IMPORT_MAX_BYTES = 6 * 1024 ** 3           # tope de lo que se descomprime/copia (anti zip-bomb)
IMPORT_MAX_FILES = 50000


def is_archive(path):
    return path.lower().endswith(ARCHIVE_EXT)


def archive_stem(path):
    """Nombre del archivo sin su extensión (también .tar.gz, etc.)."""
    b = os.path.basename(path)
    for e in sorted(ARCHIVE_EXT, key=len, reverse=True):
        if b.lower().endswith(e):
            return b[:-len(e)] or "mod"
    return os.path.splitext(b)[0] or "mod"


def _check_tree(root):
    """Revisa lo extraído: sin enlaces simbólicos, nada fuera de `root` y dentro de los límites."""
    base = os.path.realpath(root) + os.sep
    files = size = 0
    for r, dirs, fns in os.walk(root):
        for n in list(dirs) + fns:
            p = os.path.join(r, n)
            if os.path.islink(p):
                try:
                    os.remove(p)
                except OSError:
                    shutil.rmtree(p, ignore_errors=True)
                if n in dirs:
                    dirs.remove(n)
                continue
            if not os.path.realpath(p).startswith(base):
                raise ValueError("El archivo trae rutas inválidas")
        for n in fns:
            p = os.path.join(r, n)
            if os.path.isfile(p):
                files += 1
                size += os.path.getsize(p)
        if files > IMPORT_MAX_FILES or size > IMPORT_MAX_BYTES:
            raise ValueError("El mod es demasiado grande (más de %d archivos o %s)" % (
                IMPORT_MAX_FILES, human_size(IMPORT_MAX_BYTES)))


def _extract_zip(path, dest):
    base = os.path.realpath(dest) + os.sep
    try:
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            if len(infos) > IMPORT_MAX_FILES or sum(i.file_size for i in infos) > IMPORT_MAX_BYTES:
                raise ValueError("El mod es demasiado grande (más de %d archivos o %s)" % (
                    IMPORT_MAX_FILES, human_size(IMPORT_MAX_BYTES)))
            for member in z.namelist():
                if not os.path.realpath(os.path.join(dest, member)).startswith(base):   # zip slip
                    raise ValueError("Ruta inválida dentro del ZIP: " + member)
            z.extractall(dest)
    except zipfile.BadZipFile:
        raise ValueError("El ZIP está dañado o incompleto")
    except RuntimeError:
        raise ValueError("El ZIP tiene contraseña")
    except NotImplementedError:
        raise ValueError("El ZIP usa una compresión no compatible; ábrelo con 7-Zip y vuelve a comprimirlo como ZIP normal")


def _extract_tar(path, dest):
    base = os.path.realpath(dest) + os.sep
    try:
        with tarfile.open(path, "r:*") as t:
            n = total = 0
            for m in t:
                if not (m.isfile() or m.isdir()):
                    continue                              # sin enlaces ni dispositivos
                out = os.path.realpath(os.path.join(dest, m.name))
                if not (out + os.sep).startswith(base):
                    raise ValueError("Ruta inválida dentro del archivo: " + m.name)
                if m.isdir():
                    os.makedirs(out, exist_ok=True)
                    continue
                n += 1
                total += m.size
                if n > IMPORT_MAX_FILES or total > IMPORT_MAX_BYTES:
                    raise ValueError("El mod es demasiado grande")
                os.makedirs(os.path.dirname(out), exist_ok=True)
                src = t.extractfile(m)
                if src is not None:
                    with src, open(out, "wb") as f:
                        shutil.copyfileobj(src, f)
    except tarfile.TarError:
        raise ValueError("El archivo está dañado o no es compatible")


def _extractors(kind):
    """Programas externos que pueden abrir .7z / .rar: [(tipo, ruta)]."""
    found = []
    for n in ("7z", "7za", "7zz", "7zr"):
        p = shutil.which(n)
        if p:
            found.append(("7z", p))
    for env in ("ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env)
        if base and os.path.isfile(os.path.join(base, "7-Zip", "7z.exe")):
            found.append(("7z", os.path.join(base, "7-Zip", "7z.exe")))
    if kind == "rar":
        for n in ("unrar", "UnRAR"):
            p = shutil.which(n)
            if p:
                found.append(("unrar", p))
        for env in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(env)
            if base and os.path.isfile(os.path.join(base, "WinRAR", "UnRAR.exe")):
                found.append(("unrar", os.path.join(base, "WinRAR", "UnRAR.exe")))
    for n in ("bsdtar", "tar"):                          # Windows 10+ trae tar.exe (libarchive)
        p = shutil.which(n)
        if p:
            found.append(("tar", p))
    return found


def _extract_external(path, dest, kind):
    """.7z/.rar: py7zr si está instalado y, si no, 7-Zip / UnRAR / tar del sistema."""
    if kind == "7z":
        try:
            import py7zr
            with py7zr.SevenZipFile(path) as z:
                z.extractall(dest)
            return
        except Exception:
            shutil.rmtree(dest, ignore_errors=True)
            os.makedirs(dest, exist_ok=True)
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}      # sin ventana de consola
    for tool, exe in _extractors(kind):
        cmd = {"7z": [exe, "x", "-y", "-o" + dest, path],
               "unrar": [exe, "x", "-y", "-idq", path, dest + os.sep],
               "tar": [exe, "-xf", path, "-C", dest]}[tool]
        try:
            r = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=900, **kw)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0 and os.listdir(dest):
            return
        shutil.rmtree(dest, ignore_errors=True)
        os.makedirs(dest, exist_ok=True)
    raise ValueError("No se pudo abrir este archivo .%s. En el celular no se pueden abrir .rar/.7z: conviértelo a .zip en tu PC." % kind)


def extract_archive(path, dest):
    """Descomprime según el CONTENIDO del archivo (no solo su extensión) y revisa el resultado."""
    os.makedirs(dest, exist_ok=True)
    try:
        with open(path, "rb") as f:
            head = f.read(8)
    except OSError:
        raise ValueError("No se pudo leer el archivo")
    if head[:2] == b"PK":
        _extract_zip(path, dest)
    elif head[:6] == b"7z\xbc\xaf\x27\x1c":
        _extract_external(path, dest, "7z")
    elif head[:4] == b"Rar!":
        _extract_external(path, dest, "rar")
    elif tarfile.is_tarfile(path):
        _extract_tar(path, dest)
    else:
        raise ValueError("Formato no compatible. Usa .zip, .rar, .7z o .tar.gz (o importa la carpeta del mod).")
    _check_tree(dest)


def _remove_junk(root):
    for r, dirs, fns in os.walk(root):
        for n in list(dirs):
            if n.lower() in modtipos.BASURA:
                shutil.rmtree(os.path.join(r, n), ignore_errors=True)
                dirs.remove(n)
        for n in fns:
            if n.lower() in modtipos.BASURA:
                try:
                    os.remove(os.path.join(r, n))
                except OSError:
                    pass


def normalize_tree(root, depth=0):
    """Ordena lo importado: quita basura, abre un archivo comprimido que venga dentro de otro y
    quita la carpeta envoltorio (si el mod trae una única carpeta que no es del juego)."""
    _remove_junk(root)
    for _ in range(4):
        entries = os.listdir(root)
        if len(entries) != 1:
            break
        only = os.path.join(root, entries[0])
        if os.path.isfile(only) and is_archive(only) and depth < 2:
            inner = root + ".inner"
            shutil.rmtree(inner, ignore_errors=True)
            extract_archive(only, inner)
            os.remove(only)
            for n in os.listdir(inner):
                shutil.move(os.path.join(inner, n), os.path.join(root, n))
            os.rmdir(inner)
            _remove_junk(root)
            depth += 1
        elif os.path.isdir(only) and entries[0].lower() not in modtipos.CARPETAS_JUEGO:
            wrap = root + ".w"
            os.rename(only, wrap)
            for n in os.listdir(wrap):
                shutil.move(os.path.join(wrap, n), os.path.join(root, n))
            os.rmdir(wrap)
            _remove_junk(root)
        else:
            break
    modtipos.adaptar_pc(root)               # mods de PC: nombres en minúsculas (Android distingue mayúsculas)


def _prepare_import(name):
    """Comprueba carpeta disponible y límite de mods. Devuelve (carpeta de mods, carpeta temporal)."""
    if not mods_available():
        raise ValueError("La carpeta de mods no está disponible (¿tarjeta SD desconectada?). "
                         "Revísala en \"Config\".")
    root = mods_dir()
    if not os.path.isdir(os.path.join(root, name)) and len(list_mods()) >= MAX_MODS:   # reemplazar sí se puede
        raise ValueError("Llegaste al máximo de %d mods. Borra alguno para agregar otro." % MAX_MODS)
    os.makedirs(root, exist_ok=True)
    now = time.time()
    for d in os.listdir(root):                                   # restos de importaciones interrumpidas
        if d.startswith((".importando-", ".viejo-")):
            p = os.path.join(root, d)
            try:
                if now - os.path.getmtime(p) > 3600:
                    shutil.rmtree(p, ignore_errors=True)
            except OSError:
                pass
    return root, os.path.join(root, ".importando-" + os.urandom(4).hex())


def _install_tree(tmp, root, name):
    """Pone la carpeta lista en su sitio; si el mod ya existía lo reemplaza entero (y conserva su portada)."""
    if not any(files for _r, _d, files in os.walk(tmp)):
        raise ValueError("El mod está vacío")
    target = os.path.join(root, name)
    old = None
    if os.path.isdir(target):
        old = os.path.join(root, ".viejo-" + os.urandom(4).hex())
        os.rename(target, old)
    try:
        os.rename(tmp, target)
    except OSError:
        if old:
            os.rename(old, target)
        raise
    if old:
        cov_old, cov_new = os.path.join(old, COVER_NAME), os.path.join(target, COVER_NAME)
        if os.path.isfile(cov_old) and not os.path.exists(cov_new):
            try:
                shutil.copy2(cov_old, cov_new)
            except OSError:
                pass
        shutil.rmtree(old, ignore_errors=True)


def import_archive(path, name=None):
    """Importa un .zip/.rar/.7z/.tar.* como mod (en mods/<nombre>/). Devuelve el nombre."""
    name = safe_name(name or archive_stem(path))
    root, tmp = _prepare_import(name)
    try:
        extract_archive(path, tmp)
        normalize_tree(tmp)
        _install_tree(tmp, root, name)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return name


import_zip = import_archive                  # nombre anterior (lo usan la descarga de la comunidad y las pruebas)


def _copy_folder(src, dst):
    files = size = 0
    for r, dirs, fns in os.walk(src):
        dirs[:] = [d for d in dirs if d.lower() not in modtipos.BASURA and not os.path.islink(os.path.join(r, d))]
        rel = os.path.relpath(r, src)
        out = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(out, exist_ok=True)
        for n in fns:
            sp = os.path.join(r, n)
            if n.lower() in modtipos.BASURA or os.path.islink(sp):
                continue
            files += 1
            size += os.path.getsize(sp)
            if files > IMPORT_MAX_FILES or size > IMPORT_MAX_BYTES:
                raise ValueError("Esa carpeta es demasiado grande para ser un mod (más de %d archivos o %s)" % (
                    IMPORT_MAX_FILES, human_size(IMPORT_MAX_BYTES)))
            shutil.copyfile(sp, os.path.join(out, n))


def import_folder(src, name=None):
    """Importa una carpeta ya descomprimida como mod. Devuelve el nombre."""
    src = os.path.abspath(src)
    if not os.path.isdir(src):
        raise ValueError("La carpeta no existe")
    name = safe_name(name or os.path.basename(src.rstrip("\\/")) or "mod")
    root, tmp = _prepare_import(name)
    rs, rr = os.path.realpath(src) + os.sep, os.path.realpath(root) + os.sep
    if rr.startswith(rs):
        raise ValueError("Esa carpeta contiene tu carpeta de mods; elige la carpeta del mod en sí.")
    if rs.startswith(rr):
        raise ValueError("Ese mod ya está en tu carpeta de mods.")
    try:
        _copy_folder(src, tmp)
        normalize_tree(tmp)
        _install_tree(tmp, root, name)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return name


def pares_skins(carpeta):
    """[(nombre, ruta .dff, ruta .txd)] de las skins de una carpeta (dff y txd con el mismo nombre, juntos)."""
    pares = []
    for r, _d, fns in os.walk(carpeta):
        bajo = {fn.lower(): fn for fn in fns}
        for low, fn in sorted(bajo.items()):
            stem, ext = os.path.splitext(low)
            if ext == ".dff" and stem + ".txd" in bajo:
                pares.append((stem, os.path.join(r, fn), os.path.join(r, bajo[stem + ".txd"])))
    return sorted(pares)


def es_mod_skins(carpeta):
    return os.path.isfile(os.path.join(carpeta, MARCA_SKINS))


def import_skins(src, name=None):
    """Importa una carpeta de skins como un mod que las agrega al juego sin reemplazar ninguna."""
    if not pares_skins(src):
        raise ValueError("En esa carpeta no hay skins: cada una necesita su .dff y su .txd con el mismo nombre.")
    name = import_folder(src, name)
    with open(os.path.join(mods_dir(), name, MARCA_SKINS), "w", encoding="utf-8") as f:
        f.write("Skins que se agregan sin reemplazar.\n")
    return name


def _nombre_nuevo(base_):
    """Un nombre de mod que todavia no exista, para no pisar otro."""
    base_ = safe_name(base_)
    nombre, n = base_, 2
    while os.path.exists(os.path.join(mods_dir(), nombre)):
        nombre, n = "%s %d" % (base_, n), n + 1
    return nombre


def importar_elegidos(carpeta, skins=False):
    """Importa los archivos elegidos (ya copiados en `carpeta`). Devuelve el nombre del ultimo mod creado.
    Mods: cada comprimido es un mod y los archivos sueltos juntos forman otro. Skins: todo es un solo mod."""
    elegidos = sorted(os.listdir(carpeta))
    if not elegidos:
        raise ValueError("No elegiste ningun archivo")
    comprimidos = [n for n in elegidos if is_archive(n)]
    sueltos = [n for n in elegidos if n not in comprimidos]
    primero = archive_stem(elegidos[0])
    if skins:
        for i, n in enumerate(comprimidos):
            ruta = os.path.join(carpeta, n)
            extract_archive(ruta, os.path.join(carpeta, "z%d" % i))
            os.remove(ruta)
        return import_skins(carpeta, _nombre_nuevo("Skins " + primero))
    ultimo = None
    for n in comprimidos:
        ultimo = import_archive(os.path.join(carpeta, n))
        os.remove(os.path.join(carpeta, n))
    if sueltos:
        ultimo = import_folder(carpeta, _nombre_nuevo(archive_stem(sueltos[0])))
    return ultimo


def mod_kinds(base, name):
    """Tipos de contenido y avisos de un mod instalado ({"tipos": [...], "avisos": [...]})."""
    folder = os.path.join(base, name)
    if es_mod_skins(folder):
        return {"tipos": ["Skins"], "autos": [],
                "avisos": ["Se agregan como skins nuevas: no reemplazan ninguna del juego"]}
    paths = []
    for r, _d, fns in os.walk(folder):
        for fn in fns:
            if fn != COVER_NAME:
                paths.append(os.path.relpath(os.path.join(r, fn), folder))
        if len(paths) > 20000:
            break
    return modtipos.detectar(paths)


def reemplazar_auto(base, name, auto_nombre, objetivo):
    """Renombra los .dff/.txd del auto `auto_nombre` del mod para que reemplacen al auto `objetivo` del juego."""
    folder = os.path.join(base, name)
    paths = []
    for r, _d, fns in os.walk(folder):
        for fn in fns:
            paths.append(os.path.relpath(os.path.join(r, fn), folder))
    for a in modtipos.detectar_autos(paths):
        if a["nombre"] == auto_nombre:
            return modtipos.renombrar_auto(folder, a, objetivo)
    raise ValueError("No se encontro ese auto en el mod")



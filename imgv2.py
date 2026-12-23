"""Lectura y reemplazo de archivos dentro de un .img de GTA San Andreas (formato VER2, ej. gta3.img).

Un .img es un directorio de entradas de 32 bytes (posicion en sectores de 2048, tamaño en sectores,
nombre de 24 bytes) seguido de los datos. Reemplazar un auto = cambiar infernus.dff/infernus.txd por
los del mod. Si el archivo nuevo cabe en el hueco del original se escribe ahi; si no, se agrega al
final del .img y la entrada apunta alli (el hueco viejo queda sin usar). Solo libreria estandar.
"""
import os
import struct

SECTOR = 2048
_MAGIC = b"VER2"


class ImgError(ValueError):
    pass


def _directorio(f):
    f.seek(0)
    cab = f.read(8)
    if len(cab) < 8 or cab[:4] != _MAGIC:
        raise ImgError("No es un .img de GTA San Andreas (VER2)")
    n = struct.unpack("<I", cab[4:])[0]
    if n > 200000:
        raise ImgError("El .img parece dañado")
    raw = f.read(n * 32)
    if len(raw) < n * 32:
        raise ImgError("El .img parece dañado")
    entradas = {}
    for i in range(n):
        off, stream, _arch, nombre = struct.unpack_from("<IHH24s", raw, i * 32)
        nombre = nombre.split(b"\0", 1)[0].decode("latin-1").lower()
        entradas[nombre] = (i, off, stream)
    return entradas


def nombres(img):
    """Lista de los nombres de archivo del .img (en minusculas)."""
    with open(img, "rb") as f:
        return sorted(_directorio(f))


def leer(img, nombre):
    """Bytes de un archivo del .img, o None si no esta."""
    with open(img, "rb") as f:
        e = _directorio(f).get(nombre.lower())
        if not e:
            return None
        f.seek(e[1] * SECTOR)
        return f.read(e[2] * SECTOR)


def reemplazar(img, archivos):
    """Reemplaza archivos del .img. archivos = {nombre: bytes}. Si falta alguno de los nombres no
    cambia nada y avisa cuales. Devuelve la lista de nombres reemplazados."""
    with open(img, "r+b") as f:
        ent = _directorio(f)
        faltan = sorted(n for n in archivos if n.lower() not in ent)
        if faltan:
            raise ImgError("El .img no tiene: " + ", ".join(faltan))
        for nombre, datos in archivos.items():
            i, off, stream = ent[nombre.lower()]
            sectores = max(1, -(-len(datos) // SECTOR))
            if sectores > 0xFFFF:
                raise ImgError("%s es demasiado grande para un .img" % nombre)
            if sectores <= stream:
                destino = off
            else:
                f.seek(0, os.SEEK_END)
                fin = f.tell()
                destino = -(-fin // SECTOR)
                if destino * SECTOR > fin:
                    f.write(b"\0" * (destino * SECTOR - fin))
            f.seek(destino * SECTOR)
            f.write(datos + b"\0" * (sectores * SECTOR - len(datos)))
            f.seek(8 + i * 32)
            f.write(struct.pack("<IHH", destino, sectores, 0))
            ent[nombre.lower()] = (i, destino, sectores)
    return list(archivos)


def _registros(f):
    """Entradas crudas del directorio, en orden: [[posicion, streaming, archivo, nombre24], ...]."""
    _directorio(f)                                   # valida la cabecera
    f.seek(4)
    n = struct.unpack("<I", f.read(4))[0]
    raw = f.read(n * 32)
    return [list(struct.unpack_from("<IHH24s", raw, i * 32)) for i in range(n)]


def _al_final(f, datos):
    """Escribe datos al final del .img (alineado a sector). Devuelve (sector, sectores)."""
    f.seek(0, os.SEEK_END)
    fin = f.tell()
    destino = -(-fin // SECTOR)
    f.write(b"\0" * (destino * SECTOR - fin))
    sectores = max(1, -(-len(datos) // SECTOR))
    f.write(datos + b"\0" * (sectores * SECTOR - len(datos)))
    return destino, sectores


def agregar(img, archivos):
    """Agrega archivos NUEVOS al .img sin tocar los que ya estan. archivos = {nombre: bytes}."""
    with open(img, "r+b") as f:
        regs = _registros(f)
        hay = set(_directorio(f))
        for nombre, datos in archivos.items():
            if nombre.lower() in hay:
                raise ImgError("El .img ya tiene: " + nombre)
            if len(nombre.encode("latin-1")) > 23:
                raise ImgError("Nombre demasiado largo: " + nombre)
            if len(datos) > 0xFFFF * SECTOR:
                raise ImgError("%s es demasiado grande para un .img" % nombre)
        # el directorio crece: lo que este donde van las entradas nuevas se muda al final
        necesario = 8 + (len(regs) + len(archivos)) * 32
        f.seek(0, os.SEEK_END)
        if f.tell() < necesario:
            f.write(b"\0" * (necesario - f.tell()))
        for i, r in enumerate(regs):
            if r[0] * SECTOR < necesario:
                f.seek(r[0] * SECTOR)
                datos = f.read((r[1] or r[2]) * SECTOR)
                r[0] = _al_final(f, datos)[0]
                f.seek(8 + i * 32)
                f.write(struct.pack("<I", r[0]))
        nuevos = []
        for nombre, datos in archivos.items():
            destino, sectores = _al_final(f, datos)
            nuevos.append(struct.pack("<IHH24s", destino, sectores, 0, nombre.encode("latin-1")))
        f.seek(8 + len(regs) * 32)
        f.write(b"".join(nuevos))
        f.seek(4)                                    # la cantidad se cambia al final, por si se corta antes
        f.write(struct.pack("<I", len(regs) + len(nuevos)))


def borrar(img, nombres_):
    """Saca del .img las entradas indicadas (para quitar lo que se habia agregado)."""
    fuera = {n.lower() for n in nombres_}
    with open(img, "r+b") as f:
        regs = _registros(f)
        quedan = [r for r in regs if r[3].split(b"\0", 1)[0].decode("latin-1").lower() not in fuera]
        f.seek(8)
        f.write(b"".join(struct.pack("<IHH24s", *r) for r in quedan))
        f.write(b"\0" * ((len(regs) - len(quedan)) * 32))
        f.seek(4)
        f.write(struct.pack("<I", len(quedan)))
        usado = max([(r[0] + (r[1] or r[2])) * SECTOR for r in quedan] + [8 + len(quedan) * 32])
        f.seek(0, os.SEEK_END)
        if usado < f.tell():
            f.truncate(usado)                        # recupera el espacio del final

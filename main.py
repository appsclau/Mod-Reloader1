"""Mod Reloader para Android (Kivy). Misma logica que la version de escritorio: importa mods, los ordena,
detecta su tipo y ahora tambien los instala en GTA San Andreas (instalador.py)."""
import os
import shutil
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics.texture import Texture
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.properties import BooleanProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.widget import Widget
from kivy.utils import escape_markup, platform

import instalador
import modtipos
import nucleo
import portadas

GAME_PKG = "com.rockstargames.gtasa"
SD = "/storage/emulated/0"
DATA_DEFECTO = SD + "/Android/data/" + GAME_PKG + "/files"
MODS_DEFECTO = SD + "/ModReloader/mods"

FONDO = (0.03, 0.09, 0.31, 1)          # colores del logo: azul, blanco, verde Android y amarillo del casco
PANEL = (0.08, 0.26, 0.62, 1)
ELEGIDO = (0.12, 0.42, 0.90, 1)
ACENTO = (0.16, 0.66, 0.30, 1)
AMARILLO = (0.97, 0.82, 0.05, 1)
PELIGRO = (0.78, 0.20, 0.24, 1)
GRIS = (0.78, 0.85, 1.0, 1)
VERDE = (0.24, 0.86, 0.36, 1)
ROJO = (0.92, 0.27, 0.27, 1)
AQUI = os.path.dirname(os.path.abspath(__file__))


def redondear(w, color):
    """Fondo de esquinas redondeadas; w.color_fondo permite cambiarlo despues."""
    w.background_normal = w.background_down = ""
    w.background_color = (0, 0, 0, 0)
    with w.canvas.before:
        w.color_fondo = Color(*color)
        forma = RoundedRectangle(radius=[dp(14)])

    def mover(*_):
        forma.pos, forma.size = w.pos, w.size
    w.bind(pos=mover, size=mover)
    mover()


def pedir_permisos(cuando_respondan=None):
    """Almacenamiento (Android 6+). La app apunta a Android 9 para tener acceso clasico a los archivos."""
    if platform != "android":
        return
    try:
        from android.permissions import Permission, request_permissions
        request_permissions([Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE],
                            (lambda permisos, resultados: Clock.schedule_once(lambda dt: cuando_respondan()))
                            if cuando_respondan else None)
    except Exception:
        pass


def lanzar_juego():
    if platform != "android":
        raise ValueError("Solo funciona en el celular")
    from jnius import autoclass
    act = autoclass("org.kivy.android.PythonActivity").mActivity
    intent = act.getPackageManager().getLaunchIntentForPackage(GAME_PKG)
    if intent is None:
        raise ValueError("No encuentro GTA San Andreas instalado")
    act.startActivity(intent)


PEDIDO = 4711


def copiar_elegido(elegido, carpeta):
    """Copia un archivo elegido (ruta, o direccion content:// / file:// de Android) dentro de `carpeta`."""
    if isinstance(elegido, str):
        ruta, nombre = elegido, os.path.basename(elegido)
    elif elegido.getScheme() == "file":
        ruta = elegido.getPath()
        nombre = os.path.basename(ruta)
    else:
        from jnius import autoclass
        resolver = autoclass("org.kivy.android.PythonActivity").mActivity.getContentResolver()
        cursor = resolver.query(elegido, None, None, None, None)
        nombre = None
        if cursor is not None:
            if cursor.moveToFirst():
                nombre = cursor.getString(cursor.getColumnIndex("_display_name"))
            cursor.close()
        nombre = nombre or elegido.getLastPathSegment()
        ruta = resolver.openFileDescriptor(elegido, "r").detachFd()
    with open(ruta, "rb") as origen, open(os.path.join(carpeta, nucleo.safe_name(nombre)), "wb") as destino:
        shutil.copyfileobj(origen, destino)


def boton(texto, cb, color=PANEL, **kw):
    b = Button(text=texto, on_release=lambda *_: cb(), font_size=sp(15), bold=True, **kw)
    redondear(b, color)
    b.bind(state=lambda w, v: setattr(w.color_fondo, "a", 0.65 if v == "down" else 1))
    return b


def fundir(b, ruta, fila):
    """Tarjeta del mod: la imagen entera (sin estirar ni recortar) arriba y el nombre debajo, unidos."""
    try:
        textura = CoreImage(ruta, nocache=True, mipmap=True).texture
    except Exception:                                  # imagen dañada: queda el boton normal
        return
    sombra = Texture.create(size=(1, 64), colorfmt="rgba")
    sombra.blit_buffer(bytes(v for i in range(64) for v in (255, 255, 255, int(255 * (1 - i / 63.0) ** 1.5))),
                       colorfmt="rgba", bufferfmt="ubyte")
    with b.canvas.before:
        Color(1, 1, 1, 1)
        foto = Rectangle(texture=textura)
        tinte = Color(*PANEL)                          # el degradado toma el color de la tarjeta
        degradado = Rectangle(texture=sombra)
        borde = Color(*VERDE)
        marco = Line(width=dp(1.6))
    b.valign = "bottom"
    banda = dp(42)                                     # lugar del nombre, debajo de la imagen

    def acomodar(*_):
        w, h = textura.size
        margen = dp(6)                                 # la imagen va enmarcada, sin tocar las esquinas
        ancho = b.width - 2 * margen
        alto = ancho * h / float(w)
        if alto > dp(100):                             # tarjeta baja: la imagen entra entera, mas chica
            alto, ancho = dp(100), dp(100) * w / float(h)
        fila.height = alto + banda + margen
        foto.size = (ancho, alto)
        foto.pos = (b.x + (b.width - ancho) / 2, b.top - margen - alto)
        degradado.pos = (foto.pos[0], foto.pos[1])
        degradado.size = (ancho, dp(16))
        marco.rounded_rectangle = (b.x, b.y, b.width, b.height, dp(14))
        borde.a = 1 if b.state == "down" else 0
        tinte.rgba = ELEGIDO if b.state == "down" else PANEL
        b.text_size = (b.width - dp(24), b.height - dp(8))
    b.bind(pos=acomodar, size=acomodar, state=acomodar)
    acomodar()


class ModReloader(App):
    title = "Mod Reloader"
    icon = "assets/icon.png"

    def build(self):
        Window.clearcolor = FONDO
        Builder.load_string("<Popup>:\n    background: ''\n    background_color: 0.05, 0.14, 0.42, 1\n"
                            "    separator_color: 0.24, 0.86, 0.36, 1\n")
        Window.softinput_mode = "below_target"
        nucleo.CONFIG = os.path.join(self.user_data_dir, "config.json")
        cfg = nucleo.load_config()
        if platform == "android":
            cfg.setdefault("mods", MODS_DEFECTO)
            cfg.setdefault("data", DATA_DEFECTO)
        else:
            cfg.setdefault("mods", nucleo.DEFAULT_MODS_DIR)
            cfg.setdefault("data", os.path.join(os.path.expanduser("~"), "ModReloader", "data"))
        nucleo.save_config(cfg)
        self.sel = None
        self.espera = None
        self.filas = {}
        self.kinds = {}
        self.buscando = set()
        self.fallidos = set()

        raiz = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        with raiz.canvas.before:
            Color(1, 1, 1, 1)
            rayos = Rectangle(source=os.path.join(AQUI, "assets", "fondo.png"))
        raiz.bind(pos=lambda w, v: setattr(rayos, "pos", v), size=lambda w, v: setattr(rayos, "size", v))
        raiz.add_widget(Image(source=os.path.join(AQUI, "assets", "logo.png"), size_hint_y=None, height=dp(120), mipmap=True))
        self.contador = Label(text="", font_size=sp(13), bold=True, color=AMARILLO, size_hint_y=None, height=dp(20))
        raiz.add_widget(self.contador)

        sv = ScrollView(do_scroll_x=False)
        self.lista = GridLayout(cols=1, size_hint_y=None, spacing=dp(6))
        self.lista.bind(minimum_height=self.lista.setter("height"))
        sv.add_widget(self.lista)
        raiz.add_widget(sv)

        det = ScrollView(size_hint_y=None, height=dp(120), do_scroll_x=False)
        self.detalle = Label(text="", font_size=sp(12), color=GRIS, halign="left", valign="top",
                             size_hint_y=None, markup=True)
        self.detalle.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                          texture_size=lambda w, v: setattr(w, "height", max(v[1], dp(120))))
        det.add_widget(self.detalle)
        raiz.add_widget(det)

        fila1 = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        fila1.add_widget(boton("+ Mod", lambda: self.buscar(False), ACENTO))
        fila1.add_widget(boton("+ Skins", lambda: self.buscar(True), ACENTO))
        raiz.add_widget(fila1)
        fila2 = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        fila2.add_widget(boton("Aplicar cambios", self.aplicar))
        fila2.add_widget(boton("Lanzar juego", self.lanzar, ACENTO))
        raiz.add_widget(fila2)
        fila3 = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        fila3.add_widget(boton("Activar / Desactivar", self.alternar, ACENTO, size_hint_x=1.7))
        fila3.add_widget(boton("Borrar mod", self.borrar_sel, PELIGRO))
        fila3.add_widget(boton("Config", self.abrir_config))
        raiz.add_widget(fila3)

        Clock.schedule_once(lambda dt: pedir_permisos(self.refrescar), 0.5)
        self.refrescar()
        return raiz

    # ---------- ventanas ----------
    def aviso(self, titulo, texto):
        cont = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10))
        lb = Label(text=texto, font_size=sp(13), halign="left", valign="top")
        lb.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        cont.add_widget(lb)
        p = Popup(title=titulo, content=cont, size_hint=(0.92, 0.6))
        cont.add_widget(boton("OK", p.dismiss, size_hint_y=None, height=dp(44)))
        p.open()

    def preguntar(self, titulo, texto, cb, valor=""):
        cont = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10))
        lb = Label(text=texto, font_size=sp(13), halign="left", valign="top")
        lb.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        cont.add_widget(lb)
        ti = TextInput(text=valor, multiline=False, size_hint_y=None, height=dp(44), font_size=sp(15))
        cont.add_widget(ti)
        fila = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        p = Popup(title=titulo, content=cont, size_hint=(0.92, 0.6), auto_dismiss=False)
        fila.add_widget(boton("Cancelar", p.dismiss))
        fila.add_widget(boton("Aceptar", lambda: (p.dismiss(), cb(ti.text.strip())), ACENTO))
        cont.add_widget(fila)
        p.open()
        Clock.schedule_once(lambda dt: setattr(ti, "focus", True), 0.2)

    def confirmar(self, titulo, texto, cb):
        cont = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(10))
        lb = Label(text=texto, font_size=sp(13), halign="left", valign="top")
        lb.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        cont.add_widget(lb)
        fila = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        p = Popup(title=titulo, content=cont, size_hint=(0.92, 0.5))
        fila.add_widget(boton("Cancelar", p.dismiss))
        fila.add_widget(boton("Si", lambda: (p.dismiss(), cb()), ACENTO))
        cont.add_widget(fila)
        p.open()

    def elegir(self, titulo, carpeta, cb, inicio=None):
        """Selector de archivos/carpetas. carpeta=True elige la carpeta abierta; False elige un archivo comprimido."""
        ini = next((p for p in (inicio, SD, os.path.expanduser("~")) if p and os.path.isdir(p)), "/")
        if carpeta:
            fc = FileChooserListView(path=ini, dirselect=True,
                                     filters=[lambda d, f: os.path.isdir(os.path.join(d, f))])
        else:
            fc = FileChooserListView(path=ini, filters=[lambda d, f: os.path.isdir(os.path.join(d, f))
                                                        or nucleo.is_archive(f)])
        cont = BoxLayout(orientation="vertical", spacing=dp(6))
        ruta = Label(text=ini, size_hint_y=None, height=dp(24), font_size=sp(11), color=GRIS)
        fc.bind(path=lambda w, v: setattr(ruta, "text", v))
        cont.add_widget(ruta)
        cont.add_widget(fc)
        fila = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        p = Popup(title=titulo, content=cont, size_hint=(0.96, 0.9))

        def ok():
            if carpeta:
                sel = fc.selection[0] if fc.selection and os.path.isdir(fc.selection[0]) else fc.path
            else:
                if not fc.selection or os.path.isdir(fc.selection[0]):
                    return
                sel = fc.selection[0]
            p.dismiss()
            cb(sel)
        fila.add_widget(boton("Cancelar", p.dismiss))
        fila.add_widget(boton("Elegir esta carpeta" if carpeta else "Elegir", ok, ACENTO))
        cont.add_widget(fila)
        p.open()

    # ---------- trabajo en segundo plano ----------
    def correr(self, texto, trabajo, listo):
        if self.espera:
            return
        cont = BoxLayout(orientation="vertical", padding=dp(14))
        cont.add_widget(Label(text=texto, font_size=sp(14)))
        self.espera = Popup(title="Mod Reloader", content=cont, size_hint=(0.8, 0.25), auto_dismiss=False)
        self.espera.open()

        def hilo():
            try:
                r, e = trabajo(), None
            except Exception as ex:                                  # se muestra en pantalla
                r, e = None, ex
            Clock.schedule_once(lambda dt: self.fin(listo, r, e))
        threading.Thread(target=hilo, daemon=True).start()

    def fin(self, listo, r, e):
        if self.espera:
            self.espera.dismiss()
            self.espera = None
        self.refrescar()
        if e is not None:
            self.aviso("Error", str(e) or e.__class__.__name__)
        elif listo:
            listo(r)

    # ---------- lista ----------
    def asegurar_carpeta(self):
        """Crea la carpeta de mods si hace falta (en el primer arranque el permiso puede tardar en llegar)."""
        try:
            os.makedirs(nucleo.load_config().get("mods") or nucleo.DEFAULT_MODS_DIR, exist_ok=True)
        except OSError:
            pass

    def refrescar(self):
        self.asegurar_carpeta()
        try:
            mods = nucleo.list_mods()
        except OSError:                       # sin permiso de almacenamiento todavia
            mods = []
        base = nucleo.mods_dir()
        est = instalador.cargar_estado(base) if os.path.isdir(base) else {}
        self.contador.text = "%d/%d mods" % (len(mods), nucleo.MAX_MODS)
        if self.sel not in mods:
            self.sel = None
        self.lista.clear_widgets()
        self.kinds = {}
        if not mods:
            self.lista.add_widget(Label(text="Todavia no hay mods.\nImporta un .zip o una carpeta.",
                                        size_hint_y=None, height=dp(90), color=GRIS, halign="center"))
        self.filas = {}
        activos = instalador.cargar_activos(base) if os.path.isdir(base) else {}
        for m in mods:
            k = self.kinds[m] = nucleo.mod_kinds(base, m)
            etiqueta = modtipos.etiqueta(k["tipos"], 2) or "sin clasificar"
            marca = "  [color=66ff88]activado[/color]" if activos.get(m) else ""
            b = ToggleButton(text="%s%s\n[size=%d][color=c7d8ff]%s[/color][/size]" % (
                                 escape_markup(m), marca, int(sp(11)), escape_markup(etiqueta)),
                             markup=True, group="mods", allow_no_selection=True,
                             halign="left", valign="middle", font_size=sp(15),
                             state="down" if m == self.sel else "normal")
            redondear(b, PANEL)
            b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(24), v[1] - dp(16))))
            b.bind(on_release=lambda w, m=m: self.elegido(m, w))
            self.filas[m] = b
            portada = portadas.ruta(m)
            fila = BoxLayout(size_hint_y=None, height=dp(58))
            if os.path.isfile(portada):
                fundir(b, portada, fila)
            elif m not in self.fallidos:
                self.buscar_portada(m)                 # sola, sin tener que tocar el mod
            fila.add_widget(b)
            self.lista.add_widget(fila)
        self.pintar_detalle()

    def alternar(self):
        """Activa o desactiva el mod elegido. Se aplica al lanzar el juego (o con "Aplicar cambios")."""
        m = self.necesita_sel()
        if not m:
            return
        try:
            instalador.fijar_activo(m, not instalador.esta_activo(m))
        except OSError as ex:
            self.aviso("Error", "No se pudo guardar: %s" % ex)
            return
        self.refrescar()

    def buscar_portada(self, nombre):
        if nombre in self.buscando or portadas.es_hd(nombre):
            return
        self.buscando.add(nombre)

        def hilo():
            try:
                portadas.buscar(nombre)
                fallo = False
            except Exception:
                fallo = True
            Clock.schedule_once(lambda dt: listo(fallo))

        def listo(fallo):
            self.buscando.discard(nombre)
            if not fallo:
                self.refrescar()
                return
            self.fallidos.add(nombre)
            if self.sel == nombre:
                self.detalle.text += "\nNo se pudo traer una imagen (revisa internet)."
        threading.Thread(target=hilo, daemon=True).start()

    def elegido(self, nombre, boton_):
        self.sel = nombre if boton_.state == "down" else None
        self.pintar_detalle()
        if self.sel:
            self.buscar_portada(nombre)

    def pintar_detalle(self):
        for b in self.filas.values():
            b.color_fondo.rgba = ELEGIDO if b.state == "down" else PANEL
        if not self.sel:
            self.detalle.text = ("Toca un mod y despues \"Activar / Desactivar\".\nSe aplica al lanzar el juego."
                                 "\n\nCarpeta de mods: %s" % escape_markup(nucleo.mods_dir()))
            return
        k = self.kinds.get(self.sel) or {"tipos": [], "avisos": []}
        n, tam = nucleo.mod_meta(self.sel)
        base = nucleo.mods_dir()
        lineas = ["[b]%s[/b]" % escape_markup(self.sel),
                  "%d archivos · %s" % (n, nucleo.human_size(tam)),
                  "Tipo: " + (escape_markup(", ".join(k["tipos"])) or "sin clasificar"),
                  "Estado: " + ("[color=66ff88]activado[/color]" if instalador.esta_activo(self.sel, base)
                                else "desactivado"),
                  "En el juego ahora: " + ("[color=66dd88]puesto[/color]" if instalador.instalado(self.sel, base)
                                           else "no puesto")]
        puestas = instalador.cargar_estado(base).get(self.sel, {}).get("skins")
        if puestas:
            lineas.append("Nombres en el juego: " + escape_markup(", ".join(puestas)))
        lineas += ["[color=f0a050]• %s[/color]" % escape_markup(a) for a in k["avisos"]]
        self.detalle.text = "\n".join(lineas)

    # ---------- acciones ----------
    def buscar(self, skins):
        """Abre el buscador de archivos del celular (se pueden elegir varios)."""
        if platform != "android":                      # en la PC: el selector propio, de a un archivo
            self.elegir("Elige un archivo", False, lambda p: self.traer([p], skins))
            return
        try:
            from android import activity
            from jnius import autoclass, cast
            Intent = autoclass("android.content.Intent")
            pedido = Intent(Intent.ACTION_GET_CONTENT)
            pedido.setType("*/*")
            pedido.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, True)
            titulo = cast("java.lang.CharSequence", autoclass("java.lang.String")("Buscar con"))
            self.pide_skins = skins
            activity.unbind(on_activity_result=self.respuesta)
            activity.bind(on_activity_result=self.respuesta)
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            act.startActivityForResult(Intent.createChooser(pedido, titulo), PEDIDO)
        except Exception as ex:
            self.aviso("Error", "No se pudo abrir el buscador de archivos: %s" % ex)

    def respuesta(self, codigo, resultado, datos):
        if codigo != PEDIDO or resultado != -1 or datos is None:       # -1 = RESULT_OK
            return
        varios = datos.getClipData()
        if varios is not None:
            uris = [varios.getItemAt(i).getUri() for i in range(varios.getItemCount())]
        else:
            uris = [datos.getData()]
        Clock.schedule_once(lambda dt: self.traer(uris, self.pide_skins))

    def traer(self, elegidos, skins):
        """Copia lo elegido a una carpeta temporal de la app y lo importa."""
        temporal = os.path.join(self.user_data_dir, "elegidos")

        def trabajo():
            shutil.rmtree(temporal, ignore_errors=True)
            os.makedirs(temporal)
            try:
                for e in elegidos:
                    copiar_elegido(e, temporal)
                return nucleo.importar_elegidos(temporal, skins)
            finally:
                shutil.rmtree(temporal, ignore_errors=True)
                if platform == "android":
                    import jnius
                    jnius.detach()                     # obligatorio en hilos que usaron Java
        self.correr("Importando…", trabajo, self.skins_importadas if skins else self.importado)

    def skins_importadas(self, nombre):
        self.sel = nombre
        self.refrescar()
        self.aviso("Skins importadas", "Toca \"Activar / Desactivar\" y despues \"Aplicar cambios\". "
                   "Se agregan sin reemplazar ninguna; para usarlas en el juego necesitas un selector de "
                   "skins (CLEO) que las cargue por su nombre.")

    def importado(self, nombre):
        self.sel = nombre
        self.refrescar()
        self.preguntar_autos(nombre)

    def preguntar_autos(self, nombre, texto=None):
        """Autos con nombre propio (lambo.dff): pregunta cual auto del juego reemplazan y renombra los archivos."""
        nuevos = [a for a in self.kinds.get(nombre, {}).get("autos", []) if not a["reemplaza"]
                  and not instalador.existe_en_juego(self.data_dir(), a["nombre"] + ".dff")]
        if not nuevos:
            return
        a = nuevos[0]
        msg = texto or ("El auto \"%s\" no tiene nombre de un auto del juego.\n\nEscribe el auto que quieres "
                        "reemplazar (ej: infernus, turismo, cheetah, elegy...). Se renombran sus .dff y .txd. "
                        "Cancelar lo deja como esta." % a["nombre"])

        def listo(resp):
            if not resp:
                return
            try:
                nucleo.reemplazar_auto(nucleo.mods_dir(), nombre, a["nombre"], resp)
            except ValueError as ex:
                self.preguntar_autos(nombre, "%s\n\nPrueba con otro nombre." % ex)
                return
            except OSError as ex:
                self.aviso("Error", "No se pudo renombrar: %s" % ex)
                return
            self.refrescar()
            self.preguntar_autos(nombre)                   # por si hay mas autos sin nombre
        self.preguntar("Reemplazar auto", msg, listo)

    def necesita_sel(self):
        if not self.sel:
            self.aviso("Mod Reloader", "Primero elige un mod de la lista.")
        return self.sel

    def data_dir(self):
        return nucleo.load_config().get("data") or ""

    def resumen(self, r):
        partes = []
        if r["instalados"]:
            partes.append("Puestos en el juego: " + ", ".join(r["instalados"]))
        if r["quitados"]:
            partes.append("Quitados del juego: " + ", ".join(r["quitados"]))
        if not partes and not r["errores"]:
            partes.append("Todo estaba al dia.")
        for n, lista in r.get("omitidos", []):
            partes.append("%s: %d archivos NO se pudieron poner (%s)" % (n, len(lista), ", ".join(lista[:4])))
        if r["errores"]:
            partes.append("Con problemas:\n" + "\n".join("- %s: %s" % (n, e) for n, e in r["errores"]))
        return "\n\n".join(partes)

    def aplicar(self):
        """Pone en el juego los mods activados y quita los desactivados."""
        self.correr("Aplicando cambios…", lambda: instalador.sincronizar(self.data_dir()),
                    lambda r: self.aviso("Cambios aplicados" if not r["errores"] else "Aplicado con problemas",
                                         self.resumen(r)))

    def borrar_sel(self):
        m = self.necesita_sel()
        if not m:
            return

        def trabajo():
            if instalador.instalado(m):
                instalador.quitar(m, self.data_dir())
            instalador.fijar_activo(m, False)
            shutil.rmtree(os.path.join(nucleo.mods_dir(), m), ignore_errors=True)

        def hacer():                          # en segundo plano: tocar el .img puede tardar
            self.sel = None
            self.correr("Borrando…", trabajo, None)
        self.confirmar("Borrar mod", "¿Borrar \"%s\"? Si esta instalado en el juego, tambien se quita." % m, hacer)

    def lanzar(self):
        """Primero deja el juego segun que mods estan activados y despues lo abre."""
        base = nucleo.mods_dir()
        activos = instalador.cargar_activos(base)
        hay_trabajo = bool(instalador.cargar_estado(base)) or any(activos.values())
        if not hay_trabajo:
            self.abrir_juego()
            return

        def listo(r):
            if r["errores"]:
                self.confirmar("Hubo problemas", self.resumen(r) + "\n\n¿Lanzar el juego igual?", self.abrir_juego)
            else:
                self.abrir_juego()
        self.correr("Preparando mods…", lambda: instalador.sincronizar(self.data_dir()), listo)

    def abrir_juego(self):
        try:
            lanzar_juego()
        except Exception as ex:
            self.aviso("Mod Reloader", str(ex))

    def abrir_config(self):
        cfg = nucleo.load_config()
        cont = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(6))
        campos = {}
        for clave, etiqueta in (("mods", "Carpeta de mods"), ("data", "Carpeta de datos del juego")):
            cont.add_widget(Label(text=etiqueta, size_hint_y=None, height=dp(22), font_size=sp(12),
                                  color=GRIS, halign="left"))
            fila = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
            ti = TextInput(text=cfg.get(clave, ""), multiline=False, font_size=sp(12))
            campos[clave] = ti
            fila.add_widget(ti)
            fila.add_widget(boton("...", lambda t=ti: self.elegir("Elige la carpeta", True,
                                                                  lambda p: setattr(t, "text", p), t.text),
                                  size_hint_x=None, width=dp(48)))
            cont.add_widget(fila)
        nota = Label(text="Los mods se guardan en la carpeta de mods. La carpeta de datos es donde GTA San "
                          "Andreas guarda sus archivos (normalmente Android/data/%s/files)." % GAME_PKG,
                     font_size=sp(11), color=GRIS, halign="left", valign="top")
        nota.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        cont.add_widget(nota)
        p = Popup(title="Config", content=cont, size_hint=(0.96, 0.7))

        def guardar():
            cfg2 = nucleo.load_config()
            for k, ti in campos.items():
                cfg2[k] = ti.text.strip()
            try:
                os.makedirs(cfg2["mods"], exist_ok=True)
            except OSError as ex:
                self.aviso("Error", "No se pudo crear la carpeta de mods: %s" % ex)
                return
            nucleo.save_config(cfg2)
            p.dismiss()
            self.refrescar()
        fila = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        fila.add_widget(boton("Cancelar", p.dismiss))
        fila.add_widget(boton("Guardar", guardar, ACENTO))
        cont.add_widget(fila)
        p.open()


if __name__ == "__main__":
    ModReloader().run()

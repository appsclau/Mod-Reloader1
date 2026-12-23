"""Ofusca el codigo del proyecto antes de que lo compile Buildozer (lo corre apk.yml en GitHub,
sobre la copia descartable que hace el propio GitHub, nunca sobre tu copia local).

No cambia como funciona la app: solo le quita los comentarios, las explicaciones de cada
funcion (docstrings) y les pone nombres sin sentido a las variables de adentro de cada funcion.
Asi, alguien que abra el .apk con un descompilador ve una maraña de codigo sin explicaciones.
No toca los nombres de funciones, clases ni variables que se usan entre archivos (por ejemplo
modtipos.VEHICULOS), porque eso rompería la app.
"""
import python_minifier as pm

ARCHIVOS = ["main.py", "nucleo.py", "modtipos.py", "instalador.py", "imgv2.py", "portadas.py"]

for nombre in ARCHIVOS:
    codigo = open(nombre, "r", encoding="utf-8").read()
    listo = pm.minify(codigo, filename=nombre, remove_literal_statements=True,
                      rename_locals=True, rename_globals=False)
    open(nombre, "w", encoding="utf-8").write(listo)
    print("Ofuscado:", nombre)

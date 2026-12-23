[app]
title = Mod Reloader
package.name = modreloader
package.domain = org.modreloader
source.dir = .
source.include_exts = py,png,json
source.exclude_dirs = .github,bin,.buildozer,__pycache__
source.exclude_patterns = ofuscar_build.py,LEEME-android.txt,apk.yml
version = 1.0
requirements = python3,kivy==2.3.0,pyjnius,openssl,certifi
orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/assets/icon.png

# Android 9 (api 28) como objetivo: asi la app tiene acceso clasico a los archivos (incluida
# Android/data en Android 10 o menos). Se instala sin problemas en celulares mas nuevos.
android.api = 28
android.minapi = 21
android.ndk = 25b
android.ndk_api = 21
android.archs = armeabi-v7a
android.permissions = INTERNET,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
android.accept_sdk_license = True
android.allow_backup = False

[buildozer]
log_level = 2
warn_on_root = 1

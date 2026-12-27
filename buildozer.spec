[app]

# Nom et identité du paquet
title = MediaX Downloader
package.name = mediaxdownloader
package.domain = com.mediax

# Sources embarquées dans l'APK
source.dir = .
source.include_exts = py,png,jpg,jpeg,json,ttf,kv,atlas
source.include_patterns = assets/images/*,assets/icons/*
source.exclude_dirs = tests,tools,.github,.screens,__pycache__,bin,.buildozer
source.exclude_patterns = .debug*,*.pyc,*.md,requirements.txt,*.log

version = 1.0.0

# Dépendances Python (équivalent Android de requirements.txt).
# KivyMD 1.2.0 est utilisé avec Kivy 2.3.1 ; yt-dlp reste en Python pur.
requirements = python3,kivy==2.3.1,kivymd==1.2.0,pillow,requests,urllib3,certifi,charset-normalizer,idna,yt-dlp==2026.12.12

# Icône et écran de démarrage
icon.filename = %(source.dir)s/assets/icons/icon.png
presplash.filename = %(source.dir)s/assets/images/presplash.png

# Configuration Android
orientation = portrait
fullscreen = 0
android.api = 34
android.minapi = 24
android.ndk = 28c
android.ndk_api = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.enable_androidx = True
android.skip_update = True
android.private_storage = True
android.allow_backup = False
android.copy_libs = 1
android.permissions = INTERNET,ACCESS_NETWORK_STATE,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE
android.logcat_filters = *:S python:D

# Pas de service en arrière-plan : les téléchargements s'arrêtent avec l'app.
services =

# Le projet n'utilise ni recette Python externe, ni code C/Java personnalisé.
p4a.branch = master

[buildozer]
log_level = 2
warn_on_root = 1

# MediaX Downloader

Application Android (et bureau pour le développement) en Python, Kivy et KivyMD, permettant d'analyser un lien public puis de télécharger une vidéo déjà muxée ou un fichier audio seul. Entièrement en français, hors compte, publicité et traçage.

## Fonctionnalités

- **Accueil** : collage/saisie d'un lien, validation, détection de plateforme et rappel des règles d'usage.
- **Analyse** : récupération des informations publiques via yt-dlp dans un thread séparé ; écran de chargement, erreurs classifiées en français et bouton **Ouvrir sur la plateforme** en solution de repli.
- **Choix du format** : formats vidéo **déjà muxés** (image + son dans un même fichier) ou audio seul, avec taille estimée, codecs et format recommandé.
- **Téléchargements** : file limitée à 2 transferts simultanés, progression, vitesse, ETA, pause/annulation, reprise, reprise après erreur ou interruption.
- **Bibliothèque** : médias enregistrés groupés par date, filtres Tous/Vidéos/Audio, lecture, partage et suppression confirmée.
- **Paramètres** : thèmes sombre (défaut) et clair, choix du dossier de stockage, espace disponible, version et mentions légales.
- **Android** : stockage privé de l'application ou dossier public, export MediaStore pour lire/partager, permissions demandées uniquement selon la version d'Android.

### Plateformes reconnues

YouTube, Facebook, TikTok, Instagram, X (Twitter), Pinterest, Reddit, Vimeo et Telegram. La reconnaissance d'un lien ne garantit pas que son contenu soit accessible ou autorisé au téléchargement.

## Limites assumées

MediaX Downloader ne contourne **aucune** protection :

- pas de DRM, de contenu privé, de contenu réservé aux comptes, de vérification d'âge/de robot, de cookies ou de connexion ;
- pas de fusion vidéo + audio : sans FFmpeg sur l'appareil, seuls les formats déjà muxés ou audio seul sont proposés ; les formats séparés (par exemple 1080p YouTube avec piste audio séparée) sont ignorés ;
- pas de téléchargement de flux en direct, de playlists complètes (seul le premier élément est analysé) ni de sortie audio extraite d'une vidéo ;
- les plateformes peuvent modifier leurs protections : certaines analyses échouent avec un message clair. YouTube demandant de plus en plus de vérifications anti-robot, le moteur embarqué peut échouer sur Android ; l'application propose alors d'ouvrir le lien dans l'application ou le navigateur officiel ;
- aucun service en arrière-plan : les transferts actifs sont arrêtés quand l'application est fermée et pourront être relancés à la main ;
- pas de certificats auto-signés acceptés, pas de contournement géographique, aucun identifiant demandé.

Téléchargez uniquement des contenus que vous êtes autorisé à enregistrer, pour un usage personnel, dans le respect des droits d'auteur et des conditions d'utilisation des plateformes.

## Installation sur ordinateur (développement)

Prérequis : Python 3.11 à 3.13 (testé avec 3.13.9), Kivy 2.3.1 et KivyMD 1.2.0.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Sous Linux sans écran, utilisez `SDL_VIDEODRIVER=offscreen` pour les tests.

## Tests

```bash
SDL_VIDEODRIVER=offscreen python -m unittest discover -s tests -v
```

La suite couvre la validation des liens, les messages d'erreur, l'analyse (yt-dlp simulé), SQLite, le stockage, le gestionnaire de téléchargements (succès, erreur, annulation, reprise, concurrence, arrêt) et un scénario d'interface headless complet (navigation, thème, téléchargement simulé, bibliothèque, dialogue de stockage, erreur DRM).

Un test manuel contrôlé a aussi été réalisé avec un vrai téléchargement HTTPS via yt-dlp sur `https://www.w3schools.com/html/mov_bbb.mp4` : tâche terminée, fichier MP4 de 788 493 octets et entrée de bibliothèque créée.

### État de vérification

- 63 tests automatisés passent sur ordinateur (`unittest discover`, interface headless incluse) et dans GitHub Actions.
- Téléchargement réel contrôlé validé (voir ci-dessus).
- L'APK debug a été compilé par GitHub Actions (workflow « Tests et APK Android », run [52101533145](https://github.com/leoneljs16/mediax-downloader/actions/runs/52101533145)) et publié comme artefact `mediax-downloader-debug-apk` : `mediaxdownloader-1.0.0-arm64-v8a-debug.apk`, 31 407 059 octets, SHA-256 `a4af45669607391700e6f2fb935aeda34cca086635deb335384246bc639f4343`, signature debug v2 vérifiée.
- La compilation locale reste non validée dans cet environnement (réseau trop lent ou bloqué pour les sources externes de python-for-android) ; le workflow CI est la voie recommandée.
- Les chemins Android spécifiques (MediaStore, intents, permissions) restent à valider sur un appareil ou un émulateur réel : l'APK a été vérifié statiquement (manifeste, permissions, ABI `arm64-v8a`, signature) mais pas exécuté.

## Construire l'APK Android

### Avec GitHub Actions

Le workflow `.github/workflows/build.yml` lance les tests puis construit un APK debug (`arm64-v8a`, API 34, minSdk 24) et le publie comme artefact `mediax-downloader-debug-apk` dans l'onglet Actions. Il se déclenche sur `push` vers `main`/`master`, sur pull request et manuellement (`workflow_dispatch`). Le workflow préinstalle le SDK Android avec les build-tools stables `34.0.0` et `libltdl-dev` pour éviter les versions preview et les erreurs Autotools.

### En local avec Buildozer

Prérequis : Linux, Buildozer 1.6.0, JDK 17/21, SDK Android (API 34 et build-tools 34.0.0), NDK r28c, Autotools, CMake, environ 8 Go de RAM et ~10 Go d'espace libre. L'APK n'inclut que `arm64-v8a` pour limiter la taille et le temps de compilation.

```bash
pip install buildozer==1.6.0 cython==0.29.36
# Adapter les chemins si le SDK/NDK sont déjà installés localement.
export ANDROID_HOME="$HOME/.android-sdk"
# Buildozer utilise par défaut ~/.buildozer/android/platform/android-sdk
# et ~/.buildozer/android/platform/android-ndk-r28c.
buildozer -v android debug
```

Le résultat est écrit dans `bin/mediaxdownloader-1.0.0-arm64-v8a-debug.apk`.

### Installation sur un appareil

```bash
adb install -r bin/mediaxdownloader-1.0.0-arm64-v8a-debug.apk
```

Sur Android 10 et supérieur, l'application n'a besoin que d'Internet pour l'analyse et d'aucune permission dangereuse pour écrire dans son dossier privé ou exporter via MediaStore. Sur Android 9 et inférieur, les permissions de stockage sont demandées pour le dossier public et l'export multimédia.

## Architecture

- `main.py` : application KivyMD, cycle de vie, thème, permissions, liaison UI ↔ gestionnaire.
- `core/` : détection de liens, analyse yt-dlp (formats autorisés uniquement), erreurs traduites, modèles, stockage, accès Android/MediaStore, gestionnaire de téléchargements.
- `database/` : SQLite (réglages, téléchargements, bibliothèque, reprise).
- `screens/` : Accueil, Analyse, Téléchargements, Bibliothèque, Paramètres.
- `ui/` : palette sombre/clair, composants et helpers KivyMD.
- `assets/` : icône, logo et écran de démarrage générés par `tools/generate_assets.py`.
- `tests/` : tests unitaires et scénario UI headless.

## Sécurité et vie privée

- Aucune donnée envoyée à MediaX : les liens sont transmis directement à la plateforme via yt-dlp.
- Aucun compte, cookie, stockage de mot de passe ou publicité.
- Les suppressions vérifient que le fichier se trouve bien dans le dossier de stockage autorisé ; les copies exportées vers MediaStore sont supprimées au mieux avec le média.
- Aucun appel caché à FFmpeg, aucun déverrouillage de protection.

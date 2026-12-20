[app]
title = Карманный Товарищ
package.name = pocketfriend
package.domain = org.ded190
package.numeric_version = 1
version = 0.2.1

source.dir = .
source.include_exts = py,png,jpg,kv,json

requirements = python3,kivy,pyjnius

orientation = portrait
fullscreen = 0

android.permissions = INTERNET, RECORD_AUDIO, CAMERA, POST_NOTIFICATIONS
android.api = 33
android.minapi = 21
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True

# фикс совместимости: свежий python-for-android (проверен на дневнике)
p4a.branch = develop
p4a.commit = 9562d1b4f306d0af1e76991c711114010dea4152

# иконка (можно добавить позже): presplash и icon загружаются из корня
# icon.filename = %(source.dir)s/icon.png
# presplash.filename = %(source.dir)s/presplash.png

[buildozer]
log_level = 2
warn_on_root = 1

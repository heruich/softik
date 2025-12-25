[app]

# Название приложения
title = GPS Tracker ESP32
package.name = gpstracker
package.domain = com.esp32

# Версия
version = 1.0
source.dir = .

# Исходные файлы
source.include_exts = py,png,jpg,kv,atlas,ttf,json

# Требования
requirements = python3,kivy==2.1.0,pyjnius,kivy_garden.mapview,android,chardet,requests

# Разрешения Android
android.permissions = INTERNET,ACCESS_FINE_LOCATION,ACCESS_COARSE_LOCATION,BLUETOOTH,BLUETOOTH_ADMIN,BLUETOOTH_CONNECT

# Особенности
android.features = android.hardware.bluetooth,android.hardware.location.gps

# API
android.api = 31
android.minapi = 21
android.sdk = 24
android.ndk = 23b
android.ndk_api = 21

# Ориентация
orientation = portrait

# Иконки
icon.filename = assets/icon.png
presplash.filename = assets/presplash.png

# Жесты
fullscreen = 0

[buildozer]

# Логирование
log_level = 2
warn_on_root = 1
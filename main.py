import os

os.environ['KIVY_NO_ARGS'] = '1'

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.utils import get_color_from_hex as hex_color
from datetime import datetime
import threading
import json
import sys
import re

# Проверяем, на Android ли мы
IS_ANDROID = False
if sys.platform == 'android' or 'ANDROID_ARGUMENT' in os.environ:
    IS_ANDROID = True

    try:
        from android.permissions import request_permissions, Permission
        from jnius import autoclass

        # Android Bluetooth классы
        BluetoothAdapter = autoclass('android.bluetooth.BluetoothAdapter')
        BluetoothDevice = autoclass('android.bluetooth.BluetoothDevice')
        BluetoothSocket = autoclass('android.bluetooth.BluetoothSocket')
        UUID = autoclass('java.util.UUID')
        BluetoothManager = autoclass('android.bluetooth.BluetoothManager')
        Context = autoclass('android.content.Context')

        print("Android библиотеки загружены")
    except Exception as e:
        print(f"Ошибка загрузки Android библиотек: {e}")
else:
    print("Запуск на ПК - режим тестирования")

# Для карты
try:
    from kivy_garden.mapview import MapView, MapMarker, MapSource

    HAS_MAPVIEW = True
    print("MapView доступен")
except Exception as e:
    HAS_MAPVIEW = False
    print(f"MapView не доступен: {e}")


class BluetoothGPSApp(App):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.connected = False
        self.socket = None
        self.bluetooth_thread = None
        self.current_mac = ""

        # Данные GPS
        self.latitude = 55.7558
        self.longitude = 37.6173
        self.speed = 0
        self.satellites = 0

        # История подключений
        self.saved_devices = {}
        self.log_messages = []

    def build(self):
        # Главный layout
        self.main_layout = BoxLayout(orientation='vertical', spacing=5, padding=10)

        # Фон приложения
        with self.main_layout.canvas.before:
            Color(0.95, 0.95, 0.95, 1)  # Светло-серый фон
            self.rect = Rectangle(size=self.main_layout.size,
                                  pos=self.main_layout.pos)
        self.main_layout.bind(size=self._update_rect, pos=self._update_rect)

        # Заголовок
        title_box = BoxLayout(size_hint_y=0.1)
        title = Label(
            text="📡 GPS Трекер ESP32",
            font_size='24sp',
            bold=True,
            color=(0.1, 0.3, 0.6, 1)
        )
        title_box.add_widget(title)

        # Панель статуса
        self.status_box = BoxLayout(size_hint_y=0.08, spacing=10)
        self.status_icon = Label(text="🔴", font_size='20sp')
        self.status_text = Label(
            text="Отключено",
            font_size='16sp',
            halign='left',
            color=(0.5, 0, 0, 1)
        )
        self.status_text.bind(size=self.status_text.setter('text_size'))

        self.status_box.add_widget(self.status_icon)
        self.status_box.add_widget(self.status_text)

        # Поле для MAC-адреса
        self.mac_box = BoxLayout(size_hint_y=0.08, spacing=10)
        mac_label = Label(text="MAC ESP32:", size_hint_x=0.3, font_size='14sp')
        self.mac_input = TextInput(
            text="A4:CF:12:6B:9A:1C",  # Пример MAC, замените на свой
            multiline=False,
            font_size='14sp',
            hint_text="Введите MAC адрес",
            size_hint_x=0.7
        )

        self.mac_box.add_widget(mac_label)
        self.mac_box.add_widget(self.mac_input)

        # Кнопки управления
        self.button_box = BoxLayout(size_hint_y=0.12, spacing=10)

        self.connect_btn = Button(
            text="🔗 ПОДКЛЮЧИТЬ",
            background_color=(0.2, 0.7, 0.2, 1),
            font_size='16sp',
            bold=True
        )

        self.test_btn = Button(
            text="🎯 ТЕСТ GPS",
            background_color=(0.3, 0.5, 0.8, 1),
            font_size='16sp'
        )

        self.settings_btn = Button(
            text="⚙️ НАСТРОЙКИ",
            background_color=(0.8, 0.6, 0.2, 1),
            font_size='16sp'
        )

        self.connect_btn.bind(on_press=self.toggle_connection)
        self.test_btn.bind(on_press=self.start_test_mode)
        self.settings_btn.bind(on_press=self.show_settings)

        self.button_box.add_widget(self.connect_btn)
        self.button_box.add_widget(self.test_btn)
        self.button_box.add_widget(self.settings_btn)

        # Панель координат
        self.coords_box = BoxLayout(size_hint_y=0.15, orientation='vertical')
        coords_title = Label(
            text="Координаты GPS:",
            font_size='16sp',
            bold=True,
            color=(0.1, 0.1, 0.1, 1),
            size_hint_y=0.3
        )

        self.coords_display = Label(
            text="Широта: ---\nДолгота: ---\nСкорость: ---\nСпутники: ---",
            font_size='14sp',
            halign='left',
            valign='top',
            color=(0, 0, 0, 1)
        )
        self.coords_display.bind(size=self.coords_display.setter('text_size'))

        self.coords_box.add_widget(coords_title)
        self.coords_box.add_widget(self.coords_display)

        # Карта или заглушка
        if HAS_MAPVIEW:
            self.map_container = BoxLayout(size_hint_y=0.4)
            self.mapview = MapView(
                zoom=12,
                lat=self.latitude,
                lon=self.longitude,
                size_hint=(1, 1)
            )
            self.marker = MapMarker(lat=self.latitude, lon=self.longitude)
            self.mapview.add_marker(self.marker)
            self.map_container.add_widget(self.mapview)
        else:
            self.map_container = BoxLayout(size_hint_y=0.4)
            map_placeholder = Label(
                text="🗺️ Карта недоступна\n\nУстановите:\npip install kivy_garden.mapview",
                font_size='16sp',
                color=(0.5, 0.5, 0.5, 1),
                halign='center',
                valign='middle'
            )
            map_placeholder.bind(size=map_placeholder.setter('text_size'))
            self.map_container.add_widget(map_placeholder)

        # Журнал событий
        log_title = Label(
            text="Журнал:",
            font_size='14sp',
            bold=True,
            size_hint_y=0.05
        )

        self.log_scroll = ScrollView(size_hint_y=0.15)
        self.log_layout = GridLayout(cols=1, spacing=2, size_hint_y=None)
        self.log_layout.bind(minimum_height=self.log_layout.setter('height'))

        self.log_scroll.add_widget(self.log_layout)

        # Собираем все вместе
        self.main_layout.add_widget(title_box)
        self.main_layout.add_widget(self.status_box)
        self.main_layout.add_widget(self.mac_box)
        self.main_layout.add_widget(self.button_box)
        self.main_layout.add_widget(self.coords_box)
        self.main_layout.add_widget(self.map_container)
        self.main_layout.add_widget(log_title)
        self.main_layout.add_widget(self.log_scroll)

        # Запрашиваем разрешения на Android
        if IS_ANDROID:
            Clock.schedule_once(self.request_android_permissions)

        # Тестовые данные для отладки
        Clock.schedule_once(lambda dt: self.add_log_message("Приложение запущено"))

        return self.main_layout

    def _update_rect(self, instance, value):
        self.rect.pos = instance.pos
        self.rect.size = instance.size

    def request_android_permissions(self, dt):
        """Запрос разрешений на Android"""
        if IS_ANDROID:
            try:
                from android.permissions import request_permissions, Permission
                permissions = [
                    Permission.BLUETOOTH,
                    Permission.BLUETOOTH_ADMIN,
                    Permission.BLUETOOTH_CONNECT,
                    Permission.ACCESS_FINE_LOCATION,
                    Permission.ACCESS_COARSE_LOCATION
                ]
                request_permissions(permissions)
                self.add_log_message("Запрошены разрешения")
            except Exception as e:
                self.add_log_message(f"Ошибка запроса разрешений: {e}")

    def toggle_connection(self, instance):
        """Включение/выключение Bluetooth соединения"""
        if self.connected:
            self.disconnect_device()
        else:
            self.current_mac = self.mac_input.text.strip()
            if not self.validate_mac(self.current_mac):
                self.add_log_message("Неверный MAC адрес!")
                self.update_status("Ошибка MAC", "🔴")
                return

            self.connect_to_device()

    def validate_mac(self, mac):
        """Проверка формата MAC адреса"""
        pattern = r'^([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})$'
        return re.match(pattern, mac) is not None

    def connect_to_device(self):
        """Подключение к ESP32"""
        if not IS_ANDROID:
            # Режим тестирования на ПК
            self.simulate_connection()
            return

        self.update_status("Подключение...", "🟡")
        self.add_log_message(f"Подключение к {self.current_mac}")

        # Запуск в отдельном потоке
        self.bluetooth_thread = threading.Thread(target=self.bluetooth_connection_thread)
        self.bluetooth_thread.daemon = True
        self.bluetooth_thread.start()

    def bluetooth_connection_thread(self):
        """Поток для Bluetooth соединения"""
        try:
            # Получаем Bluetooth адаптер
            activity = autoclass('org.kivy.android.PythonActivity').mActivity
            bluetooth_manager = activity.getSystemService(Context.BLUETOOTH_SERVICE)
            adapter = bluetooth_manager.getAdapter()

            if adapter is None:
                Clock.schedule_once(lambda dt: self.add_log_message("Bluetooth не поддерживается"))
                return

            if not adapter.isEnabled():
                Clock.schedule_once(lambda dt: self.add_log_message("Включите Bluetooth"))
                return

            # Получаем устройство по MAC
            device = adapter.getRemoteDevice(self.current_mac)

            if device is None:
                Clock.schedule_once(lambda dt: self.add_log_message("Устройство не найдено"))
                return

            # Создаем SPP соединение (UUID для Serial Port)
            uuid = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")
            self.socket = device.createRfcommSocketToServiceRecord(uuid)

            # Подключаемся
            self.socket.connect()

            # Обновляем статус
            self.connected = True
            Clock.schedule_once(lambda dt: self.update_status("Подключено", "🟢"))
            Clock.schedule_once(lambda dt: self.update_connect_button("🔗 ОТКЛЮЧИТЬ", (0.8, 0.2, 0.2, 1)))

            Clock.schedule_once(lambda dt: self.add_log_message("Успешно подключено!"))

            # Чтение данных
            self.read_data_thread()

        except Exception as e:
            error_msg = str(e)
            Clock.schedule_once(lambda dt: self.add_log_message(f"Ошибка: {error_msg}"))
            Clock.schedule_once(lambda dt: self.update_status("Ошибка", "🔴"))

    def update_connect_button(self, text, color):
        """Обновление кнопки подключения"""
        self.connect_btn.text = text
        self.connect_btn.background_color = color

    def read_data_thread(self):
        """Чтение данных из Bluetooth"""
        try:
            input_stream = self.socket.getInputStream()
            buffer = []

            while self.connected:
                try:
                    data = input_stream.read()
                    if data != -1:
                        if data == 10:  # Новая строка
                            message = ''.join([chr(c) for c in buffer])
                            Clock.schedule_once(lambda dt: self.process_incoming_data(message))
                            buffer = []
                        else:
                            buffer.append(data)
                except Exception as e:
                    break

        except Exception as e:
            self.add_log_message(f"Ошибка чтения: {e}")

    def process_incoming_data(self, data):
        """Обработка входящих GPS данных"""
        try:
            data = data.strip()
            if len(data) > 50:
                log_msg = f"Получено: {data[:50]}..."
            else:
                log_msg = f"Получено: {data}"

            self.add_log_message(log_msg)

            # Пробуем парсить как JSON
            if data.startswith('{'):
                try:
                    gps_data = json.loads(data)
                    self.latitude = float(gps_data.get('lat', self.latitude))
                    self.longitude = float(gps_data.get('lng', self.longitude))
                    self.speed = gps_data.get('speed', 0)
                    self.satellites = gps_data.get('satellites', 0)
                except:
                    pass

            # Или как CSV: lat,lng,speed,satellites
            elif ',' in data:
                parts = data.split(',')
                if len(parts) >= 2:
                    try:
                        self.latitude = float(parts[0])
                        self.longitude = float(parts[1])
                        if len(parts) >= 3:
                            self.speed = float(parts[2])
                        if len(parts) >= 4:
                            self.satellites = int(parts[3])
                    except:
                        pass

            # Обновляем интерфейс
            Clock.schedule_once(lambda dt: self.update_coords_display())
            if HAS_MAPVIEW:
                Clock.schedule_once(lambda dt: self.update_map_position())

        except Exception as e:
            self.add_log_message(f"Ошибка обработки: {e}")

    def update_coords_display(self):
        """Обновление отображения координат"""
        text = (f"Широта: {self.latitude:.6f}\n"
                f"Долгота: {self.longitude:.6f}\n"
                f"Скорость: {self.speed:.1f} км/ч\n"
                f"Спутники: {self.satellites}")

        self.coords_display.text = text

    def update_map_position(self):
        """Обновление позиции на карте"""
        if HAS_MAPVIEW:
            self.marker.lat = self.latitude
            self.marker.lon = self.longitude
            self.mapview.center_on(self.latitude, self.longitude)

    def disconnect_device(self):
        """Отключение от устройства"""
        if self.socket:
            try:
                self.socket.close()
            except:
                pass

        self.connected = False
        Clock.schedule_once(lambda dt: self.update_connect_button("🔗 ПОДКЛЮЧИТЬ", (0.2, 0.7, 0.2, 1)))
        self.update_status("Отключено", "🔴")
        self.add_log_message("Отключено от устройства")

    def simulate_connection(self):
        """Симуляция подключения для тестирования на ПК"""
        self.add_log_message("ТЕСТОВЫЙ РЕЖИМ - данные симулируются")
        self.update_status("Тестовый режим", "🟡")

        self.connected = True
        self.update_connect_button("🔗 ОТКЛЮЧИТЬ", (0.8, 0.2, 0.2, 1))

        # Симуляция GPS данных
        def simulate_gps(dt):
            if self.connected:
                import random
                self.latitude = 55.7558 + random.uniform(-0.01, 0.01)
                self.longitude = 37.6173 + random.uniform(-0.01, 0.01)
                self.speed = random.uniform(0, 60)
                self.satellites = random.randint(4, 12)

                self.update_coords_display()
                if HAS_MAPVIEW:
                    self.update_map_position()

                # Планируем следующее обновление
                Clock.schedule_once(simulate_gps, 2)

        Clock.schedule_once(simulate_gps, 1)

    def start_test_mode(self, instance):
        """Запуск тестового режима"""
        if not self.connected:
            self.simulate_connection()
        else:
            self.add_log_message("Тестовые данные отправляются...")

    def show_settings(self, instance):
        """Показ настроек"""
        self.add_log_message("Открыты настройки")
        # Здесь можно добавить окно настроек

    def update_status(self, text, icon="⚪"):
        """Обновление статуса"""
        self.status_icon.text = icon
        self.status_text.text = text

    def add_log_message(self, message):
        """Добавление сообщения в журнал"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_messages.append(f"[{timestamp}] {message}")

        # Ограничиваем количество сообщений
        if len(self.log_messages) > 50:
            self.log_messages.pop(0)

        # Обновляем виджет журнала
        self.log_layout.clear_widgets()
        for msg in self.log_messages[-20:]:  # Показываем последние 20 сообщений
            log_label = Label(
                text=msg,
                font_size='12sp',
                color=(0.3, 0.3, 0.3, 1),
                size_hint_y=None,
                height=25,
                halign='left',
                text_size=(self.log_scroll.width - 20, None)
            )
            self.log_layout.add_widget(log_label)

        # Прокрутка вниз
        Clock.schedule_once(lambda dt: setattr(self.log_scroll, 'scroll_y', 0))


if __name__ == '__main__':
    BluetoothGPSApp().run()
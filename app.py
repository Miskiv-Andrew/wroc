# app.py

import sys
from PySide6.QtWidgets import QApplication, QComboBox, QWidget, QGridLayout, QVBoxLayout, QPushButton, QLabel, QSizePolicy, QSpacerItem, QDialog, QLineEdit, QMessageBox, QHBoxLayout, QSpinBox, QDoubleSpinBox, QMenu, QCheckBox, QTableWidget, QTableWidgetItem, QHeaderView
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile, QThread, QMetaObject, QTimer , Qt, QObject, Signal, QDateTime, QProcess
from devices.device_manager import (DeviceManager, DB_PAED_MAX_ACCURACY_PERCENT)
from PySide6.QtGui import QAction, QPixmap, QActionGroup, QIcon
from PySide6.QtNetwork import QHostAddress
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import (FigureCanvasQTAgg as FigureCanvas,NavigationToolbar2QT as NavigationToolbar)
from matplotlib.figure import Figure
import matplotlib.dates as mdates
import json, numpy as np
import os, math, time, subprocess
import logging
import traceback
from logging.handlers import RotatingFileHandler
from datetime import datetime
from translations import TRANSLATIONS
from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QRegularExpressionValidator

from database.db_manager import DatabaseManager
from dialogs.device_replace_dialog import DeviceReplaceDialog
import json
from plot_tools import PlotInteractor, make_toolbar
from modbus_bridge_client import ModBusBridgeClient


def get_app_dir():
    """Папка програми: поруч з exe в збірці, поруч з app.py при запуску з Python."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

# ============================================================
# ДІАЛОГ ВВОДУ ПАРОЛЯ
# ============================================================
class PasswordDialog(QDialog):
    """
    Діалогове вікно для введення пароля перед запуском програми.
    Паролі зберігаються безпосередньо в коді.
    """
    def __init__(self, parent=None):
        super().__init__(parent)

        self.language = self._load_language()

        # Заголовок і розмір вікна
        self.setWindowTitle(self.tr("password_window_title"))
        self.setFixedSize(350, 150)

        # ------------------------------------------------------------
        # Список дозволених паролів (можна розширювати)
        # ------------------------------------------------------------
        self.valid_passwords = ["qwerty"]  # тут зберігаються паролі

        # ------------------------------------------------------------
        # Створюємо елементи інтерфейсу
        # ------------------------------------------------------------
        layout = QVBoxLayout(self)

        # Текст-підказка
        label = QLabel(self.tr("password_title"))
        layout.addWidget(label)

        # Поле для введення пароля (символи приховані)
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        layout.addWidget(self.password_input)

        # Рядок з кнопками OK / Скасувати
        button_layout = QHBoxLayout()
        self.ok_button = QPushButton("OK")
        self.cancel_button = QPushButton(self.tr("cancel_action"))

        button_layout.addWidget(self.ok_button)
        button_layout.addWidget(self.cancel_button)
        layout.addLayout(button_layout)

        # ------------------------------------------------------------
        # Підключаємо сигнали кнопок
        # ------------------------------------------------------------
        self.ok_button.clicked.connect(self.check_password)
        self.cancel_button.clicked.connect(self.reject)  # закриває діалог з кодом відмови

        # Якщо користувач натискає Enter у полі введення — це те саме, що натиснути OK
        self.password_input.returnPressed.connect(self.check_password)
    
    @staticmethod
    def _load_language():
        """Читає мову інтерфейсу з config/settings.json."""
        # settings_path = os.path.join(
        #     os.path.dirname(os.path.abspath(__file__)),
        #     "config",
        #     "settings.json"
        # )
        settings_path = os.path.join(get_app_dir(), "config", "settings.json")
        try:
            with open(settings_path, "r", encoding="utf-8") as file:
                language = json.load(file).get("language", "pl")
        except (OSError, json.JSONDecodeError, AttributeError):
            language = "pl"

        return language if language in TRANSLATIONS else "pl"

    def tr(self, key):
        return TRANSLATIONS[self.language].get(key, key)

    def check_password(self):
        """
        Перевіряє введений пароль.
        Якщо пароль правильний — закриває діалог з кодом успіху (accept).
        Якщо неправильний — показує помилку та очищує поле.
        """
        password = self.password_input.text()

        if password in self.valid_passwords:
            self.accept()  # пароль правильний — закриваємо діалог із успіхом
        else:
            # Показуємо повідомлення про помилку
            QMessageBox.critical(
                self,
                self.tr("password_error_title"),
                self.tr("password_error_text")
            )
            self.password_input.clear()  # очищаємо поле
            self.password_input.setFocus()  # ставимо курсор у поле


class SpectrumWidget(QWidget):
    def __init__(self, parent_app=None):
        super().__init__()
        self.parent_app = parent_app
        self.figure = Figure()
        self.canvas = FigureCanvas(self.figure)

        layout = QVBoxLayout(self)
        #layout.addWidget(self.canvas)
        # self.toolbar = make_toolbar(self.canvas, self)
        # layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas)


        self.ax = self.figure.add_subplot(111)
        self.data = []  # хранение текущих данных

        self.interactor = PlotInteractor(
            self.canvas, self.ax, toolbar=None,
            on_reset=self.plot, keep_view_on_replot=True,
        )

        # # Hover annotation
        # self.annotation = self.ax.annotate(
        #     "",
        #     xy=(0, 0),
        #     xytext=(10, 10),
        #     textcoords="offset points",
        #     bbox=dict(boxstyle="round,pad=0.3", fc="yellow", alpha=0.8),
        #     fontsize=9,
        #     visible=False
        # )

        # # Обработчик движения мыши
        # self.canvas.mpl_connect(
        #     "motion_notify_event",
        #     self.on_hover
        # )


    def tr(self, key):
            if self.parent_app is not None:
                return self.parent_app.tr(key)
            return TRANSLATIONS["uk"].get(key, key)

    def update_data(self, data):
        """Обновляет данные и перерисовывает график"""
        self.data = data
        self.plot()
    
    def plot(self):
        self.interactor.begin_replot()
        self.ax.clear()

        # # Reuse annotation after clearing axes
        # self.annotation = self.ax.annotate(
        #     "",
        #     xy=(0, 0),
        #     xytext=(10, 10),
        #     textcoords="offset points",
        #     bbox=dict(boxstyle="round,pad=0.3", fc="yellow", alpha=0.8),
        #     fontsize=9,
        #     visible=False
        # )

        if self.data and len(self.data) > 0:
            major_ticks = np.arange(0, len(self.data), 50)
            minor_ticks = np.arange(0, len(self.data), 10)
            # Отрисовка спектра (гистограмма или линейный график)
            self.ax.plot(self.data, linewidth=0.5)
            
            self.ax.grid(visible=True, linestyle='--', color='gray', linewidth=0.5)
            self.ax.axvline(x=50, color='orange', linewidth=0.5, label='Tc99')
            self.ax.axvline(x=77, color='red', linewidth=0.5, label='Lu177')
            self.ax.axvline(x=130, color='blue', linewidth=0.5, label='I131')
            self.ax.axvline(x=182, color='green', linewidth=0.5, label='F18')
            self.ax.set_xticks(major_ticks)
            self.ax.set_xticks(minor_ticks, minor=True)
            self.ax.set_ylim(bottom=0)
            self.ax.set_xlim(left=0)
            self.ax.legend(loc='upper right', fontsize='small')
            
            data = list(self.data)
            self.interactor.add_series(
                range(len(data)), data,
                lambda i: f"{self.tr('plot_channel')} {i}\n{self.tr('plot_counts')}: {data[i]:.0f}",
            )
            #self.ax.set_xlabel("Канал")
            #self.ax.set_ylabel("Кількість імпульсів")
        else:
            self.ax.text(0.5, 0.5, self.tr("no_data"), transform=self.ax.transAxes, ha='center')
        self.interactor.end_replot()
        self.canvas.draw()

    # def on_hover(self, event):
    #     if event.inaxes != self.ax or not self.data:
    #         if self.annotation.get_visible():
    #             self.annotation.set_visible(False)
    #             self.canvas.draw_idle()
    #         return

    #     # Получаем ближайший индекс X
    #     x = int(round(event.xdata))

    #     if x < 0 or x >= len(self.data):
    #         return

    #     y = self.data[x]

    #     self.annotation.xy = (x, y)
    #     self.annotation.set_text(f"{self.tr("spectre_channel")}: {x}\n{self.tr("spectre_impulses")}: {y}")
    #     self.annotation.set_visible(True)

    #     self.canvas.draw_idle()

class DeviceCardBarrel(QWidget):
    """
        Клас детектору у контейнері
    """  
    def __init__(self, parent_app=None):

        super().__init__()
        self.parent_app = parent_app
        #self.repeat_counter = 300

        loader = QUiLoader()
        ui_file = QFile("_UI/dashboardbarrel.ui")
        ui_file.open(QFile.ReadOnly)

        self.ui = loader.load(ui_file)
        ui_file.close()

        if self.ui is None:
            raise RuntimeError("Не удалось загрузить dashboardbarrel.ui")

        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(5, 5, 5, 5)
        self.layout().addWidget(self.ui)
        self.add_spectrum()
        self.set_barrel_icon()
        self.set_dose_icon()
        self.set_temp_icon()
        self.set_activity_icon()
        self.set_spectrum_ui_enabled(False)

        # Инициализация спектральных данных
        self.spectrum_buffer = [0] * 1023   # массив для накопления спектра (1024 канала)
        self.spectrum_counter = 0           # счётчик полученных спектров (0..600)
        
        # История активности
        self.activity_history = []

        self.concentration_history = {}
        self.setup_concentration_plot()

        # # Подключение кнопки построения гистограммы
        # btn_hist = self.ui.findChild(QPushButton, "makeHist")
        # if btn_hist:
        #     btn_hist.clicked.connect(self.plot_activity_histogram)

        self.last_temperature = 0.0
        self.temperature_valid = False

        # Для хранения последних значений
        self.last_paed = 0.0
        self.last_paed_from_spectrum = 0.0
        self.db_paed_from_spectrum = None
        self.last_low_status = 1   # по умолчанию отказ
        self.last_high_status = 1  # по умолчанию отказ
        self.last_valid = 0        # по умолчанию невалидный
        self.is_full = False  

        # # ------------------------------------------------------------
        # # НОВЫЙ АТРИБУТ: активен ли режим накопления спектра
        # # ------------------------------------------------------------
        # self.spectrum_active = False

                # ------------------------------------------------------------
        # ДИАГНОСТИЧЕСКОЕ ВРЕМЯ, ПОЛУЧЕННОЕ ОТ ПРИБОРА
        # ------------------------------------------------------------
        #
        # Эти значения сохраняются только для диагностики.
        #
        # Они НЕ определяют длительность полного спектрального цикла
        # и НЕ используются как расчётное время T.
        #
        # Управляющее и расчётное время цикла измеряется компьютером
        # через time.monotonic().
        self.last_acquisition_time = 0.0
        self.total_acquisition_time = 0.0

        # ------------------------------------------------------------
        # МОНОТОННОЕ ВРЕМЯ НАЧАЛА ПОЛНОГО СПЕКТРАЛЬНОГО ЦИКЛА
        # ------------------------------------------------------------
        #
        # Значение устанавливается только после получения успешного
        # ответа StartSpectre.
        #
        # None означает, что подтверждённый спектральный цикл
        # в данный момент не запущен.
        self.spectrum_start_monotonic = None

        self.spectrum_session_started_at = None
        self.spectrum_session_start_monotonic = None
        self.spectrum_timer_frozen = False
        # ------------------------------------------------------------
        # ФАКТИЧЕСКАЯ ДЛИТЕЛЬНОСТЬ ЗАВЕРШЁННОГО ЦИКЛА
        # ------------------------------------------------------------
        #
        # Сюда перед calculate_activity() записывается фактическое
        # время от успешного StartSpectre до последнего GetSpectre.
        #
        # Именно это значение используется алгоритмом как T.
        self.spectrum_elapsed_time = 0.0

        # История алгоритма Tc.
        #
        # Она сохраняется между последовательными спектральными
        # циклами одной и той же заполненной цистерны.
        self.algorithm_history = {}

        # ------------------------------------------------------------
        # Активен ли локальный спектральный цикл
        # ------------------------------------------------------------
        self.spectrum_active = False

        self.spectrum_started_label = self.ui.findChild(QLabel, "spectrumStartedDate")
        self.spectrum_ongoing_label = self.ui.findChild(QLabel, "spectrumOngoingTime")

        self.spectrum_display_timer = QTimer(self)
        self.spectrum_display_timer.setInterval(1000)
        self.spectrum_display_timer.timeout.connect(self.update_spectrum_ongoing_time)
    
    def tr(self, key):
        if self.parent_app is not None:
            return self.parent_app.tr(key)
        return TRANSLATIONS["uk"].get(key, key)

    def start_spectrum_display(self):
        cycle_started_at = time.monotonic()
        self.spectrum_start_monotonic = cycle_started_at
        self.spectrum_elapsed_time = 0.0

        if self.spectrum_session_start_monotonic is None:
            self.spectrum_session_start_monotonic = cycle_started_at

        if self.spectrum_session_started_at is None:
            self.spectrum_session_started_at = QDateTime.currentDateTime()
            if self.spectrum_started_label:
                self.spectrum_started_label.setText(
                    self.spectrum_session_started_at.toString(
                        "dd-MM-yyyy, HH:mm:ss"
                    )
                )

        self.update_spectrum_ongoing_time()
        self.spectrum_display_timer.start()

    def update_spectrum_ongoing_time(self):
        if self.spectrum_session_start_monotonic is None:
            return

        if self.spectrum_timer_frozen:
            return

        elapsed_seconds = max(
            0,
            int(time.monotonic() - self.spectrum_session_start_monotonic)
        )
        days, remainder = divmod(elapsed_seconds, 86400)
        hours, remainder = divmod(elapsed_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)

        if self.spectrum_ongoing_label:
            self.spectrum_ongoing_label.setText(
                f"{days:02d}:{hours:02d}:{minutes:02d}:{seconds:02d}"
            )
    
    def freeze_spectrum_timer(self):
        self.update_spectrum_ongoing_time()
        self.spectrum_timer_frozen = True

    def unfreeze_spectrum_timer(self):
        self.spectrum_timer_frozen = False
        self.update_spectrum_ongoing_time()

    def clear_history(self):
        """
        Очищує історію динаміки розпаду для групи A та резервної цистерни.
        Викликається при заповненні або спорожненні цистерни.
        """
        # Якщо у картки є атрибут для зберігання історії
        if hasattr(self, 'algorithm_history'):
            self.algorithm_history = {}
        # Якщо історія зберігається в окремому словнику (наприклад, як атрибут self.history)
        # можна додати додаткові очищення за потреби.
        # Наприклад, якщо використовується self.history для групи A або reserve:
        if hasattr(self, 'history'):
            self.history = None

    
    def set_serial(self, serial):
        label = self.ui.findChild(QLabel, "serialValue")
        if label:
            label.setText(f"{serial}")
    
    def set_position(self, position):
        label = self.ui.findChild(QLabel, "positionValue")
        if label:
            label.setText(f"{position}")

    def set_group(self, group):
        """
            Встановлюємо групу в GUI(A, B чи РЕЗЕРВ)
        """
        self.current_group = group
        group_keys = {
        "A": "group_A",
        "B": "group_B",
        "reserve": "group_R",
        }
        group_label = self.ui.findChild(QLabel, "groupLabel")
        if group_label:
            group_label.setText(self.tr(group_keys.get(group, "group_unknown")))
        frame = self.ui.findChild(QWidget, "deviceCard")

        # group_names = {
        #     "A": "Група A",
        #     "B": "Група B",
        #     "reserve": "РЕЗЕРВ"
        # }

        group_colors = {
            "A": "#4CAF50",
            "B": "#2196F3",
            "reserve": "#FF9800"
        }

        # if group_label:
        #     group_label.setText(
        #         group_names.get(group, "Група невідома")
        #     )

        if frame:
            color = group_colors.get(group, "#808080")
            frame.setStyleSheet(
                f"""
                #deviceCard {{
                    border: 2px solid {color};
                    border-radius: 8px;
                    background-color: rgb(248, 248, 249);
                }}
                """
            )
    
    def set_barrel_image(self, full: bool):
        self.is_full = full
        label = self.ui.findChild(QLabel, "barrelLabel")
        label1 = self.ui.findChild(QLabel, "barrelFullness")
        if not label:
                return

        image_name = "barrelfull.svg" if full else "barrelempty.svg"
        #text = "Заповнена" if full else "Незаповнена"
        path = os.path.abspath(os.path.join("_UI", image_name))
        #label.setPixmap(QPixmap(path))
        pixmap = QPixmap(path)

        scaled_pixmap = pixmap.scaledToWidth(80, Qt.SmoothTransformation)
        label.setPixmap(scaled_pixmap)  
        #label1.setText(f"{text}")
        if label1:
            key = "barrel_full" if full else "barrel_empty"
            label1.setText(self.tr(key))
        self.is_full = full
        self.set_spectrum_ui_enabled(full)

    def set_ready_to_drain(self, ready_to_drain):
        """
            Метод готовність до скиду(результат з calculate_activity)
        """
        label = self.ui.findChild(QLabel, "readyValue")

        if label is None:
            return

        if ready_to_drain == 1:
            label.setText("Готовий")
            label.setStyleSheet(
                "color: green; font: 600 11pt 'Segoe UI';"
            )
        else:
            label.setText("Не готовий")
            label.setStyleSheet(
                "color: red; font: 600 11pt 'Segoe UI';"
            )

    def reset_activity_display(self):
        """
            Після спорожнення цистерни, виставляємо "Готовність до скиду -> Не готовий", та очищуємо таблицю ізотопів та графік активності
        """
        self.set_ready_to_drain(0)

        table = self.ui.findChild(QTableWidget, "isotopesWidget")
        if table is not None:
            table.clearContents()
            table.setRowCount(0)

        self.concentration_history.clear()
        self.concentration_selector.clear()
        self.plot_concentration_history()
    
    def set_barrel_icon(self):
        """Set the barrel detector icon"""
        label = self.ui.findChild(QLabel, "detectorIcon")
        path = os.path.abspath(os.path.join("_UI", "icons", "barrel_icon.png"))
        pixmap = QPixmap(path)
        if label:
            label.setPixmap(pixmap)
    
    def set_dose_icon(self):
        """Set the radiation dose icon"""
        label = self.ui.findChild(QLabel, "iconDose")
        path = os.path.abspath(os.path.join("_UI", "icons", "dose_rate_icon.png"))
        pixmap = QPixmap(path)
        if label:
            label.setPixmap(pixmap)
    
    def set_temp_icon(self):
        """Set the temperature icon"""
        label = self.ui.findChild(QLabel, "iconTemp")
        path = os.path.abspath(os.path.join("_UI", "icons", "temperature_icon.png"))
        pixmap = QPixmap(path)
        if label:
            label.setPixmap(pixmap)

    def set_activity_icon(self):
        """Set the activity icon"""
        label = self.ui.findChild(QLabel, "iconActivity")
        path = os.path.abspath(os.path.join("_UI", "icons", "activity_icon.png"))
        pixmap = QPixmap(path)
        if label:
            label.setPixmap(pixmap)
    
    def set_dose_value(self, dose, acc):
        labelDose = self.ui.findChild(QLabel, "doseValue")
        labelAcc = self.ui.findChild(QLabel, "accValue")
        if labelDose:
            labelDose.setText(f"{dose:.2f}")
            self.last_paed = dose
        if labelAcc:
            labelAcc.setText(f"± {acc} %")
    
    def set_temp_value(self, value):
        label = self.ui.findChild(QLabel, "tempValue")
        if label:
            label.setText(f"{value}")
            # Сохраняем числовое значение
            try:
                self.last_temperature = float(value.split()[0])
            except:
                pass
    
    # def set_spectrum_ui_enabled(self, enabled: bool):
    #     if not hasattr(self, 'selector_graph') or self.selector_graph is None:
    #         self.selector_graph = self.ui.findChild(QWidget, "selectorGraph")
    #     if not hasattr(self, 'spectrum_widget') or self.spectrum_widget is None:
    #         self.spectrum_widget = self.ui.findChild(QWidget, "spectrumWidget")
    #     if self.selector_graph:
    #         self.selector_graph.setEnabled(enabled)
    #     if self.spectrum_widget:
    #         self.spectrum_widget.setVisible(enabled)

    def set_spectrum_ui_enabled(self, enabled: bool):
        """
        Вмикає/вимикає вкладку «Спектр».

        spectrumWidget — це сторінка QTabWidget, тому її НЕ можна
        показувати/ховати через setVisible(): це накладає сторінку
        спектра поверх активної вкладки. Доступністю вкладки керує
        сам QTabWidget.
        """
        tab_widget = self.ui.tabWidget
        spectrum_page = self.ui.findChild(QWidget, "spectrumWidget")

        if tab_widget is None or spectrum_page is None:
            return

        index = tab_widget.indexOf(spectrum_page)
        if index < 0:
            return

        tab_widget.setTabEnabled(index, enabled)

        # Якщо вкладку спектра вимкнули, а вона була відкрита —
        # перемикаємося на вкладку активності
        if not enabled and tab_widget.currentIndex() == index:
            tab_widget.setCurrentIndex(0)
        
    def add_spectrum(self):
        self.spectrum = SpectrumWidget()

        spectrum_widget = self.ui.findChild(
            QWidget,
            "spectrumWidget"
        )

        if spectrum_widget is None:
            raise RuntimeError("spectrumWidget не знайдено в dashboardbarrel.ui")

        layout = spectrum_widget.layout()

        if layout is None:
            layout = QVBoxLayout(spectrum_widget)

        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.spectrum)   


    def set_detector_status(self, low_failure: bool, high_failure: bool, result_valid: bool):
        """
        Устанавливает состояние детекторов и валидность результата.
        low_failure: True - отказ низкочувствительного детектора, False - норма
        high_failure: True - отказ высокочувствительного детектора, False - норма
        result_valid: True - результат валидный, False - невалидный
        """
        self._detector_status = (low_failure, high_failure, result_valid)
        # Низкочувствительный детектор
        low_label = self.ui.findChild(QLabel, "lowDetectorValue")
        if low_label:
            if not low_failure:
                #low_label.setText("Відмова")
                low_label.setText(self.tr("status_failure"))
                low_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            else:
                #low_label.setText("Норма")
                low_label.setText(self.tr("status_normal"))
                low_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")
        
        # Высокочувствительный детектор
        high_label = self.ui.findChild(QLabel, "highDetectorValue")
        if high_label:
            if not high_failure:
                #high_label.setText("Відмова")
                high_label.setText(self.tr("status_failure"))
                high_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            else:
                #high_label.setText("Норма")
                high_label.setText(self.tr("status_normal"))
                high_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")
        
        # Валидность результата
        valid_label = self.ui.findChild(QLabel, "validityValue")
        if valid_label:
            if result_valid:
                #valid_label.setText("Норма")
                valid_label.setText(self.tr("status_normal"))
                valid_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")
            else:
                #valid_label.setText("Невалідний")
                valid_label.setText(self.tr("status_invalid"))
                valid_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
        
        # # Сохраняем для БД
        self.last_low_status = 1 if low_failure else 0
        self.last_high_status = 1 if high_failure else 0
        self.last_valid = 1 if result_valid else 0
 
        #  # # Сохраняем для БД - инвертировали логику
        # low_status = 0 if low_failure else 1
        # high_status = 0 if high_failure else 1
        # valid = 0 if result_valid else 1
   
    def set_connection_status(self, connected: bool, crc_error: bool = False):
        """
        Устанавливает статус связи с прибором.
        connected: True - связь есть, False - нет связи
        crc_error: True - ошибка CRC (пакет получен, но повреждён)
        """
        self._connection_status = (connected, crc_error)
        status_label = self.ui.findChild(QLabel, "statusValue")
        low_label = self.ui.findChild(QLabel, "lowDetectorValue")
        high_label = self.ui.findChild(QLabel, "highDetectorValue")
        valid_label = self.ui.findChild(QLabel, "validityValue")
        
        if not connected:
            # Нет связи
            if status_label:
                #status_label.setText("Немає зв'язку")
                status_label.setText(self.tr("status_no_connection"))
                status_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            if low_label:
                low_label.setText("-----")
                low_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            if high_label:
                high_label.setText("-----")
                high_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            if valid_label:
                valid_label.setText("-----")
                valid_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
        
        elif crc_error:
            # Ошибка CRC (связь есть, но пакет повреждён)
            if status_label:
                #status_label.setText("Норма")
                status_label.setText(self.tr("status_normal"))
                status_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")
            if low_label:
                low_label.setText("-----")
                low_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            if high_label:
                high_label.setText("-----")
                high_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            if valid_label:
                #valid_label.setText("Помилка CRC")
                valid_label.setText(self.tr("status_crc_error"))
                valid_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
        
        else:
            # Нормальная связь
            if status_label:
                #status_label.setText("Норма")
                status_label.setText(self.tr("status_normal"))
                status_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")




    def add_spectrum_data(self, channels) -> bool:
        """
        Добавляет очередной успешно полученный участок GetSpectre
        к общему спектру текущего цикла.

        Формат channels:

            channels[0:1023] -> 1023 спектральных канала;
            channels[1023]   -> время участка, сообщённое прибором.

        ВАЖНО:

            время прибора сохраняется только для диагностики.

            Завершение полного спектрального цикла определяется
            исключительно по времени компьютера:

                time.monotonic() - spectrum_start_monotonic

            После добавления ТЕКУЩЕГО пакета вызывается
            is_spectrum_ready().

            Поэтому GetSpectre, на котором был достигнут заданный
            интервал накопления, обязательно входит в итоговый
            накопленный спектр.

        Возвращает:

            True  - текущий GetSpectre является последним пакетом
                    полного цикла;

            False - накопление необходимо продолжать.
        """

        # ============================================================
        # 1. ПРОВЕРЯЕМ ТИП ПОЛУЧЕННЫХ ДАННЫХ
        # ============================================================

        if not isinstance(channels, (list, tuple)):
            return False

        # ============================================================
        # 2. ПРОВЕРЯЕМ СТРУКТУРУ
        # ============================================================
        #
        # Текущая структура, которую формирует DeviceManager:
        #
        #     1023 спектральных канала
        #     +
        #     1 значение времени прибора.
        #
        # Итого 1024 элемента.

        if len(channels) != 1024:
            return False

        # ============================================================
        # 3. ЧИТАЕМ ДИАГНОСТИЧЕСКОЕ ВРЕМЯ ПРИБОРА
        # ============================================================

        try:
            acquisition_time = float(channels[1023])

        except (TypeError, ValueError):
            return False

        if (
            not math.isfinite(acquisition_time)
            or acquisition_time < 0.0
        ):
            return False

        # ============================================================
        # 4. ПРОВЕРЯЕМ 1023 СПЕКТРАЛЬНЫХ КАНАЛА
        # ============================================================

        spectrum_part = []

        for i in range(1023):

            try:
                value = int(channels[i])

            except (TypeError, ValueError):
                return False

            # Количество зарегистрированных импульсов не может
            # быть отрицательным.
            if value < 0:
                return False

            spectrum_part.append(value)

        # ============================================================
        # 5. ПРОВЕРЯЕМ, ЧТО StartSpectre БЫЛ ПОДТВЕРЖДЁН
        # ============================================================
        #
        # Нормальный цикл обязан иметь время начала, установленное
        # после успешного ответа StartSpectre.
        #
        # Если его нет, пакет не должен случайно сформировать
        # самостоятельный полный спектральный цикл.

        if self.spectrum_start_monotonic is None:

            if (
                self.parent_app is not None
                and getattr(self.parent_app, "ui", None) is not None
            ):
                self.parent_app.ui.textEdit.append(
                    (
                        f"{self.tr("get_spectre_error")} {self.serial_number}."
                    )
                )

            return False

        # ============================================================
        # 6. АДДИТИВНО НАКАПЛИВАЕМ СПЕКТР
        # ============================================================

        for i in range(1023):
            self.spectrum_buffer[i] += spectrum_part[i]

        # ============================================================
        # 7. СОХРАНЯЕМ ВРЕМЯ, СООБЩЁННОЕ ПРИБОРОМ
        # ============================================================
        #
        # Эти два поля оставляем для будущей проверки на реальном
        # оборудовании.
        #
        # В алгоритме идентификации они как T не используются.

        self.last_acquisition_time = acquisition_time
        self.total_acquisition_time += acquisition_time

        # ============================================================
        # 8. СЧЁТЧИК УСПЕШНО ПОЛУЧЕННЫХ GetSpectre
        # ============================================================
        #
        # Теперь это только диагностический счётчик.
        # Он НЕ является условием окончания цикла.

        self.spectrum_counter += 1

        # ============================================================
        # 9. ОБНОВЛЯЕМ ОТОБРАЖЕНИЕ НАКОПЛЕННОГО СПЕКТРА
        # ============================================================

        self.update_spectrum_display()

        # ============================================================
        # 10. ПРОВЕРЯЕМ ВРЕМЯ ПОЛНОГО ЦИКЛА
        # ============================================================
        #
        # Проверка выполняется ПОСЛЕ суммирования текущего пакета.
        #
        # Следовательно, первый успешно полученный GetSpectre после
        # достижения заданного времени становится последним пакетом
        # текущего полного цикла.

        return self.is_spectrum_ready()



    def is_spectrum_ready(self) -> bool:
        """
        Проверяет окончание текущего полного спектрального цикла
        по фактически прошедшему компьютерному времени.

        Цикл считается готовым, когда:

            time.monotonic() - spectrum_start_monotonic
                >=
            parent_app.spectrum_accumulation_time

        ВАЖНО:

            spectrum_accumulation_time читается при каждой проверке.

        Поэтому если оператор изменил длительность накопления во
        время уже работающего цикла, новое значение начинает
        действовать сразу.
        """

        # Без подтверждённого StartSpectre цикл не существует.
        if self.spectrum_start_monotonic is None:
            return False

        # Карточка должна принадлежать основному приложению,
        # поскольку именно App хранит текущую настройку времени.
        if self.parent_app is None:
            return False

        try:
            target_time = float(
                self.parent_app.spectrum_accumulation_time
            )

        except (AttributeError, TypeError, ValueError):
            return False

        # Нулевой, отрицательный, NaN или бесконечный интервал
        # не должен приводить к мгновенному ложному завершению.
        if (
            not math.isfinite(target_time)
            or target_time <= 0.0
        ):
            return False

        elapsed = (
            time.monotonic()
            - self.spectrum_start_monotonic
        )

        return elapsed >= target_time


    def reset_spectrum(self):
        """
        Полностью сбрасывает данные текущего спектрального цикла.

        Сбрасываются:

            - накопленные 1023 канала;
            - диагностический счётчик GetSpectre;
            - диагностическое время прибора;
            - компьютерное время начала цикла;
            - фактическая длительность завершённого цикла;
            - локальный флаг spectrum_active.

        algorithm_history здесь НЕ сбрасывается.

        История Tc должна сохраняться между последовательными
        спектральными циклами одной и той же заполненной цистерны.
        Она очищается отдельно при изменении состояния цистерны.

        ВАЖНО:

        Этот метод выполняет только технический сброс состояния спектра.

        Он НЕ записывает системное событие "spectrum_reset", потому что
        reset_spectrum() вызывается в разных ситуациях:

            - после нормального успешного спектрального цикла;
            - после отклонённого расчёта;
            - при заполнении цистерны;
            - при опорожнении цистерны;
            - при других служебных сбросах.

        Причина сброса должна журналироваться там, где эта причина
        действительно известна.
        """

        # ============================================================
        # 1. НАКОПЛЕННЫЙ СПЕКТР
        # ============================================================

        self.spectrum_buffer = [0] * 1023

        # ============================================================
        # 2. ДИАГНОСТИЧЕСКИЙ СЧЁТЧИК ПАКЕТОВ GetSpectre
        # ============================================================

        self.spectrum_counter = 0

        # ============================================================
        # 3. ДИАГНОСТИЧЕСКОЕ ВРЕМЯ ПРИБОРА
        # ============================================================

        self.last_acquisition_time = 0.0
        self.total_acquisition_time = 0.0

        # ============================================================
        # 4. ВРЕМЯ НАЧАЛА СПЕКТРАЛЬНОГО ЦИКЛА
        # ============================================================
        #
        # Новый цикл ещё не подтверждён успешным StartSpectre.
        # ============================================================

        self.spectrum_start_monotonic = None

        #self.spectrum_display_timer.stop()

        # if self.spectrum_started_label:
        #     self.spectrum_started_label.setText("—")

        # if self.spectrum_ongoing_label:
        #     self.spectrum_ongoing_label.setText("—")

        # ============================================================
        # 5. ФАКТИЧЕСКОЕ ВРЕМЯ ЗАВЕРШЁННОГО ЦИКЛА
        # ============================================================
        #
        # Старое значение больше не относится к следующему циклу.
        # ============================================================

        self.spectrum_elapsed_time = 0.0

        # ============================================================
        # 6. ЛОКАЛЬНЫЙ ФЛАГ СПЕКТРАЛЬНОГО РЕЖИМА
        # ============================================================

        self.spectrum_active = False

        # ============================================================
        # 7. ОБНОВЛЯЕМ ОТОБРАЖЕНИЕ
        # ============================================================

        self.update_spectrum_display()

    def get_spectrum_buffer(self):
        """Возвращает накопленный буфер спектра"""
        return self.spectrum_buffer

    def get_spectrum_counter(self):
        """Возвращает текущее значение счётчика"""
        return self.spectrum_counter

    def update_spectrum_display(self):
        """
        Отображает текущий накопленный спектр в spectrumWidget
        """
        # Проверяем, есть ли виджет спектра
        if hasattr(self, 'spectrum') and self.spectrum:
            # Передаём данные в SpectrumWidget для отрисовки
            self.spectrum.update_data(self.spectrum_buffer)



    def calculate_activity(self):
        """
        Расчёт активности и идентификация изотопов.

        ================================================================
        READY_TO_DRAIN
        ================================================================

        Для решения о сливе используются ВЕРХНИЕ статистические границы:

            activity_upper
            conc_upper

        Центральные:

            activity
            concentration

        по-прежнему:

            - показываются оператору;
            - записываются в БД;
            - передаются в Bridge как результаты измерения.

        Нормативное решение ready_to_drain принимается
        консервативно — по верхним статистическим границам.

        ================================================================
        БАЗА ДАННЫХ
        ================================================================

        Для завершённого спектрального результата сохраняются:

            activity
            concentration
            activity_upper
            concentration_upper
            result_meta
            ready_to_drain
            measurement_valid

        Для резервной цистерны ZB3 в result_meta сохраняется
        дополнительная информация о результате 99mTc.
        """

        # ============================================================
        # 1. ПРОВЕРЯЕМ ДОСТУП К APP
        # ============================================================

        if (
            not hasattr(self, "parent_app")
            or
            not self.parent_app
        ):
            return

        # ============================================================
        # 2. ФАКТИЧЕСКОЕ ВРЕМЯ СПЕКТРАЛЬНОГО ЦИКЛА
        # ============================================================

        try:
            real_cycle_time = float(
                self.spectrum_elapsed_time
            )

        except (TypeError, ValueError):
            real_cycle_time = 0.0

        if (
            not math.isfinite(real_cycle_time)
            or
            real_cycle_time <= 0.0
        ):

            self.parent_app.ui.textEdit.append(
                f"Помилка: некоректний фактичний час "
                f"накопичення спектру для SN "
                f"{self.serial_number}: "
                f"{self.spectrum_elapsed_time}"
            )

            self.reset_spectrum()
            return

        # ============================================================
        # 3. ПРОВЕРЯЕМ ДЛИНУ СПЕКТРА
        # ============================================================

        if len(self.spectrum_buffer) != 1023:

            self.parent_app.ui.textEdit.append(
                f"Помилка: некоректна довжина "
                f"накопиченого спектру для SN "
                f"{self.serial_number}: "
                f"{len(self.spectrum_buffer)}"
            )

            self.reset_spectrum()
            return

        # ============================================================
        # 4. ФОРМИРУЕМ 1023 + ФАКТИЧЕСКОЕ ВРЕМЯ
        # ============================================================

        spectrum_with_time = (
            list(self.spectrum_buffer)
            + [real_cycle_time]
        )

        # ============================================================
        # 5. ВЫЗЫВАЕМ ALIM
        # ============================================================

        result, updated_history = (
            self.parent_app.identify_isotopes_alim(
                spectrum_with_time,
                self.posit_number,
                self.algorithm_history
            )
        )

        self.algorithm_history = updated_history

        if not result:
            self.reset_spectrum()
            return

        # ============================================================
        # 6. ОСНОВНЫЕ ДАННЫЕ РЕЗУЛЬТАТА
        # ============================================================

        group = result.get(
            "group",
            "A"
        )

        real_time = result.get(
            "real_time",
            real_cycle_time
        )

        calculation_time = result.get(
            "calculation_time",
            real_time
        )

        isotopes_list = result.get(
            "isotopes",
            []
        )

        measurement_valid = (
            result.get(
                "measurement_valid",
                True
            )
            is True
        )
        cycle_timestamp_ms = QDateTime.currentDateTime().toMSecsSinceEpoch()

        # ============================================================
        # 7. СЛОВАРИ ЦЕНТРАЛЬНЫХ РЕЗУЛЬТАТОВ
        # ============================================================

        activity_dict = {}
        concentration_dict = {}

        # ============================================================
        # 8. СЛОВАРИ ВЕРХНИХ СТАТИСТИЧЕСКИХ ГРАНИЦ
        # ============================================================

        activity_upper_dict = {}
        concentration_upper_dict = {}

        # ============================================================
        # 9. МЕТАДАННЫЕ РЕЗУЛЬТАТА
        # ============================================================
        #
        # Сейчас дополнительные метаданные требуются прежде всего
        # для задержанного результата 99mTc резервной цистерны ZB3.
        #
        # Структура:
        #
        # {
        #     "99mTc": {
        #         "reference_timestamp": ...,
        #         "reference_hour": ...,
        #         "delay_hours": 6,
        #         "algorithm": ...,
        #         "extrapolated": ...,
        #         "ratio": ...
        #     }
        # }
        #
        # Для групп, где таких данных нет, в БД будет сохранён
        # пустой JSON-объект {}.
        # ============================================================

        result_meta = {}

        # ============================================================
        # 10. ТЕКСТОВЫЙ ВЫВОД
        # ============================================================

        output_lines = [
            (
                f"Цистерна №{self.posit_number} "
                f"(група {group}):"
            ),
            (
                f"Фактичний час набору: "
                f"{real_time:.1f} сек"
            )
        ]

        try:
            calculation_time_f = float(
                calculation_time
            )

            real_time_f = float(
                real_time
            )

            if (
                math.isfinite(calculation_time_f)
                and
                math.isfinite(real_time_f)
                and
                abs(
                    calculation_time_f
                    - real_time_f
                ) > 1e-6
            ):
                output_lines.append(
                    f"Розрахунковий T алгоритму: "
                    f"{calculation_time_f:.1f} сек"
                )

        except (TypeError, ValueError):
            pass

        if not measurement_valid:

            invalid_reason = result.get(
                "invalid_reason"
            )

            output_lines.append(
                "  Поточний спектральний цикл "
                "невалідний."
            )

            if invalid_reason:
                output_lines.append(
                    f"  Причина: "
                    f"{invalid_reason}"
                )

        # ============================================================
        # 11. КОДЫ ИЗОТОПОВ ДЛЯ BRIDGE
        # ============================================================

        isotope_code_map = {
            "18F": 3,
            "99mTc": 2,
            "131I": 1,
            "177Lu": 4,
            "90Y": 5
        }

        isotopes_for_bridge = []

        id_counter = 1

        tc_history_points = []

        # ============================================================
        # 12. ОБРАБАТЫВАЕМ ИЗОТОПЫ
        # ============================================================

        for name in isotopes_list:

            data = result.get(
                name,
                {}
            )

            if not data:
                id_counter += 1
                continue

            # --------------------------------------------------------
            # 12.1. РЕЗУЛЬТАТ ЕЩЁ НЕ ДОСТУПЕН
            # --------------------------------------------------------

            if data.get(
                "available",
                True
            ) is False:

                reason = data.get(
                    "reason"
                )

                if (
                    name == "99mTc"
                    and
                    group == "reserve"
                ):

                    output_lines.append(
                        "  99mTc: результат "
                        "ще не розрахований"
                    )

                    if reason:
                        output_lines.append(
                            f"    Причина: "
                            f"{reason}"
                        )

                elif (
                    name == "99mTc"
                    and
                    group == "A"
                ):

                    output_lines.append(
                        "  99mTc: результат ще "
                        "не розрахований "
                        "(потрібен наступний "
                        "спектральний цикл)"
                    )

                else:

                    output_lines.append(
                        f"  {name}: "
                        f"результат недоступний"
                    )

                    if reason:
                        output_lines.append(
                            f"    Причина: "
                            f"{reason}"
                        )

                id_counter += 1
                continue

            # ========================================================
            # 12.2. ЦЕНТРАЛЬНЫЕ ЗНАЧЕНИЯ
            # ========================================================

            activity = data.get(
                "activity"
            )

            concentration = data.get(
                "concentration"
            )

            # ========================================================
            # 12.3. ВЕРХНИЕ СТАТИСТИЧЕСКИЕ ГРАНИЦЫ
            # ========================================================

            activity_upper = data.get(
                "activity_upper"
            )

            activity_lower = data.get(
                "activity_lower"
            )

            concentration_upper = data.get(
                "conc_upper"
            )

            concentration_lower = data.get(
                "conc_lower"
            )

            detected = data.get(
                "detected",
                "НЕМАЄ"
            )

            sum_clean = data.get(
                "sum_clean"
            )

            # --------------------------------------------------------
            # Центральный результат должен существовать.
            # --------------------------------------------------------

            if (
                activity is None
                or
                concentration is None
            ):

                self.parent_app.ui.textEdit.append(
                    f"Помилка: неповний результат "
                    f"{name} для цистерни "
                    f"№{self.posit_number}."
                )

                id_counter += 1
                continue

            # --------------------------------------------------------
            # Верхние границы также обязательны.
            #
            # Без них нормативное решение ready_to_drain
            # принимать нельзя.
            # --------------------------------------------------------

            if (
                activity_upper is None
                or
                concentration_upper is None
            ):

                self.parent_app.ui.textEdit.append(
                    f"Помилка: відсутні верхні "
                    f"статистичні межі {name} "
                    f"для цистерни "
                    f"№{self.posit_number}."
                )

                id_counter += 1
                continue

            try:
                activity = float(
                    activity
                )

                concentration = float(
                    concentration
                )

                activity_upper = float(
                    activity_upper
                )

                activity_lower = float(
                    activity_lower
                )

                concentration_upper = float(
                    concentration_upper
                )

                concentration_lower = float(
                    concentration_lower
                )

            except (TypeError, ValueError):

                self.parent_app.ui.textEdit.append(
                    f"Помилка: некоректний "
                    f"числовий результат {name} "
                    f"для цистерни "
                    f"№{self.posit_number}."
                )

                id_counter += 1
                continue

            # --------------------------------------------------------
            # Ни центральные значения, ни верхние границы
            # не могут быть NaN / inf.
            # --------------------------------------------------------

            if (
                not math.isfinite(activity)
                or
                not math.isfinite(activity_lower)
                or 
                not math.isfinite(concentration_lower)
                or
                not math.isfinite(concentration)
                or
                not math.isfinite(activity_upper)
                or
                not math.isfinite(concentration_upper)
            ):

                self.parent_app.ui.textEdit.append(
                    f"Помилка: NaN/inf у "
                    f"результаті {name} "
                    f"для цистерни "
                    f"№{self.posit_number}."
                )

                id_counter += 1
                continue

            activity = max(0.0, activity)
            concentration = max(0.0, concentration)
            activity_upper = max(0.0, activity_upper)
            activity_lower = max(0.0, activity_lower)
            concentration_upper = max(0.0, concentration_upper)
            concentration_lower = max(0.0, concentration_lower)

            data.update({
                "activity": activity,
                "concentration": concentration,
                "activity_upper": activity_upper,
                "activity_lower": activity_lower,
                "conc_upper": concentration_upper,
                "conc_lower": concentration_lower,
            })

            # ========================================================
            # 12.4. ПЛОЩАДЬ — ТОЛЬКО ДИАГНОСТИКА
            # ========================================================

            if sum_clean is not None:

                try:
                    sum_clean = float(
                        sum_clean
                    )

                except (TypeError, ValueError):

                    self.parent_app.ui.textEdit.append(
                        f"Помилка: некоректна "
                        f"площа {name} "
                        f"для цистерни "
                        f"№{self.posit_number}."
                    )

                    id_counter += 1
                    continue

                if not math.isfinite(
                    sum_clean
                ):

                    self.parent_app.ui.textEdit.append(
                        f"Помилка: NaN/inf "
                        f"у площі {name} "
                        f"для цистерни "
                        f"№{self.posit_number}."
                    )

                    id_counter += 1
                    continue

            # ========================================================
            # 12.5. СОХРАНЯЕМ ЦЕНТРАЛЬНЫЕ РЕЗУЛЬТАТЫ
            # ========================================================

            activity_dict[name] = activity
            concentration_dict[name] = concentration

            # ========================================================
            # 12.6. СОХРАНЯЕМ ВЕРХНИЕ ГРАНИЦЫ
            # ========================================================

            activity_upper_dict[name] = activity_upper
            concentration_upper_dict[name] = concentration_upper

            # ========================================================
            # 12.7. ВЫВОД ОПЕРАТОРУ
            # ========================================================

            output_lines.append(
                f"  {name}: "
                f"активність = "
                f"{activity:.2f} Бк, "
                f"концентрація = "
                f"{concentration:.2f} Бк/л, "
                f"статус: {detected} "
                #f"extrapolated: {extrapolated}"
            )

            output_lines.append(
                f"    верхня межа: "
                f"A={activity_upper:.2f} Бк, "
                f"C={concentration_upper:.2f} Бк/л"
            )

            point_timestamp_ms = cycle_timestamp_ms
            # ========================================================
            # 12.8. RESERVE Tc:
            #       ДИАГНОСТИКА + МЕТАДАННЫЕ ДЛЯ БД
            # ========================================================

            if (
                name == "99mTc"
                and
                group == "reserve"
            ):

                reference_hour = data.get(
                    "reference_hour"
                )

                reference_timestamp = data.get(
                    "reference_timestamp"
                )
                if reference_timestamp:
                    reference_datetime = QDateTime.fromString(
                    reference_timestamp,
                    Qt.DateFormat.ISODate
                    )
                    if reference_datetime.isValid():
                        point_timestamp_ms = reference_datetime.toMSecsSinceEpoch()

                ratio = data.get(
                    "ratio"
                )

                algorithm_name = data.get(
                    "algorithm"
                )

                extrapolated = bool(
                    data.get(
                        "extrapolated",
                        False
                    )
                )

                # ----------------------------------------------------
                # Проверяем ratio перед сохранением в JSON.
                #
                # NaN/inf в JSON сохранять нельзя.
                # ----------------------------------------------------

                ratio_for_meta = None

                if ratio is not None:

                    try:
                        ratio_f = float(
                            ratio
                        )

                        if math.isfinite(
                            ratio_f
                        ):
                            ratio_for_meta = ratio_f

                    except (
                        TypeError,
                        ValueError
                    ):
                        pass

                # ----------------------------------------------------
                # reference_hour также приводим к обычному int,
                # если алгоритм его предоставил.
                # ----------------------------------------------------

                reference_hour_for_meta = None

                if reference_hour is not None:

                    try:
                        reference_hour_for_meta = int(
                            reference_hour
                        )

                    except (
                        TypeError,
                        ValueError
                    ):
                        reference_hour_for_meta = None

                # ----------------------------------------------------
                # Для резервного Tc результат относится к измерению
                # шестичасовой давности согласно алгоритму п.15.
                # Поэтому delay_hours фиксируем явно.
                # ----------------------------------------------------

                result_meta["99mTc"] = {
                    "reference_timestamp": (
                        reference_timestamp
                        if reference_timestamp
                        else None
                    ),
                    "reference_hour": (
                        reference_hour_for_meta
                    ),
                    "delay_hours": 6,
                    "algorithm": (
                        algorithm_name
                        if algorithm_name
                        else None
                    ),
                    "extrapolated": extrapolated,
                    "ratio": ratio_for_meta
                }

                # ----------------------------------------------------
                # Существующий диагностический вывод сохраняем.
                # ----------------------------------------------------

                if reference_hour is not None:

                    output_lines.append(
                        f"    Tc результат "
                        f"відноситься до години "
                        f"№{reference_hour}"
                    )

                if reference_timestamp:

                    output_lines.append(
                        f"    Час опорного "
                        f"вимірювання: "
                        f"{reference_timestamp}"
                    )

                if ratio_for_meta is not None:

                    output_lines.append(
                        f"    Tc ratio = "
                        f"{ratio_for_meta:.6f}"
                    )

                if algorithm_name:

                    output_lines.append(
                        f"    Алгоритм Tc: "
                        f"{algorithm_name}"
                    )

                if extrapolated:

                    output_lines.append(
                        "    Tc: використано "
                        "екстраполяцію"
                    )

            if name == "99mTc":
                if group == "A":
                    historical_tc_points = [
                        result.get("tc_previous_hour_result")
                    ]
                elif group == "reserve":
                    historical_tc_points = self.algorithm_history.get(
                        "tc_backfill_results",
                        []
                    )
                else:
                    historical_tc_points = []

                for historical_point in historical_tc_points:
                    if not historical_point or historical_point.get("available", True) is False:
                        continue

                    required_values = (
                        "concentration",
                        "conc_lower",
                        "conc_upper",
                        "activity",
                        "activity_lower",
                        "activity_upper",
                    )
                    if any(
                        historical_point.get(key) is None
                        for key in required_values
                    ):
                        continue

                    historical_point = dict(historical_point)
                    for key in required_values:
                        historical_point[key] = max(
                            0.0,
                            float(historical_point[key])
                        )

                    reference_hour = historical_point.get("reference_hour")
                    historical_timestamp_ms = cycle_timestamp_ms

                    if group == "reserve":
                        reference_timestamp = historical_point.get(
                            "reference_timestamp"
                        )
                        if reference_timestamp:
                            reference_datetime = QDateTime.fromString(
                                reference_timestamp,
                                Qt.DateFormat.ISODate
                            )
                            if reference_datetime.isValid():
                                historical_timestamp_ms = (
                                    reference_datetime.toMSecsSinceEpoch()
                                )
                    elif reference_hour is not None:
                        current_hour = self.algorithm_history.get("cycle")
                        if current_hour is not None:
                            historical_timestamp_ms -= (
                                current_hour - reference_hour
                            ) * 3_600_000

                    tc_history_points.append({
                        "timestamp": datetime.fromtimestamp(
                            historical_timestamp_ms / 1000
                        ).strftime("%Y-%m-%d %H:%M:%S"),
                        "activity": historical_point["activity"],
                        "concentration": historical_point["concentration"],
                        "activity_lower": historical_point["activity_lower"],
                        "activity_upper": historical_point["activity_upper"],
                        "conc_lower": historical_point["conc_lower"],
                        "conc_upper": historical_point["conc_upper"],
                    })

                    self.concentration_history.setdefault(name, []).append({
                        "timestamp_ms": historical_timestamp_ms,
                        "concentration": historical_point["concentration"],
                        "conc_lower": historical_point["conc_lower"],
                        "conc_upper": historical_point["conc_upper"],
                        "activity": historical_point["activity"],
                        "activity_lower": historical_point["activity_lower"],
                        "activity_upper": historical_point["activity_upper"],
                        "measurement_valid": measurement_valid,
                        "extrapolated": bool(
                            historical_point.get("extrapolated", False)
                        ),
                    })

            self.concentration_history.setdefault(name, []).append({
                "timestamp_ms": point_timestamp_ms,
                "concentration": concentration,
                "conc_lower": concentration_lower,
                "conc_upper": concentration_upper,
                "activity": activity,
                "activity_lower": activity_lower,
                "activity_upper": activity_upper,
                "measurement_valid": measurement_valid,
                "extrapolated": bool(data.get("extrapolated", False))
            })

            if self.concentration_selector.findText(name) < 0:
                self.concentration_selector.addItem(name)

            # ========================================================
            # 12.9. BRIDGE
            # ========================================================

            code = isotope_code_map.get(
                name,
                0
            )

            if code != 0:

                isotopes_for_bridge.append({
                    "id": id_counter,
                    "name": code,
                    "activity": activity,
                    "concentration": concentration
                })

            id_counter += 1

        # ============================================================
        # 13. ВЫВОД РЕЗУЛЬТАТА
        # ============================================================

        if "background" in result:

            bg_data = result.get(
                "background",
                {}
            )

            if bg_data.get(
                "subtracted",
                False
            ):

                output_lines.append(
                    "  Фон: віднято"
                )

        # self.parent_app.ui.textEdit.append(
        #     "\n".join(
        #         output_lines
        #     )
        # )

        # self.parent_app.ui.textEdit.append(
        #     "---"
        # )

        self.update_isotopes_table(
            result
        )

        self.plot_concentration_history()

        

        # ============================================================
        # 14. ЭКСПОРТ СПЕКТРОВ
        # ============================================================

        export_dir = "export"

        os.makedirs(
            export_dir,
            exist_ok=True
        )

        # export_total_spectrum = (
        #     list(self.spectrum_buffer)
        #     + [real_time]
        # )

        # with open(
        #     os.path.join(
        #         export_dir,
        #         #"spectrum_total.txt"
        #         f"spectrum_total_ZB{self.posit_number}.txt"
        #     ),
        #     "w"
        # ) as f:

        #     f.write(
        #         "\n".join(
        #             str(x)
        #             for x
        #             in export_total_spectrum
        #         )
        #     )
        export_total_spectrum = (
            list(self.spectrum_buffer)
            + [int(real_time)]
        )
        spectrum_text = "\n".join(str(x) for x in export_total_spectrum)

        # Останній спектр — як і раніше (перезаписується)
        with open(
            os.path.join(export_dir, f"spectrum_total_ZB{self.posit_number}.txt"),
            "w",
        ) as f:
            f.write(spectrum_text)

        # Історія: окремий файл на кожен цикл, теки по місяцях
        try:
            now = QDateTime.currentDateTime()
            history_dir = os.path.join(
                export_dir,
                "spectra",
                f"ZB{self.posit_number}",
                now.toString("yyyy-MM"),
            )
            os.makedirs(history_dir, exist_ok=True)
            history_name = (
                f"spectrum_ZB{self.posit_number}_"
                f"{now.toString('yyyy-MM-dd_HH-mm-ss')}.txt"
            )
            with open(os.path.join(history_dir, history_name), "w") as f:
                f.write(spectrum_text)
        except OSError as e:
            # Помилка запису історії (диск повний тощо) не повинна
            # зупиняти розрахунок і збереження результату в БД.
            if self.parent_app is not None:
                self.parent_app.ui.textEdit.append(
                    f"ZB{self.posit_number}: {self.tr("error_saving_spectre")} {e}"
                )

        components = result.get(
            "components",
            {}
        )
        #поки що не треба
        SKIP_EXPORT_COMPONENTS = {
            "iodine_scaled",
            "after_iodine_subtraction",
        }

        for name, component_spectrum in (
            components.items()
        ):
            if name in SKIP_EXPORT_COMPONENTS:
                continue

            if not isinstance(
                component_spectrum,
                (list, tuple, np.ndarray)
            ):
                continue

            spectrum_with_time_export = (
                list(component_spectrum)
                + [real_time]
            )

            filename = (
                #f"spectrum_{name}.txt"
                f"spectrum_{name}_ZB{self.posit_number}.txt"
            )

            with open(
                os.path.join(
                    export_dir,
                    filename
                ),
                "w"
            ) as f:

                f.write(
                    "\n".join(
                        str(int(x))
                        for x
                        in spectrum_with_time_export
                    )
                )

        # ============================================================
        # 15. READY_TO_DRAIN
        # ============================================================
        #
        # ВАЖНО:
        # ready_to_drain теперь рассчитывается ДО записи результата
        # в БД, потому что само решение также является частью
        # исторического результата измерения.
        # ============================================================

        tc_available = True

        if group in (
            "A",
            "reserve"
        ):

            tc_data = result.get(
                "99mTc",
                {}
            )

            tc_available = (
                bool(tc_data)
                and
                tc_data.get(
                    "available",
                    True
                )
                is True
            )

        # ------------------------------------------------------------
        # Невалидный полный цикл:
        # слив запрещён независимо от остальных результатов.
        # ------------------------------------------------------------

        if not measurement_valid:

            ready_to_drain = 0

        # ------------------------------------------------------------
        # Для группы A и резервной группы окончательный Tc
        # является обязательным.
        # ------------------------------------------------------------

        elif (
            group in (
                "A",
                "reserve"
            )
            and
            not tc_available
        ):

            ready_to_drain = 0

        else:

            # --------------------------------------------------------
            # Решение принимается по ВЕРХНИМ статистическим границам.
            # --------------------------------------------------------

            ready_to_drain = (
                self.parent_app._calculate_ready_to_drain(
                    self.posit_number,
                    activity_upper_dict,
                    concentration_upper_dict
                )
            )
        self.set_ready_to_drain(ready_to_drain)

        # ============================================================
        # 16. СОХРАНЕНИЕ ПОЛНОГО СПЕКТРАЛЬНОГО РЕЗУЛЬТАТА В БД
        # ============================================================
        #
        # Здесь сохраняем одновременно:
        #
        #   центральные значения;
        #   верхние статистические границы;
        #   метаданные;
        #   ready_to_drain;
        #   measurement_valid.
        #
        # Таким образом одна строка БД полностью описывает решение,
        # принятое системой по завершённому спектральному циклу.
        # ============================================================

        if (
            activity_dict
            or
            concentration_dict
        ):

            activity_json = json.dumps(
                #activity_dict,
                {isotope: max(0.0, value) for isotope, value in activity_dict.items()},
                ensure_ascii=False
            )

            concentration_json = json.dumps(
                #concentration_dict,
                {isotope: max(0.0, value) for isotope, value in concentration_dict.items()},
                ensure_ascii=False
            )

            activity_upper_json = json.dumps(
                #activity_upper_dict,
                {isotope: max(0.0, value) for isotope, value in activity_upper_dict.items()},
                ensure_ascii=False
            )

            concentration_upper_json = json.dumps(
                #concentration_upper_dict,
                {isotope: max(0.0, value) for isotope, value in concentration_upper_dict.items()},
                ensure_ascii=False
            )

            result_meta_json = json.dumps(
                result_meta,
                ensure_ascii=False
            )

            tc_history_json = json.dumps(
                tc_history_points,
                ensure_ascii=False
            )

            device_id = (
                self.parent_app.db_manager.get_device_id(
                    self.serial_number
                )
            )

            if device_id is not None:

                fullness_status = (
                    "full"
                    if getattr(
                        self,
                        "is_full",
                        False
                    )
                    else "empty"
                )

                self.parent_app.db_manager.save_cistern_measurement(
                    device_id=device_id,
                    #paed=self.last_paed_from_spectrum,
                    paed=(
                        self.db_paed_from_spectrum
                        if self.db_paed_from_spectrum is not None
                        else self.last_paed_from_spectrum
                    ),
                    temperature=self.last_temperature,
                    activity_json=activity_json,
                    concentration_json=concentration_json,
                    low_status=self.last_low_status,
                    high_status=self.last_high_status,
                    valid=self.last_valid,
                    fullness_status=fullness_status,
                    group=group,
                    activity_upper_json=activity_upper_json,
                    concentration_upper_json=concentration_upper_json,
                    result_meta_json=result_meta_json,
                    tc_history_json=tc_history_json,
                    ready_to_drain=ready_to_drain,
                    measurement_valid=(
                        1
                        if measurement_valid
                        else 0
                    ),
                    temperature_valid=self.temperature_valid,
                )

                # self.parent_app.ui.textEdit.append(
                #     f"Цистерна "
                #     f"№{self.posit_number}: "
                #     f"збережено повний результат у БД "
                #     f"(ready_to_drain="
                #     f"{ready_to_drain}, "
                #     f"measurement_valid="
                #     f"{1 if measurement_valid else 0})"
                # )

        # ============================================================
        # 17. КОЛИЧЕСТВО ПОЗИЦИЙ BRIDGE
        # ============================================================

        if self.posit_number in (
            1,
            2
        ):

            isotope_count = 2

        elif self.posit_number == 3:

            isotope_count = 5

        else:

            isotope_count = 3

        # ============================================================
        # 18. СТАБИЛЬНЫЙ МАССИВ ИЗОТОПОВ ДЛЯ BRIDGE
        # ============================================================

        isotopes_for_bridge_final = []

        isotope_by_id = {
            item["id"]: item
            for item
            in isotopes_for_bridge
        }

        for i in range(
            1,
            isotope_count + 1
        ):

            if i in isotope_by_id:

                isotopes_for_bridge_final.append(
                    isotope_by_id[i]
                )

            else:

                isotopes_for_bridge_final.append({
                    "id": i,
                    "name": 0,
                    "activity": 0.0,
                    "concentration": 0.0
                })

        # ============================================================
        # 19. ФОРМИРУЕМ ZB ДЛЯ BRIDGE
        # ============================================================

        zb_object = {
            "number": self.posit_number,

            "sn": (
                int(self.serial_number)
                if self.serial_number.isdigit()
                else 0
            ),

            # "temperature": (
            #     self.last_temperature
            # ),

            "paed": (
                self.last_paed_from_spectrum
            ),

            "high_sensitivity": (
                0
                if self.last_high_status == 1
                else 1
            ),

            "low_sensitivity": (
                0
                if self.last_low_status == 1
                else 1
            ),

            "valid": (
                0
                if self.last_valid == 1
                else 1
            ),

            "device_connection": 1,

            "ready_to_drain": (
                ready_to_drain
            ),

            "isotopes": (
                isotopes_for_bridge_final
            )
        }
        if self.temperature_valid:
            zb_object["temperature"] = self.last_temperature

        # ============================================================
        # 20. ОТПРАВЛЯЕМ В BRIDGE
        # ============================================================

        self.parent_app._send_zb_data(
            [zb_object]
        )

        # ============================================================
        # 21. ЗАВЕРШЕНИЕ ЦИКЛА
        # ============================================================
        #
        # ВАЖНО:
        # Старого общего вызова:
        #
        #     db_manager.flush_cistern_buffer()
        #
        # здесь больше НЕТ.
        #
        # save_cistern_measurement() после успешной записи полного
        # результата самостоятельно удаляет из cistern_buffer только
        # старую мониторинговую запись ЭТОЙ цистерны.
        #
        # Буферы остальных цистерн остаются нетронутыми.
        # ============================================================

        self.spectrum_active = False

        self.reset_spectrum()


    def update_isotopes_table(self, result):
        """
            Вивід інформації про знайдені ізотопи в таблицю в GUI
        """
        table = self.ui.findChild(QTableWidget, "isotopesWidget")
        if table is None:
            return

        table.setHorizontalHeaderLabels([self.tr("table_isotope"), self.tr("table_concentration"), self.tr("table_activity")])
        isotopes = result.get("isotopes", [])

        table.setRowCount(len(isotopes))  #кількість рядків

        for row, isotope in enumerate(isotopes):
            data = result.get(isotope, {})

            available = data.get("available", True)

            if not available:
                values = [isotope, "—", "—"]
            else:
                conc_lower = float(data.get("conc_lower", 0))
                conc_upper = float(data.get("conc_upper", 0))

                activity_lower = float(data.get("activity_lower", 0))
                activity_upper = float(data.get("activity_upper", 0))

                # Concentration range
                if conc_upper < 0 or conc_upper == 0:
                    concentration = "≈ 0"
                else:
                    concentration = f"{max(0, conc_lower):.2f} ÷ {conc_upper:.2f}"

                # Activity range
                if activity_upper < 0 or activity_upper == 0:
                    activity = "≈ 0"
                else:
                    activity = f"{max(0, activity_lower):.2f} ÷ {activity_upper:.2f}"

                values = [
                    isotope,
                    concentration,
                    activity
                ]

            for column, value in enumerate(values):
                table.setItem(
                    row,
                    column,
                    QTableWidgetItem(str(value))
                )

        table.resizeColumnsToContents()
        #table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

    def setup_concentration_plot(self):
        concentration_widget = self.ui.findChild(QWidget, "activityWidget")
        if concentration_widget is None:
            raise RuntimeError("activityWidget not found in dashboardbarrel.ui")

        layout = concentration_widget.layout()
        if layout is None:
            layout = QVBoxLayout(concentration_widget)

        layout.setContentsMargins(3, 3, 3, 3)

        # Selector and logarithmic-scale checkbox on the same row
        controls_layout = QHBoxLayout()

        self.visual_thresholds = {}

        self.concentration_selector = QComboBox(concentration_widget)
        self.concentration_selector.currentTextChanged.connect(
            #self.plot_concentration_history
            self._on_threshold_context_changed
        )
        controls_layout.addWidget(self.concentration_selector)

        self.metric_selector = QComboBox(concentration_widget)
        self.metric_selector.addItem(self.tr("concentration"), "concentration")
        self.metric_selector.addItem(self.tr("activity"), "activity")
        self.metric_selector.currentIndexChanged.connect(
            #lambda _index: self.plot_concentration_history()
            self._on_threshold_context_changed
        )
        controls_layout.addWidget(self.metric_selector)

        self.concentration_log_checkbox = QCheckBox(self.tr("log_scale"), concentration_widget)
        self.concentration_log_checkbox.toggled.connect(
            lambda checked: self.plot_concentration_history()
        )
        controls_layout.addWidget(self.concentration_log_checkbox)

        self.threshold_enabled = QCheckBox(self.tr("show_threshold"), concentration_widget)
        self.threshold_enabled.toggled.connect(self._save_threshold)
        controls_layout.addWidget(self.threshold_enabled)

        self.threshold_value = QDoubleSpinBox(concentration_widget)
        self.threshold_value.setRange(0.0, 1_000_000_000_000.0)
        self.threshold_value.setDecimals(2)
        self.threshold_value.setSingleStep(100.0)
        self.threshold_value.setSuffix(self.tr("bq_l"))
        self.threshold_value.valueChanged.connect(self._save_threshold)
        controls_layout.addWidget(self.threshold_value)

        layout.addLayout(controls_layout)

        self.concentration_figure = Figure()
        self.concentration_canvas = FigureCanvas(self.concentration_figure)
        layout.addWidget(self.concentration_canvas)

        self.concentration_ax = self.concentration_figure.add_subplot(111)
        # self.concentration_toolbar = make_toolbar(self.concentration_canvas, concentration_widget)
        # layout.insertWidget(layout.indexOf(self.concentration_canvas), self.concentration_toolbar)
        self.concentration_interactor = PlotInteractor(
            self.concentration_canvas, self.concentration_ax,
            toolbar=None,
            on_reset=self.plot_concentration_history,
            keep_view_on_replot=False,   # при зміні ізотопу/метрики — повний вигляд
        )
        self.plot_concentration_history()

    def _save_threshold(self, _value=None):
        isotope = self.concentration_selector.currentText()
        metric = self.metric_selector.currentData()

        if not isotope or not metric:
            return

        self.visual_thresholds.setdefault(isotope, {})[metric] = {
            "enabled": self.threshold_enabled.isChecked(),
            "value": self.threshold_value.value(),
        }
        self.plot_concentration_history()


    def _on_threshold_context_changed(self):
        isotope = self.concentration_selector.currentText()
        metric = self.metric_selector.currentData()

        threshold = (
            self.visual_thresholds
            .get(isotope, {})
            .get(metric, {"enabled": False, "value": 0.0})
        )

        self.threshold_enabled.blockSignals(True)
        self.threshold_value.blockSignals(True)

        self.threshold_enabled.setChecked(threshold["enabled"])
        self.threshold_value.setValue(threshold["value"])
        self.threshold_value.setSuffix(
            self.tr("bq") if metric == "activity" else self.tr("bq_l")
        )

        self.threshold_enabled.blockSignals(False)
        self.threshold_value.blockSignals(False)

        self.plot_concentration_history()

    def plot_concentration_history(self, isotope=None):
        isotope = isotope or self.concentration_selector.currentText()
        points = self.concentration_history.get(isotope, [])

        metric_config = {
            "concentration": (
                "concentration",
                "conc_lower",
                "conc_upper",
                "Концентрація, Бк/л",
                self.tr("table_concentration"),
            ),
            "activity": (
                "activity",
                "activity_lower",
                "activity_upper",
                "Активність, Бк",
                self.tr("table_activity"),
            ),
        }

        metric = self.metric_selector.currentData()
        value_key, lower_key, upper_key, y_label, series_label = (
            metric_config[metric]
        )
        self.concentration_interactor.begin_replot()
        self.concentration_ax.clear()
        self.concentration_ax.set_yscale(
            "log" if self.concentration_log_checkbox.isChecked() else "linear"
        )

        if not points:
            self.concentration_ax.text(
                0.5,
                0.5,
                self.tr("no_data"),
                transform=self.concentration_ax.transAxes,
                ha="center",
                va="center",
            )
            self.concentration_interactor.end_replot()
            self.concentration_canvas.draw()
            return

        points = sorted(points, key=lambda point: point["timestamp_ms"])
        dates = [
            datetime.fromtimestamp(point["timestamp_ms"] / 1000)
            for point in points
        ]

        # lower = [
        #     min(point[lower_key], point[upper_key])
        #     for point in points
        # ]
        # upper = [
        #     max(point[lower_key], point[upper_key])
        #     for point in points
        # ]
        # values = [point[value_key] for point in points]
        lower = [
            max(0.0, min(float(point[lower_key]), float(point[upper_key])))
            for point in points
        ]
        upper = [
            max(0.0, max(float(point[lower_key]), float(point[upper_key])))
            for point in points
        ]
        values = [
            max(0.0, float(point[value_key]))
            for point in points
        ]

        self.concentration_ax.vlines(
            mdates.date2num(dates),
            lower,
            upper,
            color="#7a8793",
            linewidth=1.5,
            capstyle="butt",
            #label="Статистичні межі",
            label = self.tr("stat_bounds")
        )

        measured = [
            point["measurement_valid"] and not point["extrapolated"]
            for point in points
        ]

        for index in range(len(points) - 1):
            color = "#247a68" if measured[index] else "#d17a22"
            self.concentration_ax.plot(
                dates[index:index + 2],
                values[index:index + 2],
                marker="o",
                markersize=2,
                color=color,
                linewidth=1.5,
            )

        if len(points) == 1:
            color = "#247a68" if measured[0] else "#d17a22"
            self.concentration_ax.plot(
                dates,
                values,
                marker="o",
                markersize=2,
                linestyle="None",
                color=color,
            )

        self.concentration_ax.plot(
            [],
            [],
            color="#247a68",
            linewidth=1.5,
            label=series_label,
        )
        self.concentration_ax.plot(
            [],
            [],
            color="#d17a22",
            linewidth=1.5,
            #label="Екстраполяція",
            label = self.tr("extrapolate")
        )

        threshold = (
            self.visual_thresholds
            .get(isotope, {})
            .get(metric)
        )

        if threshold and threshold["enabled"]:
            threshold_value = threshold["value"]

            if not self.concentration_log_checkbox.isChecked() or threshold_value > 0:
                unit = self.tr("bq") if metric == "activity" else self.tr("bq_l")
                self.concentration_ax.axhline(
                    y=threshold_value,
                    color="red",
                    linestyle="--",
                    linewidth=1.2,
                    label=f"{self.tr("threshold")} {threshold_value:g} {unit}",
                )

        #self.concentration_ax.set_ylabel(y_label)
        self.concentration_ax.xaxis_date()
        self.concentration_ax.xaxis.set_major_formatter(
            mdates.DateFormatter("%d-%m %H:%M")
        )
        self.concentration_ax.grid(True, alpha=0.3)
        #self.concentration_ax.legend(loc='upper right', fontsize='small')
        self.concentration_figure.autofmt_xdate()
        self.concentration_figure.tight_layout()
        unit = self.tr("bq") if metric == "activity" else self.tr("bq_l")
        self.concentration_interactor.add_series(
            dates, values,
            lambda i: (
                f"{dates[i]:%d-%m %H:%M}\n"
                f"{values[i]:.4g} {unit}\n"
                f"[{lower[i]:.3g} … {upper[i]:.3g}]"
                + ("" if measured[i] else f"\n{self.tr('extrapolate')}")
            ),
        )
        self.concentration_interactor.end_replot()
        self.concentration_canvas.draw()
    
    def retranslate_values(self):
        if hasattr(self, "current_group"):
            self.set_group(self.current_group)
        self.set_barrel_image(self.is_full)
        # if hasattr(self, "last_ready_to_drain"):
        #     self.set_ready_to_drain(self.last_ready_to_drain)
        if hasattr(self, "_detector_status"):
            self.set_detector_status(*self._detector_status)
        if hasattr(self, "_connection_status"):
            self.set_connection_status(*self._connection_status)

    def retranslate_ui(self):
        captions = {
            "positionLabel": "cistern_label",
            "icondoseLabel": "paed_name",
            "doseLabel": "paed_values",
            "icontempLabel": "temperature_name",
            "labelStartedDate": "measure_start",
            "labelOngoingTime": "measure_ongoing",
            "lowDetectorLabel": "low_detector",
            "highDetectorLabel": "high_detector",
            "validityLabel": "result_validity",
            "statusLabel": "device_status",
        }

        for object_name, translation_key in captions.items():
            label = self.ui.findChild(QLabel, object_name)
            if label is not None:
                label.setText(self.tr(translation_key))

        self.ui.tabWidget.setTabText(0,self.tr("graph_activity"))
        self.ui.tabWidget.setTabText(1,self.tr("graph_spectre"))
        self.concentration_log_checkbox.setText(self.tr("log_scale"))
        self.threshold_enabled.setText(self.tr("show_threshold"))
        for index in range(self.metric_selector.count()):
            key = self.metric_selector.itemData(index)
            self.metric_selector.setItemText(index, self.tr(key))

        self.plot_concentration_history()
        self.spectrum.plot()
        
        table = self.ui.findChild(QTableWidget, "isotopesWidget")
        if table is not None:
            keys = ("table_isotope", "table_concentration", "table_activity", "table_status")
            for column, key in enumerate(keys):
                table.setHorizontalHeaderItem(
                    column,
                    QTableWidgetItem(self.tr(key))
                )

    

class DeviceCardWall(QWidget):
    """
        Клас настінного детектору(у кімнаті)
    """


    def __init__(self, parent_app=None):
        """
        Инициализация карточки настенного детектора.

        Для температуры хранятся три независимых состояния:

            last_temperature
                Последнее успешно полученное числовое значение.

            temperature_valid
                True  -> последнее температурное измерение успешно;
                False -> актуальная температура сейчас не подтверждена.

            last_temperature_timestamp
                Время последнего УСПЕШНОГО получения температуры.

        ВАЖНО:

        Ошибка очередного температурного измерения в дальнейшем
        будет устанавливать:

            temperature_valid = False

        но НЕ будет уничтожать last_temperature и
        last_temperature_timestamp.

        Благодаря этому в БД можно отличить:

            "температура действительно равна 0"

        от:

            "температура ещё ни разу не была получена"

        и от:

            "имеется старое известное значение, но новое измерение
            температуры завершилось ошибкой".
        """

        # ============================================================
        # 1. БАЗОВАЯ ИНИЦИАЛИЗАЦИЯ QWidget
        # ============================================================

        super().__init__()

        self.parent_app = parent_app

        # ============================================================
        # 2. ЗАГРУЗКА UI
        # ============================================================

        loader = QUiLoader()

        ui_file = QFile(
            "_UI/dashboardwall.ui"
        )

        ui_file.open(
            QFile.ReadOnly
        )

        self.ui = loader.load(
            ui_file
        )

        ui_file.close()

        if self.ui is None:
            raise RuntimeError(
                "Не удалось загрузить dashboardwall.ui"
            )

        # ============================================================
        # 3. РАЗМЕЩЕНИЕ UI В КАРТОЧКЕ
        # ============================================================

        self.setLayout(
            QVBoxLayout()
        )

        self.layout().setContentsMargins(
            5,
            5,
            5,
            5
        )

        self.layout().addWidget(
            self.ui
        )

        # ============================================================
        # 4. ИКОНКИ
        # ============================================================

        self.set_wall_icon()
        self.set_dose_icon()
        self.set_temp_icon()

        # ============================================================
        # 5. СОСТОЯНИЕ ТЕМПЕРАТУРЫ
        # ============================================================
        #
        # 0.0 здесь остаётся только техническим начальным числовым
        # значением для совместимости существующего кода.
        #
        # Оно НЕ означает, что прибор действительно измерил 0 °C.
        #
        # Истинный смысл определяется temperature_valid.
        # ============================================================

        self.last_temperature = 0.0

        # ------------------------------------------------------------
        # До первого успешного температурного ответа актуальной
        # температуры у нас нет.
        # ------------------------------------------------------------

        self.temperature_valid = False

        # ------------------------------------------------------------
        # До первого успешного измерения отсутствует и время,
        # когда температура была реально получена.
        # ------------------------------------------------------------

        self.last_temperature_timestamp = None

    def tr(self, key):
        if self.parent_app is not None:
            return self.parent_app.tr(key)
        return TRANSLATIONS["uk"].get(key, key)
 
    def set_serial(self, serial):
        label = self.ui.findChild(QLabel, "serialValue")
        if label:
            label.setText(f"{serial}")
    
    def set_position(self, position):
        label = self.ui.findChild(QLabel, "positionValue")
        if label:
            label.setText(f"{position}")
    
    def set_wall_icon(self):
        """Set the wall detector icon"""
        label = self.ui.findChild(QLabel, "detectorIcon")
        path = os.path.abspath(os.path.join("_UI", "icons", "wall_detector_icon.png"))
        pixmap = QPixmap(path)
        if label:
            label.setPixmap(pixmap)
    
    def set_dose_icon(self):
        """Set the radiation dose icon"""
        label = self.ui.findChild(QLabel, "iconDose")
        path = os.path.abspath(os.path.join("_UI", "icons", "dose_rate_icon.png"))
        pixmap = QPixmap(path)
        if label:
            label.setPixmap(pixmap)
    
    def set_temp_icon(self):
        """Set the temperature icon"""
        label = self.ui.findChild(QLabel, "iconTemp")
        path = os.path.abspath(os.path.join("_UI", "icons", "temperature_icon.png"))
        pixmap = QPixmap(path)
        if label:
            label.setPixmap(pixmap)
    
    def set_dose_value(self, dose, acc):
        labelDose = self.ui.findChild(QLabel, "doseValue")
        labelAcc = self.ui.findChild(QLabel, "accValue")
        if labelDose:
            labelDose.setText(f"{dose:.2f}")
        if labelAcc:
            labelAcc.setText(f"± {acc} %")    

    def set_temp_value(self, value):
        label = self.ui.findChild(QLabel, "tempValue")
        if label:
            label.setText(f"{value}")
            # Сохраняем числовое значение
            try:
                self.last_temperature = float(value.split()[0])
            except:
                pass


    def add_spectrum(self):
        self.spectrum = SpectrumWidget(parent_app=self)
        layout = self.ui.spectrumWidget.layout()
        layout.setContentsMargins(0,0,0,0)
        layout.addWidget(self.spectrum)

    
    def set_detector_status(self, low_failure: bool, high_failure: bool, result_valid: bool):
        """
        Устанавливает состояние детекторов и валидность результата.
        low_failure: True - отказ низкочувствительного детектора, False - норма
        high_failure: True - отказ высокочувствительного детектора, False - норма
        result_valid: True - результат валидный, False - невалидный
        """
        # Низкочувствительный детектор
        self._detector_status = (low_failure, high_failure, result_valid)
        low_label = self.ui.findChild(QLabel, "lowDetectorValue")
        if low_label:
            if not low_failure:
                #low_label.setText("Відмова")
                low_label.setText(self.tr("status_failure"))
                low_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            else:
                #low_label.setText("Норма")
                low_label.setText(self.tr("status_normal"))
                low_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")
        
        # Высокочувствительный детектор
        high_label = self.ui.findChild(QLabel, "highDetectorValue")
        if high_label:
            if not high_failure:
                #high_label.setText("Відмова")
                high_label.setText(self.tr("status_failure"))
                high_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            else:
                #high_label.setText("Норма")
                high_label.setText(self.tr("status_normal"))
                high_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")
        
        # Валидность результата
        valid_label = self.ui.findChild(QLabel, "validityValue")
        if valid_label:
            if result_valid:
                #valid_label.setText("Норма")
                valid_label.setText(self.tr("status_normal"))
                valid_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")
            else:
                #valid_label.setText("Невалідний")
                valid_label.setText(self.tr("status_invalid"))
                valid_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")

        # status_label = self.ui.findChild(QLabel, "statusValue")
        # status_label.setText("Норма")
        # status_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")

    def set_connection_status(self, connected: bool, crc_error: bool = False):
        """
        Устанавливает статус связи с прибором.
        connected: True - связь есть, False - нет связи
        crc_error: True - ошибка CRC (пакет получен, но повреждён)
        """
        self._connection_status = (connected, crc_error)
        status_label = self.ui.findChild(QLabel, "statusValue")
        low_label = self.ui.findChild(QLabel, "lowDetectorValue")
        high_label = self.ui.findChild(QLabel, "highDetectorValue")
        valid_label = self.ui.findChild(QLabel, "validityValue")
        
        if not connected:
            # Нет связи
            if status_label:
                #status_label.setText("Немає зв'язку")
                status_label.setText(self.tr("status_no_connection"))
                status_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            if low_label:
                low_label.setText("-----")
                low_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            if high_label:
                high_label.setText("-----")
                high_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            if valid_label:
                valid_label.setText("-----")
                valid_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
        
        elif crc_error:
            # Ошибка CRC (связь есть, но пакет повреждён)
            if status_label:
                #status_label.setText("Норма")
                status_label.setText(self.tr("status_normal"))
                status_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")
            if low_label:
                low_label.setText("-----")
                low_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            if high_label:
                high_label.setText("-----")
                high_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
            if valid_label:
                #valid_label.setText("Помилка CRC")
                valid_label.setText(self.tr("status_crc_error"))
                valid_label.setStyleSheet("color: red; font: 600 11pt 'Segoe UI';")
        
        else:
            # Нормальная связь
            if status_label:
                #status_label.setText("Норма")
                status_label.setText(self.tr("status_normal"))
                status_label.setStyleSheet("color: green; font: 600 11pt 'Segoe UI';")
    
    def retranslate_values(self):
        if hasattr(self, "_detector_status"):
            self.set_detector_status(*self._detector_status)
        if hasattr(self, "_connection_status"):
            self.set_connection_status(*self._connection_status)

    def retranslate_ui(self):
            captions = {
                    "positionLabel": "wall_label",
                    "icondoseLabel": "paed_name",
                    "doseLabel": "paed_values",
                    "icontempLabel": "temperature_name",
                    "lowDetectorLabel": "low_detector_wall",
                    "highDetectorLabel": "high_detector_wall",
                    "validityLabel": "result_validity_wall",
                    "statusLabel": "device_status_wall",
                }
    
            for object_name, translation_key in captions.items():
                label = self.ui.findChild(QLabel, object_name)
                if label is not None:
                    label.setText(self.tr(translation_key))


class DatabaseWindow(QWidget):
    """
        Клас вікна для доступу до бази даних
    """
    def __init__(self):
        super().__init__()

        loader = QUiLoader()
        ui_file = QFile("_UI/db_window.ui")
        ui_file.open(QFile.ReadOnly)

        self.ui = loader.load(ui_file)
        ui_file.close()

        if self.ui is None:
            raise RuntimeError("Не удалось загрузить db_window.ui")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.ui)

        self.setWindowTitle("База даних")
       
        
class App(QObject):
    """
        Основной класс приложения
    """

    search_devices = Signal()
    start_polling = Signal()
    sync_cisterns_to_manager = Signal(object)

    # Сигнал завершения одного полного цикла накопления спектра.
    #
    # Необходим для сброса DeviceInfo.spectrum_active,
    # который находится в потоке DeviceManager.
    spectrum_cycle_finished = Signal(str)


    def __init__(self):

        super().__init__()

        # атрибут загруженных интерфейсов приборов
        self.cards_by_sn = {}

        # атрибут менеджера приборов
        self.device_manager = None

        # атрибут потока менеджера приборов ( работу менеджера производим в отдельном потоке )
        self.device_manager_thread = None   

        # атрибут - словарь состояния цистерн - формат : номер - флаг ( 1 : True, 2 : False) 
        self.cistern_dict = {}  

        # мова 
        #self.language = "en"
        self.language_config = self.load_config()
        self.language = self.language_config.get("language", "pl")
        if self.language not in TRANSLATIONS:
            self.language = "pl"

        # Інтервали збереження в БД: читаємо з налаштувань, інакше типові значення
        try:
            self.cistern_save_interval = int(
                self.language_config.get("cistern_save_interval", 1800)
            )
        except (TypeError, ValueError):
            self.cistern_save_interval = 1800

        try:
            self.wall_save_interval = int(
                self.language_config.get("wall_save_interval", 1800)
            )
        except (TypeError, ValueError):
            self.wall_save_interval = 1800

        # атрибут - объект для работы с базами данных
        self.db_manager = DatabaseManager(translate=self.tr)

        self.db_manager.save_system_event(None, "app_start", self.tr("db_program_start"))

        self.current_columns = 1   

        # атрибут интерфейса
        self.ui = None

        self.barrel_container = None
        self.barrel_grid = None
        self.wall_container = None
        self.wall_layout = None

        # загрузка формы из .ui файла
        self.load_ui() 

        # Create an exclusive group: only one language can be checked.
        self.language_group = QActionGroup(self)
        self.language_group.setExclusive(True)

        self.ui.actionLanguageUk.setCheckable(True)
        self.ui.actionLanguageEn.setCheckable(True)
        self.ui.actionLanguagePl.setCheckable(True)


        self.language_group.addAction(self.ui.actionLanguageUk)
        self.language_group.addAction(self.ui.actionLanguageEn)
        self.language_group.addAction(self.ui.actionLanguagePl)

        # Connect menu actions to the language switch.
        self.ui.actionLanguageUk.triggered.connect(
            lambda checked=False: self.change_language("uk")
        )
        self.ui.actionLanguageEn.triggered.connect(
            lambda checked=False: self.change_language("en")
        )
        self.ui.actionLanguagePl.triggered.connect(
            lambda checked=False: self.change_language("pl")
        )

        # создание потока и объекта DeviceManager
        self.setup_device_manager()

        # Загружаем файл состояния цистерн
        self.load_cistern_data("config/cistern.json")

        # Розмітка контейнеру для вікон приладів
        self.setup_ui()

        # Apply the initial language and checkmark.
        self.update_language()

        self.missing_device_sn = None

        # Начальное состояние кнопок (до поиска приборов)
        if hasattr(self, 'butt_system_start'):
            self.butt_system_start.setEnabled(False)
        if hasattr(self, 'butt_system_stop'):
            self.butt_system_stop.setEnabled(False)

        # Загрузка эталонных спектров
        self.load_calibration_spectra()


        # ------------------------------------------------------------
        # ДЛИТЕЛЬНОСТЬ ОДНОГО ПОЛНОГО СПЕКТРАЛЬНОГО ЦИКЛА
        # ------------------------------------------------------------
        #
        # Значение по умолчанию — 3600 секунд (1 час).
        #
        # Пользователь может изменить его через диалог интервалов.
        # Новое значение применяется сразу, в том числе к уже
        # выполняющемуся спектральному циклу.
        self.spectrum_accumulation_time = 3600

        # ------------------------------------------------------------
        # НОВЫЕ АТРИБУТЫ ДЛЯ ИНТЕРВАЛОВ СОХРАНЕНИЯ В БД
        # ------------------------------------------------------------
        # self.cistern_save_interval = 3600   # секунды (по умолчанию 1 час)
        # self.wall_save_interval = 1800      # секунды (по умолчанию 30 минут)
        # self.language_config["cistern_save_interval"] = self.cistern_save_interval
        # self.language_config["wall_save_interval"] = self.wall_save_interval
        # self.save_config()


        # Устанавливаем интервалы в DatabaseManager
        self.db_manager.set_cistern_save_interval(self.cistern_save_interval)
        self.db_manager.set_wall_save_interval(self.wall_save_interval)

        # ============================================================
        # БЛОК КОНСТАНТ АЛГОРИТМІВ ІДЕНТИФІКАЦІЇ (ALIM)
        # ============================================================

        # --- Група A (цистерни 1, 2) ---
        self.GROUP_A_ISOTOPES = ["18F", "99mTc"]
        self.GROUP_A_WINDOWS = {
            "18F": (159, 202),
            "99mTc": (25, 61)
        }
        self.GROUP_A_COEFFICIENTS = {
            "18F": 115.0,
            "99mTc": 20.6
        }
        self.GROUP_A_HALF_LIFE = {
            "18F": 110.0,
            "99mTc": 360.1
        }
        self.GROUP_A_SIGMA = {
            "18F": 2,
            "99mTc": 2
        }
        self.GROUP_A_TC_THRESHOLD = 0.95

        # --- Група B (цистерни 4-9) ---
        self.GROUP_B_ISOTOPES = ["131I", "177Lu", "90Y"]
        self.GROUP_B_WINDOWS = {
            "131I": (90, 150),
            "177Lu": (62, 88),
            "90Y": (371, 820)
        }
        self.GROUP_B_COEFFICIENTS = {
            "131I": 86.3,
            "177Lu": 570.0,
            "90Y": 1.0
        }
        self.GROUP_B_SIGMA = {
            "131I": 2,
            "177Lu": 2,
            "90Y": 2
        }
        self.GROUP_B_ORDER = ["90Y", "131I", "177Lu"]

        # --- Група RESERVE (цистерна 3) ---
        self.GROUP_RESERVE_ISOTOPES = ["18F", "99mTc", "131I", "177Lu", "90Y"]
        self.GROUP_RESERVE_WINDOWS = {
            "18F": (159, 202),
            "99mTc": (25, 61),
            "131I": (90, 150),
            "177Lu": (62, 88),
            "90Y": (371, 820)
        }
        self.GROUP_RESERVE_COEFFICIENTS = {
            "18F": 47.0,
            "99mTc": 20.6,
            "131I": 86.3,
            "177Lu": 570.0,
            "90Y": 1.0
        }
        self.GROUP_RESERVE_SIGMA = {
            "18F": 2,
            "99mTc": 1,
            "131I": 2,
            "177Lu": 2,
            "90Y": 2
        }
        self.GROUP_RESERVE_ORDER = ["90Y", "131I", "177Lu", "18F", "99mTc"]
        self.GROUP_RESERVE_BASE_I_WINDOW = (115, 148)
        self.GROUP_RESERVE_TC_DELAY_HOURS = 6
        self.GROUP_RESERVE_TC_EXTRAPOLATION_COEFF = 0.890899

        # --- Загальні константи ---
        self.PAED_THRESHOLD = 50.0 #(було 50.0, поки змінив на 40)
        self.DEAD_TIME_COEFF = 0.00002
        self.SPECTRUM_CHANNELS = 1023

        # ============================================================
        # КОНСТАНТИ ДЛЯ РОЗРАХУНКУ ready_to_drain (Закон 1320)
        # ============================================================
        # Група A (18F, 99mTc)
        self.READY_TO_DRAIN_A_F_ACTIVITY_LIMIT = 1_000_000       # Бк
        self.READY_TO_DRAIN_A_F_CONCENTRATION_LIMIT = 10_000     # Бк/л
        self.READY_TO_DRAIN_A_TC_ACTIVITY_LIMIT = 10_000_000     # Бк
        self.READY_TO_DRAIN_A_TC_CONCENTRATION_LIMIT = 100_000   # Бк/л

        # Група B (131I, 177Lu, 90Y)
        self.READY_TO_DRAIN_B_I_ACTIVITY_LIMIT = 1_000_000       # Бк
        self.READY_TO_DRAIN_B_I_CONCENTRATION_LIMIT = 100_000    # Бк/л
        self.READY_TO_DRAIN_B_LU_ACTIVITY_LIMIT = 10_000_000     # Бк
        self.READY_TO_DRAIN_B_LU_CONCENTRATION_LIMIT = 1_000_000 # Бк/л
        self.READY_TO_DRAIN_B_Y_ACTIVITY_LIMIT = 100_000         # Бк
        self.READY_TO_DRAIN_B_Y_CONCENTRATION_LIMIT = 1_000_000  # Бк/л

        # Нижня та верхня межі для суми активностей (обидві групи)
        self.READY_TO_DRAIN_ACTIVITY_SUM_MIN = 1000
        self.READY_TO_DRAIN_ACTIVITY_SUM_MAX = 10000

        # Атрибут для хранения процесса C++ диспетчера
        self.bridge_process = None

        # Допустима «дірка» в спектрі: один втрачений сегмент (~40 с)
        # дозволений, як і було задумано; більше — цикл переривається.
        self.SPECTRUM_GAP_ABS_S = 50.0
        self.SPECTRUM_GAP_REL = 0.00          # або 2 % від часу циклу

        # --------------------------------------------------------------------
        # Екземпляр ModBusBridgeClient для зв'язку з C++ диспетчером
        # --------------------------------------------------------------------        
        self.modbus_client = ModBusBridgeClient(
            host="127.0.0.1",
            port=12345,
            parent=self
        )

        # связывание кнопок и сигналов
        self.setup_connections()  

    def _setup_file_log(self):
        """
        Дублює всі повідомлення журналу textEdit у файл logs/Wroclaw_app.log.

        - формат як у ModBusBridgeService.log: "yyyy-MM-dd HH:mm:ss текст";
        - ротація: 5 МБ на файл, зберігається 10 попередніх
          (Wroclaw_app.log.1 … .10), тобто не більше ~55 МБ;
        - необроблені винятки (зокрема у слотах Qt) теж пишуться у файл
          з повним traceback.
        """
        os.makedirs("logs", exist_ok=True)

        logger = logging.getLogger("wroclaw")

        if not logger.handlers:
            handler = RotatingFileHandler(
                os.path.join("logs", "Wroclaw_app.log"),
                maxBytes=5 * 1024 * 1024,
                backupCount=10,
                encoding="utf-8"
            )
            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s %(message)s",
                    "%Y-%m-%d %H:%M:%S"
                )
            )
            logger.addHandler(handler)
            logger.setLevel(logging.INFO)
            logger.propagate = False

        self.file_logger = logger

        # ------------------------------------------------------------
        # Перехоплюємо textEdit.append: текст іде і в GUI, і у файл
        # ------------------------------------------------------------
        text_edit = self.ui.textEdit
        original_append = text_edit.append

        def append_and_log(text):
            stamp = QDateTime.currentDateTime().toString("dd.MM.yyyy HH:mm:ss")
            original_append(f"[{stamp}] {text}")
            try:
                logger.info(str(text))
            except Exception:
                pass    # збій запису в файл не повинен ламати GUI

        text_edit.append = append_and_log 



    def load_ui(self):
        """
        Загружает основной интерфейс программы.

        Дополнительно ограничивает размер оперативного GUI-журнала
        textEdit, чтобы при непрерывной работе 24/7 количество
        отображаемых сообщений не росло бесконечно.

        Это ограничение касается только текста в GUI.
        Данные измерений и системные события в БД не затрагиваются.
        """

        # ============================================================
        # 1. СОЗДАЁМ ЗАГРУЗЧИК UI
        # ============================================================

        loader = QUiLoader()

        # ============================================================
        # 2. ОТКРЫВАЕМ ФАЙЛ ГЛАВНОГО ИНТЕРФЕЙСА
        # ============================================================

        ui_file = QFile(
            "_UI/main_window_form.ui"
        )

        if not ui_file.open(QFile.ReadOnly):

            raise RuntimeError(
                "Не вдалося відкрити main_window_form.ui"
            )

        # ============================================================
        # 3. ЗАГРУЖАЕМ ИНТЕРФЕЙС
        # ============================================================

        self.ui = loader.load(
            ui_file
        )

        ui_file.close()

        # ============================================================
        # 4. ПРОВЕРЯЕМ РЕЗУЛЬТАТ ЗАГРУЗКИ
        # ============================================================

        if self.ui is None:

            raise RuntimeError(
                "Не вдалося завантажити main_window.ui"
            )

        # ============================================================
        # 5. ОГРАНИЧИВАЕМ РАЗМЕР GUI-ЖУРНАЛА
        # ============================================================
        #
        # QTextEdit по умолчанию способен бесконечно накапливать
        # добавляемый через append() текст.
        #
        # Для программы, работающей 24/7, это означает постепенный
        # рост потребления оперативной памяти.
        #
        # Оставляем последние 5000 текстовых блоков.
        # Старые строки автоматически удаляются самим Qt.
        #
        # ВАЖНО:
        # это НЕ удаляет записи из SQLite и никак не влияет
        # на историю измерений или системных событий.
        # ============================================================
        self.ui.splitter_2.setSizes([1000, 25])
        self.ui.splitter.setSizes([1500, 350])
        if hasattr(self.ui, "textEdit"):

            self.ui.textEdit.document().setMaximumBlockCount(
                100
            )

            self._setup_file_log()

        # ============================================================
        # 6. ПОКАЗЫВАЕМ ГЛАВНОЕ ОКНО
        # ============================================================

        self.ui.showMaximized()

  
    def setup_ui(self):
        """
        Розмітка контейнерів для карток приладів та налаштування елементів керування ПЛК.
        """
        self.barrel_container = self.ui.findChild(QWidget, "containerBarrel")
        self.wall_container = self.ui.findChild(QWidget, "containerWall")

        self.plc_ip_edit = self.ui.findChild(QLineEdit, "lineEdit")          # поле IP
        self.plc_port_spin = self.ui.findChild(QSpinBox, "spinBox")          # поле порта
        self.btn_connect_plc = self.ui.findChild(QPushButton, "btn_connect_plc")  # кнопка
        self.indicator_plc = self.ui.findChild(QLabel, "indicator_plc")      # индикатор PLC
        self.indicator_bridge = self.ui.findChild(QLabel, "indicator_bridge") # индикатор Bridge

        # --------------------------------------------------------------------
        # 1. ВАЛІДАЦІЯ IP-АДРЕСИ
        # --------------------------------------------------------------------
        # Встановлюємо регулярний вираз для перевірки IPv4-адреси.
        # Вираз перевіряє чотири октети, кожен від 0 до 255.
        # Дозволені значення: 0.0.0.0 ... 255.255.255.255
        #
        # Пояснення частин регулярного виразу:
        #   25[0-5]       -> 250-255
        #   2[0-4][0-9]   -> 200-249
        #   [01]?[0-9][0-9]? -> 0-199 (з можливим ведучим нулем)
        #   \.            -> крапка-роздільник
        #   {3}           -> рівно три повторення (для перших трьох октетів)
        #   $             -> кінець рядка (щоб не пропускати зайві символи)
        # --------------------------------------------------------------------
        ip_regex = QRegularExpression(
            r'^((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$'
        )
        
        # Створюємо валідатор на основі регулярного виразу
        validator = QRegularExpressionValidator(ip_regex, self.plc_ip_edit)
        
        # Встановлюємо валідатор на поле введення IP
        self.plc_ip_edit.setValidator(validator)
        
        # Встановлюємо підказку (placeholder text) для поля IP
        self.plc_ip_edit.setPlaceholderText("192.168.1.50")

        # --------------------------------------------------------------------
        # 2. НАЛАШТУВАННЯ ПОЛЯ ПОРТУ
        # --------------------------------------------------------------------
        # Встановлюємо значення порту за замовчуванням (502 — стандартний порт ModBus TCP)
        self.plc_port_spin.setValue(502)

        saved_ip = self.language_config.get("plc_ip")
        if saved_ip:
            self.plc_ip_edit.setText(saved_ip)
        #self.plc_port_spin.setValue(int(self.language_config.get("plc_port", 502)))
        try:
            self.plc_port_spin.setValue(int(self.language_config.get("plc_port", 502)))
        except (TypeError, ValueError):
            self.plc_port_spin.setValue(502)


        # --------------------------------------------------------------------
        # 3. НАЛАШТУВАННЯ ІНДИКАТОРІВ (початковий стан — червоний, немає підключень)
        # --------------------------------------------------------------------
        self.update_plc_indicators(plc_connected=False, bridge_connected=False)

        self.barrel_grid = self.barrel_container.layout()
        if self.barrel_grid is None:
            self.barrel_grid = QGridLayout(self.barrel_container)
            self.barrel_grid.setSpacing(5)
            self.barrel_container.setLayout(self.barrel_grid)

        self.wall_layout = self.wall_container.layout()
        if self.wall_layout is None:
            self.wall_layout = QVBoxLayout(self.wall_container)
            self.wall_container.setLayout(self.wall_layout)

        # ============================================================
        # Додаємо пункт меню "Налаштування інтервалів"
        # ============================================================
        # Знаходимо меню "Прилади"
        menu_devices = self.ui.findChild(QMenu, "menu")
        if menu_devices:
            # Створюємо дію
            self.action_intervals = QAction("Налаштування інтервалів", self.ui)
            self.action_intervals.setObjectName("action_intervals")
            
            # Додаємо дію в меню перед "Заміна приладу" або в кінець
            # Шукаємо дію "butt_replace_device" щоб вставити перед нею
            replace_action = self.ui.findChild(QAction, "butt_replace_device")
            if replace_action:
                # Вставляємо перед "Заміна приладу"
                menu_devices.insertAction(replace_action, self.action_intervals)
                # Додаємо роздільник перед "Заміна приладу" (опціонально)
                # menu_devices.insertSeparator(replace_action)
            else:
                # Якщо "Заміна приладу" не знайдено, додаємо в кінець
                menu_devices.addAction(self.action_intervals)
            
            # Підключаємо сигнал
            self.action_intervals.triggered.connect(self.on_open_intervals)
        else:
            # Якщо меню не знайдено — створюємо його (запасний варіант)
            self.ui.textEdit.append("Увага: меню 'Прилади' не знайдено")

    def get_config_path(self):
        """Return the path to config/config.json."""
        #project_dir = os.path.dirname(os.path.abspath(__file__))
        project_dir = get_app_dir()
        config_dir = os.path.join(project_dir, "config")

        # Create config folder if it doesn't exist
        os.makedirs(config_dir, exist_ok=True)

        return os.path.join(config_dir, "settings.json")


    def load_config(self):
        """Load application configuration."""
        config_path = self.get_config_path()

        try:
            with open(config_path, "r", encoding="utf-8") as file:
                config = json.load(file)

        except (FileNotFoundError, json.JSONDecodeError):
            config = {}

        return config


    def save_config(self):
        """Save application configuration."""
        config_path = self.get_config_path()

        try:
            with open(config_path, "w", encoding="utf-8") as file:
                json.dump(
                    self.language_config,
                    file,
                    ensure_ascii=False,
                    indent=4
                )

        except OSError as error:
            print(f"Could not save configuration: {error}")

    def tr(self, key):
        """Get a translation for the current language."""
        return TRANSLATIONS[self.language].get(key, key)


    def change_language(self, language):
        """Switch languages and refresh the interface."""
        if language not in TRANSLATIONS:
            return

        # self.language = language
        if language == self.language:
            return

        self.language = language

        # Save selected language
        self.language_config["language"] = language
        self.save_config()
        self.update_language()


    def update_language(self):
        """Update all visible text after a language change."""

        # Main window title
        self.ui.setWindowTitle(self.tr("window_title"))

        if getattr(self, "db_window_instance", None):
            self.db_window_instance.update_language(self.language)

        # menu actions
        self.ui.menu.setTitle(self.tr("menu_devices"))
        self.ui.butt_search_dev.setText(self.tr("menu_find_devices"))
        self.ui.butt_system_start.setText(self.tr("menu_start_system"))
        self.ui.butt_system_stop_3.setText(self.tr("menu_stop_system"))
        self.ui.butt_replace_device.setText(self.tr("menu_device_replacement"))
        self.action_intervals.setText(self.tr("menu_intervals"))
        self.ui.menuLanguage.setTitle(self.tr("language_menu"))
        self.ui.menu_2.setTitle(self.tr("menu_database"))
        self.ui.open_bd.setText(self.tr("menu_open_database"))
        self.ui.menu_3.setTitle(self.tr("menu_info"))
        self.ui.open_about.setText(self.tr("menu_about_program"))
        self.ui.label_plc_ip.setText(self.tr("ip_plc"))
        self.ui.label_plc_port.setText(self.tr("port"))
        self.ui.connect_label.setText(self.tr("connect_label"))
        self.ui.plc_label.setText(self.tr("plc_label"))
        self.ui.bridge_label.setText(self.tr("bridge_label"))
        #self.ui.btn_connect_plc.setText(self.tr("connect_plc"))
        plc_active = getattr(self, "_plc_connection_requested", False)
        self.ui.btn_connect_plc.setText(
            self.tr("disconnect_plc") if plc_active else self.tr("connect_plc")
        )
        self.ui.actionLanguageEn.setText(self.tr("language_en"))
        self.ui.actionLanguagePl.setText(self.tr("language_pl"))
        self.ui.actionLanguageUk.setText(self.tr("language_uk"))
        

        # Show a checkmark beside the active language
        self.ui.actionLanguageUk.setChecked(self.language == "uk")
        self.ui.actionLanguageEn.setChecked(self.language == "en")
        self.ui.actionLanguagePl.setChecked(self.language == "pl")

        for card in self.cards_by_sn.values():
            card.retranslate_values()
            card.retranslate_ui()
        

        

    def _schedule_bridge_restart(self):
        """
        Планирует автоматический перезапуск ModBusBridgeService.

        Перезапуск разрешён ТОЛЬКО если оператор по-прежнему
        запрашивает активное соединение с PLC:

            self._plc_connection_requested == True

        Ручной Disconnect устанавливает этот флаг в False,
        поэтому после ручного отключения Bridge автоматически
        запускаться не будет.

        Для защиты от быстрого бесконечного цикла падений используется
        задержка 5 секунд между попытками запуска.

        Одновременно может существовать только один ожидающий
        таймер автоматического восстановления.
        """

        # ============================================================
        # 1. ПРОВЕРЯЕМ, НУЖНО ЛИ ВООБЩЕ ВОССТАНАВЛИВАТЬ BRIDGE
        # ============================================================

        if not getattr(
            self,
            "_plc_connection_requested",
            False
        ):
            return

        # ============================================================
        # 2. НЕ СОЗДАЁМ НЕСКОЛЬКО ТАЙМЕРОВ
        # ============================================================
        #
        # QProcess при аварии может сначала выдать errorOccurred,
        # а затем finished.
        #
        # Поэтому несколько обработчиков не должны создавать
        # несколько параллельных попыток запуска Bridge.
        # ============================================================

        if not hasattr(
            self,
            "_bridge_restart_timer"
        ):

            self._bridge_restart_timer = QTimer(
                self
            )

            self._bridge_restart_timer.setSingleShot(
                True
            )

            self._bridge_restart_timer.timeout.connect(
                self._restart_bridge_after_failure
            )

        if self._bridge_restart_timer.isActive():
            return

        # ============================================================
        # 3. ЗАПУСКАЕМ ОТЛОЖЕННУЮ ПОПЫТКУ
        # ============================================================

        self.ui.textEdit.append(
            (
                self.tr("bridge_reconnect")
            )
        )

        self._bridge_restart_timer.start(
            5000
        )


    def _restart_bridge_after_failure(self):
        """
        Выполняет одну попытку автоматического восстановления
        ModBusBridgeService после его аварийного завершения.

        Если запуск снова не удался, новая попытка планируется
        через _schedule_bridge_restart().

        Если Bridge успешно запущен, восстанавливаем локальное
        соединение Python -> Bridge.

        После успешного TCP reconnect существующий
        on_bridge_connected():

            - выполнит _resync_bridge_state();
            - запросит актуальный fullness;
            - восстановит контроль PLC из п.25.
        """

        # ============================================================
        # 1. ОПЕРАТОР МОГ ЗА ЭТИ 5 СЕКУНД НАЖАТЬ DISCONNECT
        # ============================================================

        if not getattr(
            self,
            "_plc_connection_requested",
            False
        ):

            return

        # ============================================================
        # 2. ЗАЩИТА ОТ ЗАПУСКА ВТОРОГО BRIDGE
        # ============================================================

        if self.bridge_process is not None:

            state = self.bridge_process.state()

            if state in (
                QProcess.ProcessState.Starting,
                QProcess.ProcessState.Running
            ):

                return

        # ============================================================
        # 3. БЕРЁМ ПАРАМЕТРЫ PLC
        # ============================================================
        #
        # Используем текущие значения интерфейса.
        #
        # Во время активного сеанса именно они являются параметрами,
        # с которыми был запущен Bridge.
        # ============================================================

        ip = self.plc_ip_edit.text().strip()
        port = self.plc_port_spin.value()

        # ============================================================
        # 4. ПОВТОРНО ПРОВЕРЯЕМ IP
        # ============================================================

        if not ip:

            self.ui.textEdit.append(
                (
                    # "[Bridge] Автоматичне відновлення неможливе: "
                    # "IP-адреса PLC порожня."
                    self.tr("ip_recover_empty")
                )
            )

            self._schedule_bridge_restart()
            return

        host = QHostAddress(
            ip
        )

        if host.protocol() != QHostAddress.IPv4Protocol:

            self.ui.textEdit.append(
                (
                    # "[Bridge] Автоматичне відновлення неможливе: "
                    # f"некоректна IPv4-адреса '{ip}'."
                    f"{self.tr("ip_recover_incorrect")} '{ip}'."
                )
            )

            self._schedule_bridge_restart()
            return

        # ============================================================
        # 5. ПЫТАЕМСЯ ЗАПУСТИТЬ BRIDGE
        # ============================================================

        self.ui.textEdit.append(
            # "[Bridge] Спроба автоматичного перезапуску..."
            self.tr("bridge_restarting")
        )

        if not self.start_bridge(
            ip,
            port
        ):

            # --------------------------------------------------------
            # Bridge не запустился.
            #
            # Сеанс НЕ отменяем.
            # Через 5 секунд пробуем снова.
            # --------------------------------------------------------

            self.ui.textEdit.append(
                (
                    # "[Bridge] Автоматичний перезапуск "
                    # "не вдався."
                    self.tr("bridge_restart_failed")
                )
            )

            self._schedule_bridge_restart()
            return

        # ============================================================
        # 6. ПРОЦЕСС УСПЕШНО ВОССТАНОВЛЕН
        # ============================================================

        self.ui.textEdit.append(
            #"[Bridge] Процес автоматично відновлено."
            self.tr("bridge_process_recovered")
        )

        # ============================================================
        # 7. ВОССТАНАВЛИВАЕМ PYTHON -> BRIDGE
        # ============================================================
        #
        # Внутренний reconnect ModBusBridgeClient мог уже ожидать
        # появления TCP-сервера.
        #
        # Дополнительный connect_to_bridge() здесь нужен также для
        # сценария, когда предыдущий процесс вообще не успел
        # установить TCP-соединение.
        # ============================================================

        try:

            if not self.modbus_client.is_connected():

                self.modbus_client.connect_to_bridge()

        except Exception as e:

            # --------------------------------------------------------
            # Сам процесс уже работает.
            #
            # Ошибка непосредственной попытки TCP-подключения
            # не является причиной снова перезапускать процесс:
            # ModBusBridgeClient продолжит собственный reconnect.
            # --------------------------------------------------------

            self.ui.textEdit.append(
                (
                    # "[Bridge] Процес відновлено, але "
                    # "TCP-з'єднання поки не встановлено: "
                    # f"{e}"
                    f"{self.tr("bridge_tcp_disconnected")} {e}"
                )
            )



    def start_bridge(self, plc_ip: str, plc_port: int) -> bool:
        """
        Запускає ModBusBridgeService.exe через QProcess.
        
        Вхід:
            plc_ip - IP-адреса ПЛК (рядок)
            plc_port - порт ПЛК (int)
        
        Вихід:
            True - якщо процес успішно запущено
            False - якщо сталася помилка
        """
        # --------------------------------------------------------------------
        # 1. Якщо процес вже запущений — не створюємо новий
        # --------------------------------------------------------------------
        if self.bridge_process is not None:
            state = self.bridge_process.state()
            if state == QProcess.ProcessState.Running or state == QProcess.ProcessState.Starting:
                self.ui.textEdit.append(self.tr("bridge_already_started"))
                return False
        
        # --------------------------------------------------------------------
        # 2. Перевіряємо наявність виконуваного файлу
        # --------------------------------------------------------------------
        #executable = os.path.join("ModBusBridgeService_Runtime", "ModBusBridgeService.exe")
        executable = os.path.abspath(os.path.join("ModBusBridgeService_Runtime", "ModBusBridgeService.exe"))
        if not os.path.exists(executable):
            self.ui.textEdit.append(f"{self.tr("error")}: {self.tr("file")} {executable} {self.tr("not_found")}")
            return False
        
        # --------------------------------------------------------------------
        # 3. Формуємо аргументи командного рядка
        # --------------------------------------------------------------------
        args = [str(plc_ip), str(plc_port)]
        
        self.ui.textEdit.append(f"{self.tr("plc_start")} {executable} {self.tr("plc_arg")} {args}")

        # Завершуємо залишені попередніми сеансами екземпляри Bridge
        # (аварійне закриття Python, Stop в IDE). Інакше новий Bridge
        # не зможе відкрити порт 12345, а Python підключиться до старого.
        if self.bridge_process is None:
            try:
                subprocess.run(
                    ["taskkill", "/F", "/IM", "ModBusBridgeService.exe"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    timeout=5
                )
                time.sleep(0.5)        # дати Windows звільнити порт
            except Exception:
                pass
        
        # --------------------------------------------------------------------
        # 4. Створюємо та налаштовуємо QProcess
        # --------------------------------------------------------------------
        self.bridge_process = QProcess(self)
        self.bridge_process.setProgram(executable)
        self.bridge_process.setArguments(args)
        
        # --------------------------------------------------------------------
        # 5. Підключаємо сигнали
        # --------------------------------------------------------------------
        self.bridge_process.started.connect(self.on_bridge_started)
        self.bridge_process.finished.connect(self.on_bridge_finished)
        self.bridge_process.errorOccurred.connect(self.on_bridge_error)
        self.bridge_process.readyReadStandardOutput.connect(self.on_bridge_stdout)
        self.bridge_process.readyReadStandardError.connect(self.on_bridge_stderr)
        #self.bridge_process.setWorkingDirectory(os.path.abspath("ModBusBridgeService_Runtime"))
        logs_dir = os.path.abspath("logs")
        os.makedirs(logs_dir, exist_ok=True)
        self.bridge_process.setWorkingDirectory(logs_dir)
        
        # --------------------------------------------------------------------
        # 6. Запускаємо процес
        # --------------------------------------------------------------------
        self.bridge_process.start()
        
        # --------------------------------------------------------------------
        # 7. Чекаємо, поки процес запуститься (неблокуюче очікування)
        # --------------------------------------------------------------------
        if not self.bridge_process.waitForStarted(3000):
            self.ui.textEdit.append(self.tr("bridge_start_error"))
            self.bridge_process = None
            return False
        
        # Bridge при зайнятому порту 12345 завершується одразу (код 2).
        # Чекаємо до 1,5 с: якщо процес уже завершився, до порту
        # не підключаємось — інакше з'єднаємося з чужою програмою.
        process = self.bridge_process        # on_bridge_finished обнулить атрибут
        if process.waitForFinished(1500):
            return False
        
        self.ui.textEdit.append(self.tr("bridge_started_success"))
        return True


    def stop_bridge(self):
        """
        Зупиняє ModBusBridgeService.exe.
        """
        if self.bridge_process is None:
            return
        
        state = self.bridge_process.state()
        if state == QProcess.ProcessState.NotRunning:
            self.ui.textEdit.append(self.tr("bridge_already_stopped"))
            self.bridge_process = None
            return
        
        self.ui.textEdit.append(self.tr("bridge_stopping"))
        
        # Відправляємо сигнал завершення
        self.bridge_process.terminate()
        
        # Чекаємо 3 секунди
        if not self.bridge_process.waitForFinished(3000):
            # Якщо не завершився — примусово завершуємо
            self.ui.textEdit.append(self.tr("bridge_emergency_exit"))
            self.bridge_process.kill()
            self.bridge_process.waitForFinished(1000)
        
        self.ui.textEdit.append(self.tr("bridge_stopped"))
        self.bridge_process = None


    def on_bridge_started(self):
        """
        Обробник сигналу started — процес C++ запущено.
        """
        self.ui.textEdit.append(self.tr("bridge_started"))



    def on_bridge_finished(
        self,
        exit_code,
        exit_status
    ):
        """
        Обрабатывает завершение процесса ModBusBridgeService.

        Есть два принципиально разных случая:

            1. Оператор сам отключил PLC.
            _plc_connection_requested == False

            Автоматический restart НЕ выполняется.

            2. Активный PLC-сеанс был запрошен, но Bridge завершился.
            _plc_connection_requested == True

            Сеанс сохраняется и Bridge автоматически
            перезапускается.

        ВАЖНО:

        Здесь НЕ вызываем modbus_client.disconnect() при аварии.

        disconnect() является намеренным отключением клиента
        и запрещает его автоматический reconnect.
        """

        # ============================================================
        # 1. ФОРМИРУЕМ ПРИЧИНУ ЗАВЕРШЕНИЯ
        # ============================================================

        status_text = (
            self.tr("bridge_normal")
            if exit_status == QProcess.ExitStatus.NormalExit
            else self.tr("bridge_faulty")
        )

        self.ui.textEdit.append(
            (
                f"{self.tr("bridge_process_end")} {exit_code} ({status_text})"
            )
        )

        # ============================================================
        # 2. ЭТОТ QPROCESS БОЛЬШЕ НЕ РАБОТАЕТ
        # ============================================================

        self.bridge_process = None
        if exit_code == 2:
            # Bridge не відкрив порт 12345 — його тримає інша програма.
            self.ui.textEdit.append(self.tr("bridge_port_busy"))
            self._plc_connection_requested = False
            # Клієнт міг підключитися до чужої програми на 12345.
            # disconnect() — навмисне відключення: автоперепідключення не буде.
            try:
                self.modbus_client.disconnect()
            except Exception:
                pass
            
            self.update_plc_indicators(plc_connected=False, bridge_connected=False)
            if self.btn_connect_plc is not None:
                self.btn_connect_plc.setText(self.tr("connect_plc"))
            return

        # ============================================================
        # 3. СОСТОЯНИЕ PLC БОЛЬШЕ НЕ ПОДТВЕРЖДЕНО
        # ============================================================

        self.update_plc_indicators(
            plc_connected=False,
            bridge_connected=False
        )

        # ============================================================
        # 4. ПРОВЕРЯЕМ НАМЕРЕНИЕ ОПЕРАТОРА
        # ============================================================

        connection_requested = getattr(
            self,
            "_plc_connection_requested",
            False
        )

        # ============================================================
        # 5. РУЧНОЕ / ШТАТНОЕ ОТКЛЮЧЕНИЕ
        # ============================================================
        #
        # on_connect_plc_clicked() ДО stop_bridge()
        # устанавливает _plc_connection_requested=False.
        #
        # Поэтому finished от terminate()/kill() не сможет
        # случайно снова запустить Bridge.
        # ============================================================

        if not connection_requested:

            if self.btn_connect_plc is not None:

                self.btn_connect_plc.setText(
                    self.tr("connect_plc")
                )

            return

        # ============================================================
        # 6. НЕОЖИДАННОЕ ЗАВЕРШЕНИЕ
        # ============================================================

        self.ui.textEdit.append(
            (
                # "[Bridge] Процес завершився під час "
                # "активного PLC-сеансу."
                self.tr("bridge_ended_during_active")
            )
        )

        if self.btn_connect_plc is not None:

            self.btn_connect_plc.setText(
                self.tr("disconnect_plc")
            )

        # ============================================================
        # 7. НЕ ОТКЛЮЧАЕМ ModBusBridgeClient
        # ============================================================
        #
        # Его reconnect-механизм должен оставаться разрешённым.
        # После появления нового Bridge он сможет восстановить
        # TCP-соединение.
        # ============================================================

        # ============================================================
        # 8. ПЛАНИРУЕМ ПЕРЕЗАПУСК
        # ============================================================

        self._schedule_bridge_restart()



    def on_bridge_error(self, error):
        """
        Обрабатывает QProcess.errorOccurred.

        Метод НЕ отменяет активный PLC-сеанс.

        Основной автоматический restart после падения выполняется
        через on_bridge_finished().

        Исключение — FailedToStart:
        процесс вообще не стартовал, поэтому отдельно планируем
        следующую попытку запуска.
        """

        # ============================================================
        # 1. ПРЕОБРАЗУЕМ QPROCESS ERROR В ТЕКСТ
        # ============================================================

        error_map = {
            QProcess.ProcessError.FailedToStart:
                # "Не вдалося запустити процес",
                self.tr("bridge_error_ui_1"),

            QProcess.ProcessError.Crashed:
                # "Процес аварійно завершився",
                self.tr("bridge_error_ui_2"),

            QProcess.ProcessError.Timedout:
                # "Таймаут під час очікування",
                self.tr("bridge_error_ui_3"),

            QProcess.ProcessError.WriteError:
                # "Помилка запису в процес",
                self.tr("bridge_error_ui_4"),

            QProcess.ProcessError.ReadError:
                # "Помилка читання з процес",
                self.tr("bridge_error_ui_5"),

            QProcess.ProcessError.UnknownError:
                # "Невідома помилка"
                self.tr("bridge_error_ui_6")
        }

        error_text = error_map.get(
            error,
            f"{self.tr("error")} {error}"
        )

        self.ui.textEdit.append(
            f"[Bridge] {error_text}"
        )

        # ============================================================
        # 2. СОСТОЯНИЕ СВЯЗИ СЧИТАЕМ НЕПОДТВЕРЖДЁННЫМ
        # ============================================================

        self.update_plc_indicators(
            plc_connected=False,
            bridge_connected=False
        )

        # ============================================================
        # 3. НЕ СБРАСЫВАЕМ _plc_connection_requested
        # ============================================================
        #
        # Это принципиальное отличие от старой реализации.
        #
        # Ошибка процесса не означает, что оператор запросил
        # отключение системы.
        # ============================================================

        connection_requested = getattr(
            self,
            "_plc_connection_requested",
            False
        )

        if not connection_requested:
            return

        if self.btn_connect_plc is not None:

            self.btn_connect_plc.setText(
                self.tr("disconnect_plc")
            )

        # ============================================================
        # 4. FAILED TO START
        # ============================================================
        #
        # Если процесс вообще не смог стартовать, finished()
        # может не дать нам обычный путь восстановления.
        #
        # Поэтому планируем следующую попытку здесь.
        # ============================================================

        if error == QProcess.ProcessError.FailedToStart:

            self.bridge_process = None

            self._schedule_bridge_restart()

            return

        # ============================================================
        # 5. CRASHED
        # ============================================================
        #
        # Ничего больше здесь не делаем.
        #
        # finished() очистит bridge_process и поставит restart.
        #
        # Это предотвращает двойной restart одного и того же
        # аварийного процесса.
        # ============================================================


    def on_bridge_stdout(self):
        """
        Обробник сигналу readyReadStandardOutput — вивід stdout від C++.
        """
        if self.bridge_process is None:
            return
        data = self.bridge_process.readAllStandardOutput()
        text = data.data().decode('utf-8', errors='replace').strip()
        if text:
            self.ui.textEdit.append(f"[Bridge stdout] {text}")


    def on_bridge_stderr(self):
        """
        Обробник сигналу readyReadStandardError — вивід stderr від C++.
        """
        if self.bridge_process is None:
            return
        data = self.bridge_process.readAllStandardError()
        text = data.data().decode('utf-8', errors='replace').strip()
        if text:
            self.ui.textEdit.append(f"[Bridge stderr] {text}")



    def update_plc_indicators(self, plc_connected: bool, bridge_connected: bool):
        """
        Оновлює кольорові індикатори стану підключення до ПЛК та Bridge.
        
        Вхід:
            plc_connected   - True, якщо C++ підключений до ПЛК
            bridge_connected - True, якщо Python підключений до C++ (локальний сокет)
        """
        # --------------------------------------------------------------------
        # Індикатор PLC (підключення C++ → ПЛК)
        # --------------------------------------------------------------------
        if plc_connected:
            self.indicator_plc.setStyleSheet(
                "background-color: #4CAF50; border-radius: 5px; min-width: 16px; min-height: 16px;"
            )
            # self.indicator_plc.setToolTip("PLC підключено")
            self.indicator_plc.setToolTip(self.tr("plc_ui_indicator_1"))
        else:
            self.indicator_plc.setStyleSheet(
                "background-color: #f44336; border-radius: 5px; min-width: 16px; min-height: 16px;"
            )
            #self.indicator_plc.setToolTip("PLC не підключено")
            self.indicator_plc.setToolTip(self.tr("plc_ui_indicator_2"))

        # --------------------------------------------------------------------
        # Індикатор Bridge (підключення Python → C++)
        # --------------------------------------------------------------------
        if bridge_connected:
            self.indicator_bridge.setStyleSheet(
                "background-color: #4CAF50; border-radius: 5px; min-width: 16px; min-height: 16px;"
            )
            # self.indicator_bridge.setToolTip("З'єднання з Bridge встановлено")
            self.indicator_bridge.setToolTip(self.tr("bridge_ui_indicator_1"))
        else:
            self.indicator_bridge.setStyleSheet(
                "background-color: #f44336; border-radius: 5px; min-width: 16px; min-height: 16px;"
            )
            #self.indicator_bridge.setToolTip("З'єднання з Bridge відсутнє")
            self.indicator_bridge.setToolTip(self.tr("bridge_ui_indicator_2"))



    def on_open_intervals(self):
        """
        Відкриває діалог налаштування інтервалів.

        Якщо оператор змінює тривалість спектрального циклу,
        історія динамічного алгоритму Tc скидається.

        Причина:
        K_F та K_Tc за алгоритмом обчислюються за T першого циклу
        і надалі є константними. Після зміни T стара історія
        математично більше не відповідає новому циклу.

        Після зміни інтервалу наступний завершений спектральний
        результат для групи A буде розглядатися як нова
        "перша година" Tc.
        """

        from dialogs.intervals_dialog import IntervalsDialog

        dialog = IntervalsDialog(self)

        if dialog.exec() == QDialog.Accepted:

            # ========================================================
            # 1. ЗБЕРІГАЄМО СТАРЕ ЗНАЧЕННЯ ЧАСУ СПЕКТРА
            # ========================================================

            old_spectrum_time = getattr(
                self,
                "spectrum_accumulation_time",
                3600
            )

            # ========================================================
            # 2. ОТРИМУЄМО НОВІ ЗНАЧЕННЯ
            # ========================================================

            new_spectrum_time = dialog.get_spectrum_time()
            #new_spectrum_time = 3600

            self.spectrum_accumulation_time = new_spectrum_time
            self.db_write_interval = dialog.get_db_interval()
            self.zb_send_interval = dialog.get_zb_interval()
            self.cz_send_interval = dialog.get_cz_interval()

            self.cistern_save_interval = (
                dialog.get_cistern_save_interval()
            )

            self.wall_save_interval = (
                dialog.get_wall_save_interval()
            )

            # ========================================================
            # 3. ЯКЩО T ЗМІНИВСЯ — СКИДАЄМО ІСТОРІЮ Tc
            # ========================================================
            #
            # Сам поточний спектральний цикл тут НЕ скидаємо.
            #
            # За погодженою логікою новий spectrum_accumulation_time
            # застосовується до поточного циклу одразу.
            #
            # Але його результат уже стане новим першим циклом
            # для динамічної історії Tc.

            spectrum_time_changed = (
                new_spectrum_time != old_spectrum_time
            )

            if spectrum_time_changed:

                reset_count = 0

                for card in self.cards_by_sn.values():

                    if not isinstance(
                        card,
                        DeviceCardBarrel
                    ):
                        continue

                    card.clear_history()
                    reset_count += 1

                # self.ui.textEdit.append(
                #     "Змінено час накопичення спектру: "
                #     "історію динамічного розрахунку Tc "
                #     f"скинуто для {reset_count} цистерн."
                # )
                self.ui.textEdit.append( f"{self.tr("intervals_acc_time_changed")} ({reset_count}).")

            # ========================================================
            # 4. ЗАСТОСОВУЄМО ІНТЕРВАЛИ ДО БД
            # ========================================================

            if hasattr(self, "db_manager"):
                self.db_manager.set_cistern_save_interval(
                    self.cistern_save_interval
                )

                self.db_manager.set_wall_save_interval(
                    self.wall_save_interval
                )

            self.language_config["cistern_save_interval"] = int(self.cistern_save_interval)
            self.language_config["wall_save_interval"] = int(self.wall_save_interval)
            self.save_config()

            # ========================================================
            # 5. ЛОГ
            # ========================================================

            self.ui.textEdit.append(
                f"{self.tr("intervals_saved")} "
                # f"спектр={self.spectrum_accumulation_time}с, "
                # f"ZB={self.zb_send_interval}с, "
                # f"CZ={self.cz_send_interval}с, "
                # f"БД={self.db_write_interval}хв, "
                # f"збереження цистерн="
                # f"{self.cistern_save_interval}с, "
                # f"збереження приміщення="
                # f"{self.wall_save_interval}с"
            )


    def db_window(self):
        """
        Вивід вікна для бази даних
        """
        from database.db_view_window import DBViewWindow
        self.db_window_instance = DBViewWindow(self.db_manager, self.ui, language=self.language)
        self.db_window_instance.resize(1200, 800)
        self.db_window_instance.show()

    def show_about(self):
        """
            Вивід вікна "Про програму"
        """
        #ui_path = resource_path("_UI/about_dialog.ui")

        loader = QUiLoader()
        ui_file = QFile("_UI/about_dialog.ui")
        dialog = loader.load(ui_file)

        if dialog is None:
            raise RuntimeError(f"Failed to load About dialog: {ui_file}")
        
        dialog.setWindowTitle(self.tr("about_dialog_title"))

        labels = {
            "label": "about_app_name",
            "label_2": "about_version",
            "label_3": "about_copyright",
            "label_4": "about_oss_intro",
        }
        for object_name, key in labels.items():
            label = dialog.findChild(QLabel, object_name)
            if label:
                label.setText(self.tr(key))

        dialog.dialogClose.clicked.connect(dialog.close)

        dialog.exec()

    def setup_device_manager(self):
        """
            Создаём поток ,переносим туда DeviceManager и запускаем поток
        """
        self.device_manager_thread = QThread()     
        # self.device_manager = DeviceManager()  
        self.device_manager = DeviceManager(self.db_manager, self.tr)   
        self.device_manager.moveToThread(self.device_manager_thread)
        self.device_manager_thread.finished.connect(self.device_manager.deleteLater)
        self.device_manager_thread.start()        

    def setup_connections(self):
        """
            Связываем кнопки интерфейса с методами DeviceManager и сигналы с обработчиками
        """ 

        # Сигнал старта поиска приборов
        self.butt_search_dev = self.ui.findChild(QAction, "butt_search_dev") 

        self.butt_search_dev.triggered.connect(self.on_search_devices)
        self.search_devices.connect(self.device_manager.find_rpii_ports)
        
        # Сигнал старта опроса приборов
        self.butt_system_start = self.ui.findChild(QAction, "butt_system_start")        
        self.butt_system_start.triggered.connect(self.start_polling_and_test_system)

        self.start_polling.connect(self.device_manager.dispatch_poll_step) 

        # Зупинка системи
        self.butt_system_stop = self.ui.findChild(QAction, "butt_system_stop_3")        
        self.butt_system_stop.triggered.connect(self.stop_system)

        # Сигнал виводу вікна для бази даних
        self.butt_db_window = self.ui.findChild(QAction, "open_bd")
        self.butt_db_window.triggered.connect(self.db_window) 

        # Сигнал передачи данных по цистернам в DeviceManager
        self.sync_cisterns_to_manager.connect(self.device_manager.set_cistern_states)      

        # сигналы DeviceManager 
        # сигнал для вывода текстовой информации
        self.device_manager.device_info.connect(self.on_show_info, Qt.ConnectionType.QueuedConnection)

        # сигнал для вывода найденных девайсов
        self.device_manager.device_found.connect(self.on_devices_updated, Qt.ConnectionType.QueuedConnection)   

        # Общий сигнал для вывода ошибок
        self.device_manager.device_error.connect(self.on_objects_error, Qt.ConnectionType.QueuedConnection)  

        # Тестовый сигнал для отработки опроса приборов
        self.device_manager.device_response.connect(self.on_device_packet, Qt.ConnectionType.QueuedConnection) 

        # сигнал для информирования о состоянии связи
        self.device_manager.device_connection_status.connect(self.on_device_connection_status, Qt.ConnectionType.QueuedConnection)

        # Сигнал обновления ПАЕД в DeviceManager
        self.device_manager.update_device_paed.connect(self.device_manager.set_device_paed)

        self.device_manager.system_event.connect(self.on_system_event)

        # Сигнал пропажи прибора
        self.device_manager.device_missing.connect(self.on_device_missing)

        # Пункт меню замены прибора
        self.butt_replace_device = self.ui.findChild(QAction, "butt_replace_device")
        self.butt_replace_device.setEnabled(True)
        if self.butt_replace_device:
            self.butt_replace_device.triggered.connect(self.open_replace_dialog)

        # Кнопка подключения к PLC
        self.btn_connect_plc.clicked.connect(self.on_connect_plc_clicked)

        # Кнопка підключення до вікна "Про програму"
        self.open_about = self.ui.findChild(QAction, "open_about")
        if self.open_about:
            self.open_about.triggered.connect(self.show_about)

        # --------------------------------------------------------------------
        # Сигналы ModBusBridgeClient
        # --------------------------------------------------------------------
        if hasattr(self, 'modbus_client') and self.modbus_client is not None:
            self.modbus_client.connected.connect(self.on_bridge_connected)
            self.modbus_client.disconnected.connect(self.on_bridge_disconnected)
            self.modbus_client.dataReceived.connect(self.on_bridge_data_received)
            self.modbus_client.errorOccurred.connect(self.on_bridge_error_message)
            self.modbus_client.logMessage.connect(self.on_bridge_log_message)
        else:
            self.ui.textEdit.append(self.tr("bridge_not_created"))


        self.spectrum_cycle_finished.connect(self.device_manager.finish_spectrum_cycle, Qt.ConnectionType.QueuedConnection )



    def on_connect_plc_clicked(self):
        """
        Обрабатывает кнопку Connect PLC / Disconnect PLC.

        CONNECT:
            - пользователь запрашивает постоянный PLC-сеанс;
            - запускается Bridge;
            - устанавливается Python -> Bridge;
            - последующие аварии Bridge восстанавливаются автоматически.

        DISCONNECT:
            - пользователь явно отменяет PLC-сеанс;
            - автоматический restart запрещается;
            - ожидающий restart отменяется;
            - Python отключается от Bridge;
            - Bridge завершается.
        """

        # ============================================================
        # 1. ОПРЕДЕЛЯЕМ ТЕКУЩЕЕ СОСТОЯНИЕ СЕАНСА
        # ============================================================

        connection_requested = getattr(
            self,
            "_plc_connection_requested",
            False
        )

        bridge_process_running = False

        if self.bridge_process is not None:

            bridge_process_running = (
                self.bridge_process.state()
                in (
                    QProcess.ProcessState.Starting,
                    QProcess.ProcessState.Running
                )
            )

        bridge_socket_connected = (
            self.modbus_client is not None
            and self.modbus_client.is_connected()
        )

        # ============================================================
        # 2. DISCONNECT
        # ============================================================

        if (
            connection_requested
            or bridge_process_running
            or bridge_socket_connected
        ):

            self.ui.textEdit.append(
                self.tr("plc_disconnecting")
            )

            # --------------------------------------------------------
            # САМОЕ ВАЖНОЕ:
            #
            # сначала отменяем намерение поддерживать соединение.
            #
            # После этого ни finished(), ни errorOccurred,
            # ни отложенный restart не смогут восстановить Bridge.
            # --------------------------------------------------------

            self._plc_connection_requested = False

            # --------------------------------------------------------
            # Отменяем уже запланированный restart.
            # --------------------------------------------------------

            restart_timer = getattr(
                self,
                "_bridge_restart_timer",
                None
            )

            if (
                restart_timer is not None
                and restart_timer.isActive()
            ):

                restart_timer.stop()

            # --------------------------------------------------------
            # Намеренно отключаем Python -> Bridge.
            # --------------------------------------------------------

            if self.modbus_client is not None:

                try:

                    self.modbus_client.disconnect()

                except Exception as e:

                    self.ui.textEdit.append(
                        (
                            f"{self.tr("bridge_disconnect_error")} {e}"
                        )
                    )

            # --------------------------------------------------------
            # Останавливаем Bridge.
            # --------------------------------------------------------

            try:

                self.stop_bridge()

            except Exception as e:

                self.ui.textEdit.append(
                    (
                        f"{self.tr("bridge_stop_error")} {e}"
                    )
                )

            # --------------------------------------------------------
            # Состояние GUI.
            # --------------------------------------------------------

            self.update_plc_indicators(
                plc_connected=False,
                bridge_connected=False
            )

            self.btn_connect_plc.setText(
                self.tr("connect_plc")
            )

            self.ui.textEdit.append(
                self.tr("plc_disconnected")
            )

            return

        # ============================================================
        # 3. CONNECT
        # ============================================================

        ip = self.plc_ip_edit.text().strip()
        port = self.plc_port_spin.value()

        # ============================================================
        # 4. ПРОВЕРЯЕМ IP
        # ============================================================

        if not ip:

            self.ui.textEdit.append(
                self.tr("ip_empty")
            )

            return

        host = QHostAddress(
            ip
        )

        if host.protocol() != QHostAddress.IPv4Protocol:

            self.ui.textEdit.append(
                (
                    f"{self.tr("error")} '{ip}' {self.tr("ip_incorrect")}"
                )
            )

            return

        self.language_config["plc_ip"] = ip
        self.language_config["plc_port"] = port
        self.save_config()


        # ============================================================
        # 5. ФИКСИРУЕМ НАМЕРЕНИЕ ОПЕРАТОРА
        # ============================================================

        self._plc_connection_requested = True

        self.btn_connect_plc.setText(
            self.tr("disconnect_plc")
        )

        self.ui.textEdit.append(
            f"{self.tr("plc_connected")} {ip}:{port}"
        )

        # ============================================================
        # 6. ЗАПУСКАЕМ BRIDGE
        # ============================================================

        if not self.start_bridge(
            ip,
            port
        ):

            # --------------------------------------------------------
            # В п.26 это больше НЕ является окончанием сеанса.
            #
            # Пользователь запросил связь с PLC.
            # Поэтому продолжаем попытки автоматически.
            # --------------------------------------------------------
            # Порт 12345 зайнятий іншою програмою (Bridge вийшов з кодом 2):
            # on_bridge_finished() уже повідомив оператора й скасував сеанс.
            if not getattr(self, "_plc_connection_requested", False):
                return

            self.ui.textEdit.append(
                (
                    self.tr("bridge_started_fail")
                )
            )

            self.update_plc_indicators(
                plc_connected=False,
                bridge_connected=False
            )

            self._schedule_bridge_restart()

            return

        # ============================================================
        # 7. ПОДКЛЮЧАЕМ PYTHON К BRIDGE
        # ============================================================

        # self.ui.textEdit.append(
        #     self.tr("bridge_connect_try")
        # )

        # max_attempts = 3
        # attempt = 0
        # connected = False

        # while attempt < max_attempts:

        #     attempt += 1

        #     self.ui.textEdit.append(
        #         (
        #             f"[Bridge] {self.tr("bridge_try")} {attempt} "
        #             f"{self.tr("from")} {max_attempts}..."
        #         )
        #     )

        #     if self.modbus_client.connect_to_bridge():

        #         connected = True
        #         break

        #     if attempt < max_attempts:

        #         time.sleep(
        #             1
        #         )

        # # ============================================================
        # # 8. РЕЗУЛЬТАТ ПЕРВИЧНОГО TCP-ПОДКЛЮЧЕНИЯ
        # # ============================================================

        # if connected:

        #     self.ui.textEdit.append(
        #         self.tr("bridge_connected")
        #     )

        #     # connected дополнительно вызовет on_bridge_connected().

        # else:

        #     self.ui.textEdit.append(
        #         (
        #             self.tr("bridge_connection_fail")
        #         )
        #     )

        #     self.update_plc_indicators(
        #         plc_connected=False,
        #         bridge_connected=False
        #     )
        self.ui.textEdit.append(
            self.tr("bridge_connect_try")
        )

        if self.modbus_client.connect_to_bridge():
            self.ui.textEdit.append(
                self.tr("bridge_connected")
            )
            # connected додатково викличе on_bridge_connected().
        else:
            self.ui.textEdit.append(
                self.tr("bridge_reconnect_background")
            )
            self.update_plc_indicators(
                plc_connected=False,
                bridge_connected=False
            )



    def on_bridge_connected(self):
        """
        Обрабатывает установление TCP-соединения Python -> Bridge.

        ВАЖНО:

        Соединение с Bridge ещё НЕ означает, что Bridge подключён к PLC.

        PLC считается доступным только после получения свежих
        результатов чтения fullness.
        """
        self._bridge_offline_notified = False
        self._plc_connection_requested = True

        if self.btn_connect_plc is not None:

            self.btn_connect_plc.setText(
                self.tr("disconnect_plc")
            )

        self.ui.textEdit.append(
            self.tr("bridge_connection_established")
        )

        # ============================================================
        # 1. BRIDGE ДОСТУПЕН, PLC ПОКА НЕ ПОДТВЕРЖДЁН
        # ============================================================

        self.update_plc_indicators(
            plc_connected=False,
            bridge_connected=True
        )

        # ============================================================
        # 2. СОЗДАЁМ МОНИТОР АКТУАЛЬНОСТИ PLC
        # ============================================================

        # if not hasattr(
        #     self,
        #     "_plc_fullness_last_seen"
        # ):

        #     self._plc_fullness_last_seen = {}

        # Нове підключення: дані попереднього сеансу (інший порт/IP,
        # попередній запуск Bridge) не можуть підтверджувати зв'язок з PLC.
        self._plc_fullness_last_seen = {}

        self._plc_stale_positions = set(
            range(1, 10)
        )

        if not hasattr(
            self,
            "_plc_fullness_monitor_timer"
        ):

            self._plc_fullness_monitor_timer = QTimer(
                self
            )

            self._plc_fullness_monitor_timer.setInterval(
                10000
            )

            self._plc_fullness_monitor_timer.timeout.connect(
                self._check_plc_fullness_timeout
            )

        if not self._plc_fullness_monitor_timer.isActive():

            self._plc_fullness_monitor_timer.start()

        # ============================================================
        # 3. ДО ПЕРВОГО ОТВЕТА PLC FULLNESS НЕДОСТОВЕРНА
        # ============================================================

        unknown_states = {
            position: None
            for position in range(1, 10)
        }

        self.sync_cisterns_to_manager.emit(
            unknown_states
        )

        # ============================================================
        # 4. РЕСИНХРОНИЗИРУЕМ PYTHON -> BRIDGE
        # ============================================================

        self._resync_bridge_state()

        # ============================================================
        # 5. ПРОСИМ НЕМЕДЛЕННО ПРОЧИТАТЬ FULLNESS
        # ============================================================
        #
        # Не ждём до 20 секунд очередного периодического цикла Bridge.
        # ============================================================

        try:

            if not self.modbus_client.request_fullness():

                self.ui.textEdit.append(
                    (
                        self.tr("plc_fullness_initial_failed")
                    )
                )

        except Exception as e:

            self.ui.textEdit.append(
                (
                    f"{self.tr("plc_fullness_initial_error")} {e}"
                )
            )


    def on_bridge_disconnected(self):
        """
        Обрабатывает разрыв TCP-соединения Python -> Bridge.

        Различаются две ситуации:

            1. Ручное отключение пользователя.
            В этом случае соединение не "потеряно" —
            пользователь сам нажал Disconnect PLC.

            2. Неожиданный обрыв связи.
            В этом случае активный сеанс остаётся запрошенным,
            а ModBusBridgeClient продолжает автоматический reconnect.

        Состояние PLC при потере Bridge также считается
        неподтверждённым/отключённым.
        """

        # ============================================================
        # 1. ПРОВЕРЯЕМ, ХОЧЕТ ЛИ ПОЛЬЗОВАТЕЛЬ СОХРАНЯТЬ СОЕДИНЕНИЕ
        # ============================================================
        #
        # Перед ручным Disconnect в on_connect_plc_clicked()
        # устанавливается:
        #
        #     self._plc_connection_requested = False
        #
        # При неожиданном обрыве этот флаг остаётся True.
        # ============================================================

        connection_requested = getattr(
            self,
            "_plc_connection_requested",
            False
        )

        # ============================================================
        # 2. СБРАСЫВАЕМ ИНДИКАТОРЫ
        # ============================================================
        #
        # TCP-соединения Python -> Bridge сейчас нет.
        #
        # Следовательно:
        #
        #     Bridge = disconnected
        #     PLC    = не подтверждён
        # ============================================================

        self.update_plc_indicators(
            plc_connected=False,
            bridge_connected=False
        )

        # ============================================================
        # 3. НЕОЖИДАННЫЙ ОБРЫВ
        # ============================================================

        if connection_requested:

            self.ui.textEdit.append(
                self.tr("bridge_connection_lost")
            )

            self.btn_connect_plc.setText(
                self.tr("disconnect_plc")
            )

            self.ui.textEdit.append(
                self.tr("bridge_connection_waiting")
            )

            return

        # ============================================================
        # 4. РУЧНОЕ ОТКЛЮЧЕНИЕ
        # ============================================================

        self.ui.textEdit.append(
            self.tr("bridge_disconnected")
        )

        self.btn_connect_plc.setText(
            self.tr("connect_plc")
        )




    def on_bridge_data_received(self, data):
        """
        Обрабатывает ответы ModBusBridgeService.

        Для type == "read" принимаются состояния fullness ZB1...ZB9.

        Каждый успешно подтверждённый ZB получает собственную
        отметку времени актуальности.

        Отсутствующий ZB:
            - НЕ становится empty;
            - старое физическое состояние сохраняется;
            - в DeviceManager передаётся None;
            - спектральный режим для него блокируется.
        """

        try:

            # ============================================================
            # 1. КОРНЕВОЙ ОБЪЕКТ
            # ============================================================

            if not isinstance(data, dict):

                self.ui.textEdit.append(
                    self.tr("bridge_error_format")
                )

                return

            # ============================================================
            # 2. ТИП СООБЩЕНИЯ
            # ============================================================

            msg_type = data.get(
                "type",
                "unknown"
            )

            if msg_type != "read":

                if getattr(
                    self,
                    "bridge_debug_mode",
                    False
                ):

                    self.ui.textEdit.append(
                        (
                            # "[Bridge] Отримано повідомлення "
                            # f"типу '{msg_type}'"
                            f"{self.tr("bridge_received_message")} '{msg_type}'"
                        )
                    )

                return

            # ============================================================
            # 3. DATA
            # ============================================================

            message_data = data.get(
                "data"
            )

            if not isinstance(
                message_data,
                dict
            ):

                self.ui.textEdit.append(
                    self.tr("bridge_error_data")
                )

                return

            # ============================================================
            # 4. СПИСОК ZB
            # ============================================================

            zb_list = message_data.get(
                "zb"
            )

            if not isinstance(
                zb_list,
                list
            ):

                self.ui.textEdit.append(
                    self.tr("bridge_error_field")
                )

                return

            # ============================================================
            # 5. ВАЛИДАЦИЯ
            # ============================================================

            validated_states = {}
            duplicate_numbers = set()

            for zb in zb_list:

                if not isinstance(
                    zb,
                    dict
                ):

                    self.ui.textEdit.append(
                        (
                            f"{self.tr("bridge_error_element")} {zb}"
                        )
                    )

                    continue

                number = zb.get(
                    "number"
                )

                fullness = zb.get(
                    "fullness"
                )

                if (
                    number is None
                    or fullness is None
                ):

                    self.ui.textEdit.append(
                        (
                            f"{self.tr("bridge_error_data_notfull")} {zb}"
                        )
                    )

                    continue

                if type(number) is not int:

                    self.ui.textEdit.append(
                        (
                            f"{self.tr("bridge_error_number_incorrect")} '{number}'."
                        )
                    )

                    continue

                if not 1 <= number <= 9:

                    self.ui.textEdit.append(
                        (
                            
                            f" {self.tr("bridge_error_number_title")} ZB{number} {self.tr("bridge_error_number_range")}"
                        )
                    )

                    continue

                if (
                    type(fullness) is not int
                    or fullness not in (0, 1)
                ):

                    self.ui.textEdit.append(
                        (
                            f" {self.tr("bridge_error_incorrect")} fullness={fullness} {self.tr("for")} ZB{number}."
                        )
                    )

                    continue

                if number in validated_states:

                    duplicate_numbers.add(
                        number
                    )

                    continue

                validated_states[number] = bool(
                    fullness
                )

            # ============================================================
            # 6. УДАЛЯЕМ ДУБЛИ
            # ============================================================

            for number in duplicate_numbers:

                validated_states.pop(
                    number,
                    None
                )

                self.ui.textEdit.append(
                    (
                        # f"[Bridge] Помилка: ZB{number} "
                        # "повторюється в одному повідомленні. "
                        # "Стан проігноровано."
                        f"[Bridge] {self.tr("error")}: ZB{number} {self.tr("ui_zb_duplicate")}"
                    )
                )

            # ============================================================
            # 7. ВРЕМЯ ПОДТВЕРЖДЕНИЯ
            # ============================================================

            if not hasattr(
                self,
                "_plc_fullness_last_seen"
            ):

                self._plc_fullness_last_seen = {}

            now = time.monotonic()

            for number in validated_states:

                self._plc_fullness_last_seen[
                    number
                ] = now

            # ============================================================
            # 8. ФОРМИРУЕМ СНИМОК ДЛЯ DEVICEMANAGER
            # ============================================================
            #
            # Полученные ZB -> True/False.
            #
            # Не полученные в текущем цикле -> None.
            #
            # Это не меняет self.cistern_dict.
            # ============================================================

            manager_states = {}

            for position in range(1, 10):

                if position in validated_states:

                    manager_states[position] = (
                        validated_states[position]
                    )

                else:

                    manager_states[position] = None

            self.sync_cisterns_to_manager.emit(
                manager_states
            )

            # ============================================================
            # 9. НЕПОЛНЫЙ ОТВЕТ
            # ============================================================

            missing_numbers = sorted(
                set(range(1, 10))
                - set(validated_states)
            )

            if missing_numbers:

                missing_text = ", ".join(
                    f"ZB{number}"
                    for number in missing_numbers
                )

                self.ui.textEdit.append(
                    (
                        f"{self.tr("bridge_error_not_confirmed")} {missing_text}. {self.tr("bridge_error_state_previous")}"
                    )
                )

            # ============================================================
            # 10. НЕТ НИ ОДНОГО УСПЕШНОГО ЧТЕНИЯ
            # ============================================================

            if not validated_states:

                self.update_plc_indicators(
                    plc_connected=False,
                    bridge_connected=True
                )

                return

            # Есть реальный обмен с PLC.
            self.update_plc_indicators(
                plc_connected=True,
                bridge_connected=True
            )

            # ============================================================
            # 11. ОТМЕЧАЕМ ВОССТАНОВИВШИЕСЯ ZB
            # ============================================================

            previous_stale = getattr(
                self,
                "_plc_stale_positions",
                set()
            )

            recovered = (
                previous_stale
                & set(validated_states)
            )

            if recovered:

                recovered_text = ", ".join(
                    f"ZB{number}"
                    for number in sorted(recovered)
                )

                self.ui.textEdit.append(
                    (
                        f"{self.tr("plc_recover_fullness")} {recovered_text}."
                    )
                )

            self._plc_stale_positions = (
                previous_stale
                - set(validated_states)
            )

            # ============================================================
            # 12. ОБНОВЛЯЕМ ФИЗИЧЕСКОЕ СОСТОЯНИЕ
            # ============================================================

            updated = False

            for number, new_fullness in validated_states.items():

                old_fullness = bool(
                    self.cistern_dict.get(
                        number,
                        False
                    )
                )

                if old_fullness == new_fullness:
                    continue

                self.cistern_dict[
                    number
                ] = new_fullness

                updated = True

            # ============================================================
            # 13. НИЧЕГО ФИЗИЧЕСКИ НЕ ИЗМЕНИЛОСЬ
            # ============================================================

            if not updated:
                return

            # ============================================================
            # 14. АТОМАРНО СОХРАНЯЕМ cistern.json
            # ============================================================

            cistern_path = os.path.abspath(
                os.path.join(
                    "config",
                    "cistern.json"
                )
            )

            temp_path = (
                cistern_path
                + ".tmp"
            )

            try:

                export_data = {}

                for position in range(1, 10):

                    export_data[
                        str(position)
                    ] = {
                        "full": bool(
                            self.cistern_dict.get(
                                position,
                                False
                            )
                        ),

                        "isotopes": list(
                            self.cistern_isotopes.get(
                                position,
                                []
                            )
                        ),

                        "group": self.cistern_groups.get(
                            position,
                            (
                                "A"
                                if position in (1, 2)
                                else
                                "reserve"
                                if position == 3
                                else
                                "B"
                            )
                        )
                    }

                with open(
                    temp_path,
                    "w",
                    encoding="utf-8"
                ) as file:

                    json.dump(
                        export_data,
                        file,
                        ensure_ascii=False,
                        indent=4
                    )

                    file.flush()

                    os.fsync(
                        file.fileno()
                    )

                os.replace(
                    temp_path,
                    cistern_path
                )

            except OSError as e:

                self.ui.textEdit.append(
                    (
                        f"{self.tr("bridge_error_cistern_state")} {e}"
                    )
                )

                try:

                    if os.path.exists(
                        temp_path
                    ):

                        os.remove(
                            temp_path
                        )

                except OSError:
                    pass

            # ============================================================
            # 15. GUI
            # ============================================================

            self.sync_devices_with_cisterns()

            # ============================================================
            # 16. DEVICEMANAGER УЖЕ ПОЛУЧИЛ manager_states
            # ============================================================
            #
            # Второй emit self.cistern_dict здесь НЕ нужен.
            #
            # Иначе None для недостоверных ZB был бы тут же затёрт
            # старым сохранённым True/False.
            # ============================================================

        except Exception as e:

            self.ui.textEdit.append(
                (
                    f"{self.tr("bridge_error_process")} {e}"
                )
            )



    def on_bridge_error_message(self, message):
        """
        Обробник сигналу errorOccurred — помилка від Bridge.
        
        Вхід:
            message - str текст помилки
        """
        self.ui.textEdit.append(f"[Bridge ERROR] {message}")


    def on_bridge_log_message(self, message):
        """
        Обробник сигналу logMessage — діагностичне повідомлення від Bridge.
        
        Вхід:
            message - str текст повідомлення
        """
        if (
            message.startswith("Sent ")
            or message.startswith("Received JSON message")
        ):
            return
        self.ui.textEdit.append(f"[Bridge] {message}")



    def _check_plc_fullness_timeout(self):
        """
            Контролирует актуальность состояний ZB, получаемых от PLC.

            Bridge опрашивает PLC каждые 20 секунд.

            Если конкретная ZB не получила успешного подтверждения
            в течение 60 секунд, её fullness считается недостоверной.

            Последнее значение self.cistern_dict НЕ изменяется.
        """

        PLC_FULLNESS_TIMEOUT = 60.0

        now = time.monotonic()

        # ============================================================
        # 1. ЕСЛИ BRIDGE НЕ ПОДКЛЮЧЁН
        # ============================================================

        if not self.is_bridge_connected():

            stale_states = {
                position: None
                for position in range(1, 10)
            }

            self.sync_cisterns_to_manager.emit(
                stale_states
            )

            self.update_plc_indicators(
                plc_connected=False,
                bridge_connected=False
            )

            return

        # ============================================================
        # 2. ВРЕМЯ ПОСЛЕДНЕГО ПОДТВЕРЖДЕНИЯ КАЖДОЙ ZB
        # ============================================================

        last_seen = getattr(
            self,
            "_plc_fullness_last_seen",
            {}
        )

        stale_positions = []

        for position in range(1, 10):

            timestamp = last_seen.get(
                position
            )

            if (
                timestamp is None
                or now - timestamp > PLC_FULLNESS_TIMEOUT
            ):

                stale_positions.append(
                    position
                )

        # ============================================================
        # 3. ВСЕ ZB АКТУАЛЬНЫ
        # ============================================================

        if not stale_positions:

            self.update_plc_indicators(
                plc_connected=True,
                bridge_connected=True
            )

            return

        # ============================================================
        # 4. ПЕРЕДАЁМ В DEVICEMANAGER ТОЛЬКО НЕВАЛИДНЫЕ ПОЗИЦИИ
        # ============================================================

        stale_states = {
            position: None
            for position in stale_positions
        }

        self.sync_cisterns_to_manager.emit(
            stale_states
        )

        # ============================================================
        # 5. ЕСЛИ PLC ДАВНО НЕ ПОДТВЕРЖДАЕТ НИ ОДНУ ZB
        # ============================================================

        fresh_exists = any(
            (
                timestamp is not None
                and now - timestamp <= PLC_FULLNESS_TIMEOUT
            )
            for timestamp in last_seen.values()
        )

        self.update_plc_indicators(
            plc_connected=fresh_exists,
            bridge_connected=True
        )

        # ============================================================
        # 6. ЛОГИРУЕМ ПЕРЕХОД В STALE ТОЛЬКО ОДИН РАЗ
        # ============================================================

        previous_stale = getattr(
            self,
            "_plc_stale_positions",
            set()
        )

        current_stale = set(
            stale_positions
        )

        newly_stale = (
            current_stale
            - previous_stale
        )

        if newly_stale:

            text = ", ".join(
                f"ZB{position}"
                for position in sorted(newly_stale)
            )

            self.ui.textEdit.append(
                (
                    # "[PLC] Втрачено актуальне підтвердження "
                    # f"fullness: {text}. "
                    # "Спектральний режим для цих ZB заблоковано."
                    f"{self.tr("plc_lost_fullness")} {text}. {self.tr("plc_spectre_blocked")}"
                )
            )

        self._plc_stale_positions = (
            current_stale
        )



    def load_calibration_spectra(self):
        """
        Завантажує еталонні спектри з папки calibration/.

        Кожен calibration-файл повинен містити РІВНО 1024 числових
        значення в одному стовпці. Перші 1023 значення є спектральними
        даними, 1024-е значення зберігається як службове значення часу.

        Пошкоджений або неповний файл НЕ доповнюється нулями і НЕ
        обрізається. Такий файл не додається до calibration_spectra,
        щоб алгоритм не виконувався з тихо спотвореною калібровкою.
        """

        self.calibration_spectra = {}
        calib_dir = "calibration"

        if not os.path.isdir(calib_dir):
            #self.ui.textEdit.append("Помилка: папка calibration/ не знайдена")
            self.ui.textEdit.append(self.tr("ui_calibration_not_found"))
            return

        # Сортування робить порядок повідомлень відтворюваним.
        for filename in sorted(os.listdir(calib_dir)):
            if not filename.lower().endswith(".txt"):
                continue

            filepath = os.path.join(calib_dir, filename)

            try:
                with open(filepath, "r", encoding="utf-8") as file:
                    values = [
                        float(line.strip().replace(",", "."))
                        for line in file
                        if line.strip()
                ]

                data = np.asarray(values, dtype=float)
                # data = np.loadtxt(filepath, dtype=float)

                # За вимогами файл повинен бути одним стовпцем із
                # рівно 1024 значень. Багатовимірну структуру також
                # вважаємо помилкою формату.
                if data.ndim != 1:
                    raise ValueError(
                        f"очікується один стовпець, отримано ndim={data.ndim}"
                    )

                if data.size != 1023:
                    raise ValueError(
                        f"очікується 1023 значення, отримано {data.size}"
                    )

                # NaN/inf не повинні потрапляти в спектральні формули.
                if not np.all(np.isfinite(data)):
                    raise ValueError("файл містить NaN або нескінченні значення")

                if data.size == 1023:
                    data = np.append(data, 0.0)

                name = os.path.splitext(filename)[0]
                self.calibration_spectra[name] = data.copy()

                # self.ui.textEdit.append(
                #     f"Завантажено еталон: {name} "
                #     #f"час набору: {data[1023]} сек"
                # )

            except (OSError, ValueError, TypeError) as e:
                self.ui.textEdit.append(
                    #f"Помилка завантаження калібрування {filename}: {e}"
                    f"{self.tr("ui_calibration_error")} {filename}: {e}"
                )



    def on_system_event(self, serial_number, event_type, description):
        device_id = self.db_manager.get_device_id(serial_number) if serial_number else None
        self.db_manager.save_system_event(device_id, event_type, description)
    

    def on_show_info(self, info: str):
        """
            Слот выведения текстовых данных
        """
        self.ui.textEdit.append(info)   



    def stop_system(self):
        """
        Останавливает циклический опрос приборов.

        DeviceManager работает в отдельном QThread, поэтому его
        stop_all() вызывается через queued-вызов.
        """

        # ============================================================
        # 1. ПРОВЕРЯЕМ DEVICEMANAGER
        # ============================================================

        if self.device_manager is None:
            return

        # ============================================================
        # 2. ПЕРЕДАЁМ STOP В ПОТОК DEVICEMANAGER
        # ============================================================

        try:

            invoked = QMetaObject.invokeMethod(
                self.device_manager,
                "stop_all",
                Qt.ConnectionType.QueuedConnection
            )

        except Exception as e:

            self.ui.textEdit.append(
                (
                    # "Помилка зупинки системи: "
                    # f"{e}"
                    f"{self.tr("ui_system_stopped_error")} {e}"
                )
            )

            return

        # ============================================================
        # 3. ПРОВЕРЯЕМ, ЧТО QT ПРИНЯЛ КОМАНДУ
        # ============================================================

        if not invoked:

            self.ui.textEdit.append(
                # "Помилка: не вдалося передати команду "
                # "зупинки в потік DeviceManager"
                self.tr("ui_system_stopped_send_error")
            )

            return

        # ============================================================
        # 4. ОБНОВЛЯЕМ GUI
        # ============================================================

        self.ui.textEdit.append(
            self.tr("ui_system_stopped")
        )

        if self.butt_replace_device:
            self.butt_replace_device.setEnabled(True)

        if self.butt_system_start:
            self.butt_system_start.setEnabled(True)

        if self.butt_system_stop:
            self.butt_system_stop.setEnabled(False)

        if hasattr(self, "butt_search_dev"):
            self.butt_search_dev.setEnabled(True)

        for card in self.cards_by_sn.values():
            if isinstance(card, DeviceCardBarrel):
                card.freeze_spectrum_timer()

    def _abort_if_spectrum_incomplete(self, card, sn):
        """
        Порівнює час ПК від старту циклу з сумою часу сегментів,
        який повідомив прилад. Якщо різниця більша за допустиму
        (вимкнення живлення, перезавантаження приладу, серія втрачених
        пакетів), цикл переривається і починається новий.

        Повертає True, якщо цикл перервано.
        """
        start = card.spectrum_start_monotonic
        if start is None:
            return False

        pc_time = time.monotonic() - start
        dev_time = float(getattr(card, "total_acquisition_time", 0.0))
        missing = pc_time - dev_time
        allowed = max(self.SPECTRUM_GAP_ABS_S, self.SPECTRUM_GAP_REL * pc_time)

        if abs(missing) <= allowed:
            return False

        # message = (
        #     # f"ZB{card.posit_number} (SN {sn}): спектр неповний — "
        #     # f"час приладу {dev_time:.0f} с, час ПК {pc_time:.0f} с "
        #     # f"(не набиралось {missing:.0f} с). Цикл перервано, "
        #     # f"буде розпочато новий."
            
        # )
        message = self.tr("spectrum_incomplete").format(
            position=card.posit_number,
            sn=sn,
            dev_time=dev_time,
            pc_time=pc_time,
            missing=missing,
        )
        self.ui.textEdit.append(message)

        try:
            device_id = self.db_manager.get_device_id(sn)
            self.db_manager.save_system_event(device_id, "spectrum_reset", message)
        except Exception:
            pass

        # Для групи A розрахунок спирається на те, що цикли йдуть
        # підряд через 1 год. Після перерваного циклу це вже не так,
        # тому історію розпаду починаємо заново (1-ша година: Tc недоступний).
        if self.cistern_groups.get(card.posit_number) == "A":
            card.clear_history()

        card.reset_spectrum()
        self.spectrum_cycle_finished.emit(sn)
        return True

    def _abort_if_geiger_mode(self, card, sn, test_byte):
        """
        D6 = 1 у статусному байті GetSpectre — прилад перейшов на
        лічильник Гейгера-Мюллера (висока потужність дози).
        Спектр від сцинтиляційного детектора в цьому режимі некоректний:
        цикл перериваємо, далі — стандартне опитування RadDose.
        """
        try:
            geiger = bool(int(test_byte) & 0b01000000)
        except (TypeError, ValueError):
            return False

        if not geiger:
            return False

        message = self.tr("spectrum_geiger_mode").format(
            position=card.posit_number, sn=sn
        )
        self.ui.textEdit.append(message)

        try:
            device_id = self.db_manager.get_device_id(sn)
            self.db_manager.save_system_event(device_id, "spectrum_reset", message)
        except Exception:
            pass

        # Група A: цикли мають іти підряд — після переривання історію з нуля
        if self.cistern_groups.get(card.posit_number) == "A":
            card.clear_history()

        card.reset_spectrum()
        self.spectrum_cycle_finished.emit(sn)   # DeviceManager -> RadDose
        return True

    def _select_db_paed(self, card, paed, accuracy, result_valid):
        """
        ПАЕД для запису в БД:
          - поточний, якщо результат валідний і похибка < 15 %;
          - інакше останній ПАЕД цього приладу з похибкою < 15 %
            (з RadDose або GetSpectre — байдуже);
          - якщо точного ще не було від старту — поточний.
        """
        try:
            accuracy_ok = (
                result_valid
                and paed is not None
                and float(accuracy) < DB_PAED_MAX_ACCURACY_PERCENT
            )
        except (TypeError, ValueError):
            accuracy_ok = False

        if accuracy_ok:
            card.db_last_reliable_paed = paed
            return paed

        last = getattr(card, "db_last_reliable_paed", None)
        return last if last is not None else paed

    def on_device_packet(self, packet):
        """
        Обрабатывает пакет, уже принятый и проверенный DeviceManager.

        Основные режимы:

            RadDose
            Temperature
            StartSpectre
            GetSpectre

        Метод отвечает за:

            - обновление GUI;
            - передачу актуального PAED обратно в DeviceManager;
            - накопление спектра;
            - определение окончания полного спектрального цикла;
            - запись текущих измерений в буферы БД;
            - передачу данных в ModBus Bridge.

        ВАЖНО:

            Для управляющей логики спектра используется только
            актуальный ВАЛИДНЫЙ PAED.

            Если очередной PAED невалиден, в DeviceManager
            передаётся None, чтобы старое значение PAED не могло
            ошибочно разрешить новый StartSpectre.

        Для настенных детекторов CZ дополнительно отслеживается
        актуальность температуры:

            temperature_valid = True
                последнее температурное измерение успешно;

            temperature_valid = False
                последнее температурное измерение завершилось ошибкой
                либо температура ещё ни разу не была получена.

        При ошибке температуры последнее успешно полученное
        числовое значение и его timestamp не уничтожаются.

        Для ZB обычный RadDose НЕ изменяет:

            ready_to_drain
            isotopes

        Эти поля являются результатом спектрального анализа и должны
        сохраняться до следующего спектрального результата либо
        явного сброса технологического цикла цистерны.

        ВАЖНО ДЛЯ СПЕКТРАЛЬНОГО ЦИКЛА:

            После того как полный спектр признан готовым,
            текущий спектральный цикл должен быть завершён
            независимо от результата calculate_activity().

            Если внутри calculate_activity() возникнет исключение
            (БД, экспорт, Bridge или другая ошибка), старый спектр
            не должен повторно обрабатываться при следующем GetSpectre.

            Поэтому reset_spectrum() и spectrum_cycle_finished
            гарантированно выполняются через finally.
        """

        # ============================================================
        # 1. ОСНОВНАЯ ИНФОРМАЦИЯ О ПАКЕТЕ
        # ============================================================

        sn = packet.serial_number
        mode = packet.mode
        buff = packet.buff

        # ============================================================
        # 2. ИЩЕМ GUI-КАРТОЧКУ ПРИБОРА
        # ============================================================

        card = self.cards_by_sn.get(sn)

        if card is None:

            self.ui.textEdit.append(
                (
                    # "Помилка: не знайдено картку "
                    # f"для приладу SN {sn}."
                    f"{self.tr("ui_card_absent")} {sn}."
                )
            )

            return

        try:

            # ========================================================
            # RAD DOSE
            # ========================================================

            if mode == "RadDose":

                # ----------------------------------------------------
                # Разбираем пакет ПАЕД
                # ----------------------------------------------------

                data = self.device_manager._paed_data(buff)

                if not data:

                    # Если пакет по какой-либо причине не удалось
                    # разобрать, прежний PAED нельзя оставлять
                    # разрешающим значением для StartSpectre.

                    self.device_manager.update_device_paed.emit(
                        sn,
                        None
                    )

                    return

                dose = data["ped_value"]
                accuracy = data["accuracy"]

                low_failure = data.get(
                    "low_sens_failure",
                    True
                )

                high_failure = data.get(
                    "high_sens_failure",
                    True
                )

                result_valid = data.get(
                    "result_valid",
                    False
                )

                # ----------------------------------------------------
                # GUI
                # ----------------------------------------------------

                card.set_dose_value(
                    dose,
                    accuracy
                )

                card.set_detector_status(
                    low_failure,
                    high_failure,
                    result_valid
                )

                # ----------------------------------------------------
                # УПРАВЛЯЮЩИЙ PAED
                # ----------------------------------------------------

                self.device_manager.update_device_paed.emit(
                    sn,
                    dose if result_valid else None
                )

                # ----------------------------------------------------
                # ИЩЕМ DEVICE_ID
                # ----------------------------------------------------

                device_id = self.db_manager.get_device_id(sn)

                if device_id is None:

                    self.ui.textEdit.append(
                        (
                            # "Помилка: прилад "
                            # f"{sn} не знайдено в БД."
                            f" {self.tr("device_error_device")} {sn} {self.tr("device_error_not_bd")}."
                        )
                    )

                    return

                # ----------------------------------------------------
                # ПОСЛЕДНЯЯ ИЗВЕСТНАЯ ТЕМПЕРАТУРА
                # ----------------------------------------------------

                temp_value = getattr(
                    card,
                    "last_temperature",
                    0.0
                )

                
                db_paed = self._select_db_paed(card, dose, accuracy, result_valid)

                # ====================================================
                # CZ — ПРИБОР ПОМЕЩЕНИЯ
                # ====================================================

                if card.location_type == "room":

                    temperature_valid = getattr(
                        card,
                        "temperature_valid",
                        False
                    )

                    temperature_timestamp = getattr(
                        card,
                        "last_temperature_timestamp",
                        None
                    )

                    self.db_manager.buffer_wall_measurement(
                        device_id=device_id,
                        paed=db_paed,
                        temperature=temp_value,
                        low_status=(
                            1 if low_failure else 0
                        ),
                        high_status=(
                            1 if high_failure else 0
                        ),
                        valid=(
                            1 if result_valid else 0
                        ),
                        temperature_valid=temperature_valid,
                        temperature_timestamp=temperature_timestamp
                    )

                    cz_object = {
                        "number": card.posit_number,
                        "sn": (
                            int(sn)
                            if sn.isdigit()
                            else 0
                        ),
                        #"temperature": temp_value,
                        "paed": dose,
                        "high_sensitivity": (
                            0 if high_failure else 1
                        ),
                        "low_sensitivity": (
                            0 if low_failure else 1
                        ),
                        "valid": (
                            0 if result_valid else 1
                        ),
                        "device_connection": 1
                    }
                    if temperature_valid:   # змінна вже обчислена вище в цій гілці
                        cz_object["temperature"] = temp_value

                    self._send_cz_data(
                        [cz_object]
                    )

                # ====================================================
                # ZB — ПРИБОР ЦИСТЕРНЫ
                # ====================================================

                elif card.location_type == "cistern":

                    fullness_status = (
                        "full"
                        if getattr(
                            card,
                            "is_full",
                            False
                        )
                        else "empty"
                    )

                    group = self.cistern_groups.get(
                        card.posit_number,
                        "A"
                    )

                    self.db_manager.buffer_cistern_measurement(
                        device_id=device_id,
                        paed=db_paed,
                        temperature=temp_value,
                        low_status=(
                            1 if low_failure else 0
                        ),
                        high_status=(
                            1 if high_failure else 0
                        ),
                        valid=(
                            1 if result_valid else 0
                        ),
                        fullness_status=fullness_status,
                        group=group,
                        activity_json="{}",
                        concentration_json="{}",
                        spectrum_active=card.spectrum_active,
                        temperature_valid=getattr(card, "temperature_valid", False)
                    )

                    zb_object = self._build_zb_raddose_update(
                        card=card,
                        serial_number=sn,
                        temperature=temp_value,
                        paed=dose,
                        high_failure=high_failure,
                        low_failure=low_failure,
                        result_valid=result_valid,
                        temperature_valid=getattr(card, "temperature_valid", False)
                    )

                    self._send_zb_data(
                        [zb_object]
                    )

            # ========================================================
            # TEMPERATURE
            # ========================================================

            elif mode == "Temperature":

                temperature = (
                    self.device_manager._temp_data(buff)
                )

                if temperature is None:

                    # if card.location_type == "room":

                    #     card.temperature_valid = False
                    card.temperature_valid = False

                    self.ui.textEdit.append(
                        (
                            # "Помилка температури для "
                            # f"SN {sn}: дані недійсні "
                            # "або термодатчик повідомив "
                            # "про відмову."
                            f"{self.tr("device_error_temp_1")} {sn}: {self.tr("device_error_temp_2")}"
                        )
                    )

                    return

                try:

                    temperature_value = float(
                        temperature
                    )

                except (TypeError, ValueError):

                    # if card.location_type == "room":

                    #     card.temperature_valid = False
                    card.temperature_valid = False

                    self.ui.textEdit.append(
                        (
                            # "Помилка перетворення "
                            # "температури для "
                            # f"SN {sn}: {temperature}"
                            f" {self.tr("device_error_temp_3")} {sn}: {temperature}"
                        )
                    )

                    return

                # ----------------------------------------------------
                # GUI
                # ----------------------------------------------------

                card.set_temp_value(
                    temperature
                )

                # ----------------------------------------------------
                # Последнее корректное значение температуры
                # ----------------------------------------------------

                card.last_temperature = (
                    temperature_value
                )

                # ----------------------------------------------------
                # Для CZ фиксируем актуальность температуры
                # ----------------------------------------------------

                # if card.location_type == "room":

                #     card.temperature_valid = True

                #     card.last_temperature_timestamp = (
                #         time.strftime(
                #             "%Y-%m-%d %H:%M:%S"
                #         )
                #     )
                card.temperature_valid = True
                card.last_temperature_timestamp = time.strftime(
                    "%Y-%m-%d %H:%M:%S"
                )

            # ========================================================
            # START SPECTRE
            # ========================================================

            elif mode == "StartSpectre":

                # Сам факт попадания сюда означает, что
                # DeviceManager уже получил и проверил
                # успешный ответ StartSpectre.

                # card.spectrum_start_monotonic = (
                #     time.monotonic()
                # )

                # Фактическое время завершённого цикла будет записано
                # только при получении первого успешного GetSpectre
                # после достижения заданного времени накопления.

                #card.spectrum_elapsed_time = 0.0

                # Локальный флаг карточки синхронизируем с фактом
                # успешного запуска спектрального накопления.
                
                card.reset_spectrum()
                card.start_spectrum_display()
                card.spectrum_active = True

                # self.ui.textEdit.append(
                #     (
                #         # "Початок збору спектру "
                #         # f"для SN {sn}."
                #         f"{self.tr("ui_spectre_started")} {sn}"
                #     )
                # )

            # ========================================================
            # GET SPECTRE
            # ========================================================

            elif mode == "GetSpectre":

                # ----------------------------------------------------
                # После _parse_spectrum_data() buff должен быть dict.
                # ----------------------------------------------------

                if not isinstance(buff, dict):

                    self.ui.textEdit.append(
                        (
                            # "Помилка: некоректні дані "
                            # "GetSpectre для "
                            # f"SN {sn}."
                            f"{self.tr("device_error_spectre_data")} {sn}."
                        )
                    )

                    return

                channels = buff.get(
                    "channels"
                )

                paed_value = buff.get(
                    "paed_value"
                )

                accuracy = buff.get(
                    "accuracy",
                    0
                )

                test_byte = buff.get(
                    "test_byte",
                    0
                )

                result_valid = bool(
                    buff.get(
                        "valid",
                        False
                    )
                )

                # ----------------------------------------------------
                # ПРОВЕРКА СПЕКТРАЛЬНОГО МАССИВА
                # ----------------------------------------------------
                #
                # Текущая структура:
                #
                #     1023 канала
                #     +
                #     acquisition_time
                #
                # Итого 1024 элемента.
                # ----------------------------------------------------

                if (
                    not isinstance(
                        channels,
                        (list, tuple)
                    )
                    or len(channels) != 1024
                ):

                    self.ui.textEdit.append(
                        (
                            # "Помилка: некоректна "
                            # "структура спектру для "
                            # f"SN {sn}."
                            f"{self.tr("device_error_spectre_struct")} {sn}."
                        )
                    )

                    return

                # ----------------------------------------------------
                # УПРАВЛЯЮЩИЙ PAED
                # ----------------------------------------------------

                geiger_mode = bool(int(test_byte or 0) & 0b01000000)

                self.device_manager.update_device_paed.emit(
                    sn,
                    (
                        paed_value
                        if (result_valid and not geiger_mode)
                        else None
                    )
                )

                # ----------------------------------------------------
                # Сохраняем PAED из спектрального ответа
                # ----------------------------------------------------

                card.last_paed_from_spectrum = (
                    paed_value
                )
                card.db_paed_from_spectrum = self._select_db_paed(
                    card, paed_value, accuracy, result_valid
                )

                # ----------------------------------------------------
                # Обновляем отображение PAED
                # ----------------------------------------------------

                card.set_dose_value(
                    paed_value,
                    accuracy
                )

                # ----------------------------------------------------
                # Статусы детекторов
                # ----------------------------------------------------

                high_failure = not bool(
                    test_byte & 0b00000001
                )

                low_failure = not bool(
                    test_byte & 0b00000010
                )

                card.set_detector_status(
                    low_failure,
                    high_failure,
                    result_valid
                )

                if card.location_type == "cistern":
                    self._send_zb_data([
                        self._build_zb_raddose_update(
                            card=card,
                            serial_number=sn,
                            temperature=getattr(card, "last_temperature", 0.0),
                            paed=paed_value,
                            high_failure=high_failure,
                            low_failure=low_failure,
                            result_valid=result_valid,
                            temperature_valid=getattr(card, "temperature_valid", False)
                        )
                    ])


                # ----------------------------------------------------
                # НАКОПЛЕНИЕ ОЧЕРЕДНОГО УЧАСТКА
                # ----------------------------------------------------
                
                if self._abort_if_geiger_mode(card, sn, test_byte):
                    return

                spectrum_ready = (
                    card.add_spectrum_data(
                        channels
                    )
                )

                #якщо прилад втрачав живлення або загубилося кілька сегментів — цикл перериваємо одразу, не чекаючи кінця години.
                if self._abort_if_spectrum_incomplete(card, sn):
                    return

                # if card.spectrum_start_monotonic is not None:
                #     pc_t = time.monotonic() - card.spectrum_start_monotonic
                #     self.ui.textEdit.append(
                #         f"[DIAG] ZB{card.posit_number}: сегмент {card.last_acquisition_time:.1f}, "
                #         f"сума приладу {card.total_acquisition_time:.0f} с, ПК {pc_t:.0f} с"
                #     )

                # ----------------------------------------------------
                # СОХРАНЯЕМ ТЕКУЩЕЕ ИЗМЕРЕНИЕ В БУФЕР БД
                # ----------------------------------------------------

                device_id = (
                    self.db_manager.get_device_id(sn)
                )

                if (
                    device_id is not None
                    and card.location_type == "cistern"
                ):

                    temp_value = getattr(
                        card,
                        "last_temperature",
                        0.0
                    )

                    fullness_status = (
                        "full"
                        if getattr(
                            card,
                            "is_full",
                            False
                        )
                        else "empty"
                    )

                    group = self.cistern_groups.get(
                        card.posit_number,
                        "A"
                    )

                    self.db_manager.buffer_cistern_measurement(
                        device_id=device_id,
                        paed=paed_value,
                        temperature=temp_value,
                        low_status=(
                            1 if low_failure else 0
                        ),
                        high_status=(
                            1 if high_failure else 0
                        ),
                        valid=(
                            1 if result_valid else 0
                        ),
                        fullness_status=fullness_status,
                        group=group,
                        activity_json="{}",
                        concentration_json="{}",
                        spectrum_active=card.spectrum_active,
                        temperature_valid=getattr(card, "temperature_valid", False)
                    )

                elif device_id is None:

                    self.ui.textEdit.append(
                        (
                            # "Помилка: прилад "
                            # f"{sn} не знайдено в БД."
                            f"{self.tr("device_error_device")} {sn} {self.tr("device_error_not_bd")}"
                        )
                    )

                # ----------------------------------------------------
                # ПОЛНЫЙ СПЕКТРАЛЬНЫЙ ЦИКЛ ЗАВЕРШЁН
                # ----------------------------------------------------

                if spectrum_ready:

                    if card.spectrum_start_monotonic is None:

                        self.ui.textEdit.append(
                            (
                                # "Помилка: неможливо визначити "
                                # "час спектрального циклу для "
                                # f"SN {sn}."
                                f"{self.tr("device_error_spectre_time_1")} {sn}."
                            )
                        )

                        return

                    card.spectrum_elapsed_time = (
                        time.monotonic()
                        - card.spectrum_start_monotonic
                    )

                    if (
                        not math.isfinite(
                            card.spectrum_elapsed_time
                        )
                        or card.spectrum_elapsed_time <= 0.0
                    ):

                        self.ui.textEdit.append(
                            (
                                # "Помилка: некоректний фактичний "
                                # "час накопичення спектру для "
                                # f"SN {sn}: "
                                # f"{card.spectrum_elapsed_time}"
                                f"{self.tr("device_error_spectre_time_2")} {sn}: "
                                f"{card.spectrum_elapsed_time}"
                            )
                        )

                        return

                    # ====================================================
                    # КРИТИЧЕСКАЯ ЗАЩИТА ЗАВЕРШЁННОГО СПЕКТРАЛЬНОГО ЦИКЛА
                    # ====================================================
                    #
                    # После spectrum_ready == True этот накопленный спектр
                    # должен быть обработан НЕ БОЛЕЕ ОДНОГО РАЗА.
                    #
                    # calculate_activity() выполняет не только расчёт,
                    # но и:
                    #
                    #     - обновление GUI;
                    #     - запись результатов в БД;
                    #     - экспорт;
                    #     - формирование данных для Bridge;
                    #     - отправку данных в Bridge.
                    #
                    # Если после обновления algorithm_history или GUI
                    # внутри calculate_activity() возникнет исключение,
                    # его штатный reset_spectrum() в конце метода может
                    # не выполниться.
                    #
                    # Тогда старый spectrum_start_monotonic останется,
                    # условие времени при следующем GetSpectre снова
                    # будет выполнено, и один и тот же цикл может быть
                    # рассчитан повторно.
                    #
                    # Для алгоритма A это особенно опасно:
                    # algorithm_history уже может содержать результат
                    # предыдущего вызова, поэтому повторная обработка
                    # способна ошибочно сделать 99mTc доступным.
                    #
                    # finally гарантирует:
                    #
                    #     1. старый спектр будет сброшен;
                    #     2. локальный spectrum_active станет False;
                    #     3. DeviceManager получит сигнал завершения;
                    #     4. следующий расчёт возможен только после
                    #        нового StartSpectre и нового полного
                    #        времени накопления.
                    # ====================================================

                    try:

                        card.calculate_activity()

                    finally:

                        # calculate_activity() при нормальном завершении
                        # сам вызывает reset_spectrum().
                        #
                        # Повторный reset_spectrum() безопасен.
                        #
                        # При исключении этот вызов становится аварийной
                        # гарантией очистки незавершённого состояния.

                        card.reset_spectrum()

                        # Обязательно освобождаем спектральное состояние
                        # также на стороне DeviceManager.
                        #
                        # Иначе DeviceManager может продолжить считать,
                        # что прибор всё ещё находится в старом цикле.

                        self.spectrum_cycle_finished.emit(
                            sn
                        )

            # ========================================================
            # НЕИЗВЕСТНЫЙ MODE
            # ========================================================

            else:

                self.ui.textEdit.append(
                    (
                        # "Помилка: невідомий режим "
                        # f"'{mode}' для SN {sn}."
                        f"{self.tr("device_error_modeunknown")} "
                        f"'{mode}',  SN {sn}."
                    )
                )

        except Exception as e:

            # ========================================================
            # ЗАЩИТА GUI-ПОТОКА
            # ========================================================
            #
            # Ошибка обработки одного пакета не должна приводить
            # к падению всего приложения.
            # ========================================================

            self.ui.textEdit.append(
                (
                    f"{self.tr("error_parsing")} {sn}: {e}\n"
                    "-------------------"
                )
            )


    def create_device_card(self, device):
        """
            Створення вікна для приладу
        """
        if device.get("location_type") == "cistern":
            card = DeviceCardBarrel(parent_app=self)
            card.location_type = "cistern"
        elif device.get("location_type") == "room":
            card = DeviceCardWall(parent_app=self)
            card.location_type = "room"
        else:
            self.ui.textEdit.append(
                f"Помилка: невідомий тип розташування '{device.get('location_type')}' "
                f"для приладу SN {device.get('serial_number')}"
            )
            return None
        
        # Общие атрибуты для всех карточек
        card.posit_number = device.get("posit_number")
        card.serial_number = device.get("serial_number")
        card.location_type = device.get("location_type")
        
        return card

 

    def clear_layout(self, delete_widgets=True):
        for layout in (self.barrel_grid, self.wall_layout):
            if layout is None:
                continue
            while layout.count():
                item = layout.takeAt(0)
                if item is None:
                    break
                w = item.widget()
                if w is not None:
                    if delete_widgets:
                        w.setParent(None)
                        w.deleteLater()
                    else:
                        w.setParent(None)  





    def on_devices_updated(self, devices):
        """
        Обрабатывает актуальный список найденных приборов
        и создаёт GUI-карточки ZB / CZ.

        Логика:

            1. Удаляем карточки предыдущего поиска.
            2. Разделяем приборы на цистерны и настенные.
            3. Сортируем их по физической позиции:
                ZB1 ... ZB9
                CZ1 ... CZ3
            4. Создаём новые карточки.
            5. Формируем cards_by_sn.
            6. Синхронизируем ZB с состоянием цистерн.
            7. Передаём состояние цистерн в DeviceManager.
            8. Устанавливаем корректное состояние кнопок.

        ВАЖНО:
            GUI должен отображать только результат
            ТЕКУЩЕГО поиска приборов.
        """

        # ============================================================
        # 1. ОЧИЩАЕМ РЕЗУЛЬТАТ ПРЕДЫДУЩЕГО ПОИСКА
        # ============================================================

        self.cards_by_sn.clear()
        self.clear_layout()

        found_serials = {
            str(device.get("serial_number", "")).strip()
            for device in (devices or [])
            if device.get("serial_number") is not None
        }

        active_devices = self.db_manager.get_all_active_devices()
        missing_serials = {
            str(device.get("serial_number", "")).strip()
            for device in active_devices
            if str(device.get("serial_number", "")).strip()
            and str(device.get("serial_number", "")).strip() not in found_serials
        }

        # Make initially missing devices eligible for the existing replace dialog.
        self._confirmed_offline_devices = missing_serials

        if self.butt_replace_device:
            self.butt_replace_device.setEnabled(
                bool(missing_serials or self.db_manager.get_inactive_devices())
            )

        # ============================================================
        # 2. ТЕКУЩИЙ ПОИСК НЕ ДАЛ НИ ОДНОГО ПРИБОРА
        # ============================================================

        if not devices:

            self.ui.textEdit.append(
                self.tr("ui_search_no_devices")
            )

            # Поиск завершён — кнопку поиска снова разрешаем.
            self.butt_search_dev.setEnabled(True)

            # Запуск системы невозможен.
            if self.butt_system_start:
                self.butt_system_start.setEnabled(False)

            if self.butt_system_stop:
                self.butt_system_stop.setEnabled(False)

            return

        self.ui.textEdit.append(
            self.tr("ui_devices_found")
        )

        # ============================================================
        # 3. РАЗДЕЛЯЕМ ZB И CZ
        # ============================================================

        barrel_devices = [
            device
            for device in devices
            if device.get("location_type") == "cistern"
        ]

        wall_devices = [
            device
            for device in devices
            if device.get("location_type") == "room"
        ]

        # ============================================================
        # 4. СОРТИРУЕМ КАРТОЧКИ ПО ФИЗИЧЕСКОЙ ПОЗИЦИИ
        # ============================================================
        #
        # Порядок обнаружения приборов зависит от COM-порта
        # и адресов RS-485.
        #
        # Интерфейс оператора не должен от этого зависеть.
        #
        # Поэтому всегда получаем:
        #
        #     ZB1, ZB2, ... ZB9
        #
        # и:
        #
        #     CZ1, CZ2, CZ3

        barrel_devices.sort(
            key=lambda device: int(
                device.get("posit_number", 0)
            )
        )

        wall_devices.sort(
            key=lambda device: int(
                device.get("posit_number", 0)
            )
        )

        # ============================================================
        # 5. РАССЧИТЫВАЕМ СЕТКУ ДЛЯ ЦИСТЕРН
        # ============================================================

        if barrel_devices:

            columns = max(
                1,
                math.ceil(
                    math.sqrt(
                        len(barrel_devices)
                    )
                )
            )

        else:

            columns = 1

        barrel_index = 0

        # Считаем реально созданные карточки.
        created_cards = 0

        # ============================================================
        # 6. СОЗДАЁМ КАРТОЧКИ
        # ============================================================

        for device in (
            barrel_devices
            + wall_devices
        ):

            try:

                card = self.create_device_card(
                    device
                )

            except Exception as e:

                # Ошибка одной карточки не должна приводить
                # к падению всей процедуры поиска.
                self.ui.textEdit.append(
                    (
                        #"Помилка створення картки "
                        f"{self.tr("device_error_card_gui")}"
                        f"SN {device.get('serial_number')}: {e}"
                    )
                )

                continue

            if card is None:
                continue

            # --------------------------------------------------------
            # Запоминаем основные параметры карточки
            # --------------------------------------------------------

            card.posit_number = (
                device.get(
                    "posit_number"
                )
            )

            card.serial_number = (
                device.get(
                    "serial_number"
                )
            )

            card.location_type = (
                device.get(
                    "location_type"
                )
            )

            # --------------------------------------------------------
            # Начальное состояние ZB
            # --------------------------------------------------------
            #
            # Это делаем здесь до общей синхронизации,
            # чтобы начальная загрузка существующего состояния
            # cistern.json не воспринималась как новое событие
            # "цистерна заполнилась".

            if isinstance(
                card,
                DeviceCardBarrel
            ):

                position = (
                    card.posit_number
                )

                full = bool(
                    self.cistern_dict.get(
                        int(position),
                        False
                    )
                )

                card.set_barrel_image(
                    full
                )

            # --------------------------------------------------------
            # Добавляем карточку в индекс по SN
            # --------------------------------------------------------

            self.cards_by_sn[
                card.serial_number
            ] = card

            # --------------------------------------------------------
            # Заполняем подписи
            # --------------------------------------------------------

            card.set_serial(
                card.serial_number
            )

            card.set_position(
                card.posit_number
            )

            if isinstance(card, DeviceCardBarrel):
                group = self.cistern_groups.get(
                    int(card.posit_number),
                    "A"
                )

                card.set_group(group)

            card.retranslate_values()
            card.retranslate_ui()

            if isinstance(card, DeviceCardBarrel):
                card.setMinimumSize(1000,600)
            else:
                card.setMinimumSize(0,0)
            # card.setMinimumSize(
            #     0,
            #     0
            # )

            card.setSizePolicy(
                QSizePolicy.Expanding,
                QSizePolicy.Expanding
            )

            # ========================================================
            # 7. РАЗМЕЩАЕМ КАРТОЧКУ В НУЖНОМ КОНТЕЙНЕРЕ
            # ========================================================

            if isinstance(
                card,
                DeviceCardBarrel
            ):

                row = (
                    barrel_index
                    // columns
                )

                col = (
                    barrel_index
                    % columns
                )

                self.barrel_grid.addWidget(
                    card,
                    row,
                    col
                )

                barrel_index += 1

            else:

                self.wall_layout.addWidget(
                    card
                )

            created_cards += 1

            # --------------------------------------------------------
            # Информация оператору
            # --------------------------------------------------------

            self.ui.textEdit.append(
                (
                    f"{self.tr("port")}: {device.get('port')}, "
                    f"{self.tr("address")}: {device.get('address')}, "
                    f"SN: {device.get('serial_number')}"
                )
            )

        # ============================================================
        # 8. ДОБАВЛЯЕМ SPACER
        # ============================================================

        spacerB = QSpacerItem(
            1,
            1,
            QSizePolicy.Policy.Minimum,
            QSizePolicy.Policy.Expanding
        )

        spacerW = QSpacerItem(
            1,
            1,
            QSizePolicy.Policy.Minimum,
            QSizePolicy.Policy.Preferred
        )

        # self.barrel_grid.addItem(
        #     spacerB
        # )

        # self.wall_layout.addItem(
        #     spacerW
        # )

        # ============================================================
        # 9. НИ ОДНА КАРТОЧКА НЕ СОЗДАЛАСЬ
        # ============================================================

        if created_cards == 0:

            self.ui.textEdit.append(
                (
                    # "Помилка: прилади знайдено, "
                    # "але жодну GUI-картку створити не вдалося."
                    self.tr("ui_device_cards_error")
                )
            )

            self.butt_search_dev.setEnabled(
                True
            )

            if self.butt_system_start:
                self.butt_system_start.setEnabled(
                    False
                )

            if self.butt_system_stop:
                self.butt_system_stop.setEnabled(
                    False
                )

            return

        # ============================================================
        # 10. СИНХРОНИЗИРУЕМ СОСТОЯНИЕ ЦИСТЕРН
        # ============================================================

        self.sync_devices_with_cisterns()

        # ============================================================
        # 11. ПЕРЕДАЁМ НАЧАЛЬНОЕ СОСТОЯНИЕ ZB
        #     В DeviceManager
        # ============================================================

        self.sync_cisterns_to_manager.emit(
            self.cistern_dict.copy()
        )

        # ============================================================
        # 12. ПОИСК ЗАВЕРШЁН
        # ============================================================

        self.butt_search_dev.setEnabled(
            True
        )

        # Есть хотя бы одна корректная рабочая карточка —
        # разрешаем запуск опроса.
        if self.butt_system_start:

            self.butt_system_start.setEnabled(
                True
            )

        if self.butt_system_stop:

            self.butt_system_stop.setEnabled(
                False
            )



    

    def on_objects_error(self, source: str, message: str):
        """
            Обрабатывает ошибки, возникшие в объектах созданных классов            
                Параметры:
                    source  - источник ошибки (например, "config.txt")
                    message - текст ошибки (например, "Контрольная сумма не совпадает")
            
            Выводит сообщение в textEdit, чтобы администратор видел проблему.
        """
        self.ui.textEdit.append(f"{self.tr("error")}  {source} : {message}")
        if getattr(self.device_manager, "running", False):
            return
        # Разблокируем кнопку поиска при ошибке        
        self.butt_search_dev.setEnabled(True)

        # Старт и Стоп неактивны - приборов нет    
        self.butt_system_start.setEnabled(False)    
        self.butt_system_stop.setEnabled(False)


    def load_cistern_data(self, json_file: str):
        """
        Завантажує стан цистерн ZB1-ZB9 з JSON-файлу.

        Для актуальної конфігурації WROCLAW використовуються
        тільки 9 цистерн:

            ZB1, ZB2     -> група "A"
            ZB3          -> група "reserve"
            ZB4 ... ZB9  -> група "B"

        Для кожної цистерни зберігаються:
            full      - ознака заповненості;
            isotopes  - список раніше визначених ізотопів;
            group     - група алгоритму ідентифікації.

        Метод захищений від:
            - відсутності cistern.json;
            - пошкодженого JSON;
            - неправильного типу кореневого об'єкта;
            - неправильних номерів цистерн;
            - неправильного типу запису окремої цистерни;
            - неправильного типу поля full;
            - неправильного типу поля isotopes;
            - відсутніх записів ZB1-ZB9;
            - застарілих записів цистерн 10-20.

        Група цистерни визначається її фізичною позицією,
        а не значенням з JSON-файлу. Це виключає ситуацію,
        коли через пошкоджений або застарілий cistern.json
        для цистерни буде вибрано неправильний алгоритм.
        """

        # ============================================================
        # 1. СТВОРЮЄМО ЕТАЛОННУ СТРУКТУРУ ДЛЯ ZB1-ZB9
        # ============================================================

        # Словник заповненості цистерн.
        # За замовчуванням усі цистерни вважаються порожніми.
        self.cistern_dict = {
            i: False
            for i in range(1, 10)
        }

        # Словник раніше визначених ізотопів.
        # За замовчуванням список для кожної цистерни порожній.
        self.cistern_isotopes = {
            i: []
            for i in range(1, 10)
        }

        # Група алгоритму визначається жорстко за позицією цистерни.
        #
        # ZB1-ZB2 -> F-18 + Tc-99m
        # ZB3     -> резервний алгоритм усіх п'яти ізотопів
        # ZB4-ZB9 -> I-131 + Lu-177 + Y-90
        self.cistern_groups = {
            1: "A",
            2: "A",
            3: "reserve",
            4: "B",
            5: "B",
            6: "B",
            7: "B",
            8: "B",
            9: "B",
        }

        # Ознака того, що файл необхідно привести
        # до актуальної повної структури ZB1-ZB9.
        need_rewrite = False

        # ============================================================
        # 2. НАМАГАЄМОСЯ ПРОЧИТАТИ ІСНУЮЧИЙ ФАЙЛ
        # ============================================================

        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            # Кореневий JSON-об'єкт обов'язково повинен бути словником:
            #
            # {
            #     "1": {...},
            #     "2": {...}
            # }
            #
            # Якщо там список, число, рядок тощо —
            # файл структурно неправильний.
            if not isinstance(data, dict):
                raise ValueError(
                    "Кореневий об'єкт cistern.json повинен бути словником."
                )

            # ========================================================
            # 3. ЗАВАНТАЖУЄМО ТІЛЬКИ КОРЕКТНІ ЗАПИСИ ZB1-ZB9
            # ========================================================

            for key, value in data.items():

                # ----------------------------------------------------
                # Перевіряємо номер цистерни
                # ----------------------------------------------------

                try:
                    position = int(key)
                except (TypeError, ValueError):
                    print(
                        f"Некоректний номер цистерни у {json_file}: "
                        f"{key!r}. Запис пропущено."
                    )
                    need_rewrite = True
                    continue

                # В актуальній системі існують тільки ZB1-ZB9.
                if position < 1 or position > 9:
                    print(
                        f"Застарілий або некоректний запис ZB{position} "
                        f"у {json_file}. Запис пропущено."
                    )
                    need_rewrite = True
                    continue

                # ----------------------------------------------------
                # Перевіряємо структуру запису
                # ----------------------------------------------------

                if not isinstance(value, dict):
                    print(
                        f"Некоректні дані для ZB{position} "
                        f"у {json_file}. Використано значення за замовчуванням."
                    )
                    need_rewrite = True
                    continue

                # ----------------------------------------------------
                # Завантажуємо full
                # ----------------------------------------------------

                full_value = value.get("full", False)

                # Не використовуємо просто bool(full_value), тому що,
                # наприклад:
                #
                #     bool("false") == True
                #
                # що могло б помилково позначити цистерну як заповнену.
                if isinstance(full_value, bool):
                    self.cistern_dict[position] = full_value
                else:
                    print(
                        f"Некоректне поле 'full' для ZB{position} "
                        f"у {json_file}. Використано False."
                    )
                    self.cistern_dict[position] = False
                    need_rewrite = True

                # ----------------------------------------------------
                # Завантажуємо список ізотопів
                # ----------------------------------------------------

                isotopes_value = value.get("isotopes", [])

                if isinstance(isotopes_value, list):
                    # Зберігаємо тільки рядкові значення.
                    #
                    # Це захищає подальший код від випадкових
                    # чисел, словників або інших об'єктів у JSON.
                    valid_isotopes = [
                        isotope
                        for isotope in isotopes_value
                        if isinstance(isotope, str)
                    ]

                    self.cistern_isotopes[position] = valid_isotopes

                    # Якщо частина значень була відкинута,
                    # файл треба нормалізувати.
                    if len(valid_isotopes) != len(isotopes_value):
                        need_rewrite = True

                else:
                    print(
                        f"Некоректне поле 'isotopes' для ZB{position} "
                        f"у {json_file}. Використано порожній список."
                    )
                    self.cistern_isotopes[position] = []
                    need_rewrite = True

                # ----------------------------------------------------
                # Поле group з файлу навмисно НЕ використовуємо.
                # ----------------------------------------------------
                #
                # Група є характеристикою позиції цистерни,
                # а не змінним станом.
                #
                # Тому:
                #   ZB1-ZB2 -> A
                #   ZB3     -> reserve
                #   ZB4-ZB9 -> B
                #
                # завжди визначаються self.cistern_groups.

                expected_group = self.cistern_groups[position]

                if value.get("group") != expected_group:
                    need_rewrite = True

            # --------------------------------------------------------
            # Перевіряємо, чи присутні всі ZB1-ZB9
            # --------------------------------------------------------

            expected_positions = {
                str(i)
                for i in range(1, 10)
            }

            actual_positions = {
                str(key)
                for key in data.keys()
                if str(key).isdigit()
                and 1 <= int(key) <= 9
            }

            if actual_positions != expected_positions:
                need_rewrite = True

        # ============================================================
        # 4. ФАЙЛ ВІДСУТНІЙ
        # ============================================================

        except FileNotFoundError:
            print(
                f"Файл {json_file} відсутній. "
                f"Буде створено новий файл для ZB1-ZB9."
            )

            need_rewrite = True

        # ============================================================
        # 5. JSON СИНТАКСИЧНО ПОШКОДЖЕНИЙ
        # ============================================================

        except json.JSONDecodeError as error:
            print(
                f"Файл {json_file} містить пошкоджений JSON: {error}. "
                f"Буде створено коректну структуру ZB1-ZB9."
            )

            need_rewrite = True

        # ============================================================
        # 6. JSON МАЄ НЕПРАВИЛЬНУ СТРУКТУРУ
        # ============================================================

        except (TypeError, ValueError) as error:
            print(
                f"Некоректна структура файлу {json_file}: {error}. "
                f"Буде створено коректну структуру ZB1-ZB9."
            )

            need_rewrite = True

        # ============================================================
        # 7. ІНШІ ПОМИЛКИ ЧИТАННЯ ФАЙЛУ
        # ============================================================

        except OSError as error:
            # Помилка файлової системи не повинна валити запуск
            # всього застосунку.
            #
            # У пам'яті залишаються безпечні значення,
            # створені на початку методу.
            print(
                f"Не вдалося прочитати файл {json_file}: {error}. "
                f"Використовуються значення за замовчуванням."
            )

            # Тут не намагаємося одразу перезаписувати файл,
            # оскільки причина може бути у відсутності прав,
            # недоступному диску тощо.
            return

        # ============================================================
        # 8. НОРМАЛІЗУЄМО ФАЙЛ ПРИ НЕОБХІДНОСТІ
        # ============================================================

        if need_rewrite:

            export_data = {}

            for position in range(1, 10):
                export_data[str(position)] = {
                    "full": self.cistern_dict[position],
                    "isotopes": self.cistern_isotopes[position],
                    "group": self.cistern_groups[position],
                }

            try:
                # На випадок, якщо каталог config відсутній,
                # створюємо його перед записом.
                directory = os.path.dirname(json_file)

                if directory:
                    os.makedirs(directory, exist_ok=True)

                # ----------------------------------------------------
                # АТОМАРНИЙ ЗАПИС
                # ----------------------------------------------------
                #
                # Спочатку записуємо повний JSON у тимчасовий файл.
                # Тільки після успішного завершення запису
                # замінюємо основний cistern.json.
                #
                # Це зменшує ризик залишити напівзаписаний JSON,
                # наприклад, при аварійному завершенні програми
                # безпосередньо під час запису.

                temp_file = json_file + ".tmp"

                with open(temp_file, "w", encoding="utf-8") as f:
                    json.dump(
                        export_data,
                        f,
                        ensure_ascii=False,
                        indent=4
                    )

                    # Гарантуємо передачу даних з буфера Python
                    # операційній системі перед заміною файлу.
                    f.flush()
                    os.fsync(f.fileno())

                # os.replace() замінює старий файл новим.
                # На одному файловому томі ця операція є атомарною.
                os.replace(temp_file, json_file)

                print(
                    f"Файл {json_file} приведено до актуальної "
                    f"структури ZB1-ZB9."
                )

            except OSError as error:
                # Навіть якщо файл не вдалося оновити,
                # програма продовжує працювати з коректною
                # структурою self.cistern_dict у пам'яті.
                print(
                    f"Не вдалося оновити файл {json_file}: {error}"
                )

                # Якщо тимчасовий файл залишився після помилки,
                # намагаємося його видалити.
                temp_file = json_file + ".tmp"

                try:
                    if os.path.exists(temp_file):
                        os.remove(temp_file)
                except OSError:
                    pass



    def sync_devices_with_cisterns(self):
        """
        Синхронизирует GUI-карточки ZB с текущим состоянием
        self.cistern_dict.

        При реальном изменении состояния цистерны:

            empty -> full
            full  -> empty

        выполняется:

            1. Обновление состояния GUI.
            2. Сброс текущего спектрального накопления.
            3. Сброс истории алгоритма.
            4. Очистка старого спектрального результата в Bridge/PLC.
            5. Запись системного события:
                cistern_filled
                cistern_drained

        ВАЖНО:

        После изменения содержимого цистерны результаты предыдущего
        спектрального анализа больше не относятся к текущему содержимому.

        Поэтому в Bridge необходимо явно передать:

            ready_to_drain = 0

        и очистить ВСЕ предусмотренные для данной ZB изотопные слоты.

        Формат каждого слота соответствует контракту
        ModBusBridgeService:

            id              - номер физического слота PLC;
            name            - код изотопа;
            activity        - активность;
            concentration   - концентрация.

        Для очистки:

            name = 0
            activity = 0.0
            concentration = 0.0

        Количество слотов:

            ZB1-ZB2  -> 2
            ZB3      -> 5
            ZB4-ZB9  -> 3
        """

        # ============================================================
        # 1. УБЕЖДАЕМСЯ, ЧТО ДАННЫЕ ЦИСТЕРН ЗАГРУЖЕНЫ
        # ============================================================

        if not self.cistern_dict:

            self.load_cistern_data(
                "config/cistern.json"
            )

        # ============================================================
        # 2. ПЕРЕБИРАЕМ GUI-КАРТОЧКИ
        # ============================================================

        for serial_number, card in self.cards_by_sn.items():

            # --------------------------------------------------------
            # CZ не имеют состояния fullness.
            # --------------------------------------------------------

            if not isinstance(
                card,
                DeviceCardBarrel
            ):
                continue

            try:

                # ====================================================
                # 3. ОПРЕДЕЛЯЕМ ПОЗИЦИЮ ZB
                # ====================================================

                posit = getattr(
                    card,
                    "posit_number",
                    None
                )

                if posit is None:

                    self.ui.textEdit.append(
                        (
                            "Помилка синхронізації цистерни: "
                            f"для SN {serial_number} "
                            "не визначено posit_number."
                        )
                    )

                    continue

                try:

                    posit = int(posit)

                except (TypeError, ValueError):

                    self.ui.textEdit.append(
                        (
                            "Помилка синхронізації цистерни: "
                            f"некоректна позиція '{posit}' "
                            f"для SN {serial_number}."
                        )
                    )

                    continue

                # ====================================================
                # 4. ПРОВЕРЯЕМ ZB1-ZB9
                # ====================================================

                if not 1 <= posit <= 9:

                    self.ui.textEdit.append(
                        (
                            "Помилка синхронізації цистерни: "
                            f"позиція ZB{posit} "
                            f"для SN {serial_number} "
                            "поза допустимим діапазоном 1..9."
                        )
                    )

                    continue

                # ====================================================
                # 5. СТАРОЕ И НОВОЕ СОСТОЯНИЕ
                # ====================================================

                old_full = bool(
                    getattr(
                        card,
                        "is_full",
                        False
                    )
                )

                new_full = bool(
                    self.cistern_dict.get(
                        posit,
                        False
                    )
                )

                # ====================================================
                # 6. СОСТОЯНИЕ НЕ ИЗМЕНИЛОСЬ
                # ============================================================
                #
                # Это очень важно.
                #
                # Нельзя очищать спектральные результаты при каждом
                # периодическом чтении fullness.
                #
                # Очистка выполняется только при РЕАЛЬНОМ переходе:
                #
                #     empty -> full
                #
                # или:
                #
                #     full -> empty
                # ====================================================

                if old_full == new_full:
                    continue

                # ====================================================
                # 7. ОБНОВЛЯЕМ GUI
                # ============================================================

                card.set_barrel_image(
                    new_full
                )

                # ====================================================
                # 8. СБРАСЫВАЕМ ТЕКУЩИЙ СПЕКТРАЛЬНЫЙ ЦИКЛ
                # ============================================================

                if hasattr(
                    card,
                    "reset_spectrum"
                ):

                    card.reset_spectrum()
                
                if hasattr(
                    card, 
                    "reset_activity_display"
                ):
                    
                    card.reset_activity_display()

                if not new_full:
                    card.spectrum_session_started_at = None
                    card.spectrum_session_start_monotonic = None
                    card.spectrum_display_timer.stop()

                    if card.spectrum_started_label:
                        card.spectrum_started_label.setText("—")
                    if card.spectrum_ongoing_label:
                        card.spectrum_ongoing_label.setText("—")

                # ====================================================
                # 9. СБРАСЫВАЕМ ИСТОРИЮ АЛГОРИТМА
                # ============================================================
                #
                # После смены содержимого цистерны история предыдущего
                # содержимого использоваться больше не должна.
                # ====================================================

                if hasattr(
                    card,
                    "clear_history"
                ):

                    card.clear_history()

                # ====================================================
                # 10. ОПРЕДЕЛЯЕМ КОЛИЧЕСТВО ИЗОТОПНЫХ СЛОТОВ PLC
                # ============================================================
                #
                # Согласно контракту ModBusBridgeService:
                #
                #     ZB1-ZB2 : 2 слота
                #     ZB3     : 5 слотов
                #     ZB4-ZB9 : 3 слота
                # ====================================================

                if posit in (1, 2):

                    isotope_count = 2

                elif posit == 3:

                    isotope_count = 5

                else:

                    isotope_count = 3

                # ====================================================
                # 11. ФОРМИРУЕМ ПОЛНЫЙ МАССИВ ОЧИСТКИ ИЗОТОПОВ
                # ============================================================
                #
                # ВАЖНО:
                #
                # id НЕ является кодом изотопа.
                #
                # id — номер слота PLC.
                #
                # Для очистки слота:
                #
                #     id            остаётся 1..N
                #     name          = 0
                #     activity      = 0.0
                #     concentration = 0.0
                #
                # Пустой массив isotopes передавать нельзя:
                # старые значения PLC тогда могут остаться.
                # ====================================================

                isotopes_reset = []

                for isotope_id in range(
                    1,
                    isotope_count + 1
                ):

                    isotopes_reset.append(
                        {
                            "id": isotope_id,
                            "name": 0,
                            "activity": 0.0,
                            "concentration": 0.0
                        }
                    )

                # ====================================================
                # 12. ФОРМИРУЕМ ЧАСТИЧНОЕ ОБНОВЛЕНИЕ ZB
                # ============================================================
                #
                # SN, PAED, temperature и состояния детекторов здесь
                # не передаём.
                #
                # Их значения не изменились из-за смены fullness.
                #
                # Меняем только данные, которые относятся непосредственно
                # к предыдущему содержимому цистерны:
                #
                #     ready_to_drain
                #     isotopes
                # ====================================================

                spectrum_reset_update = {
                    "number": posit,
                    "ready_to_drain": 0,
                    "isotopes": isotopes_reset
                }

                # ====================================================
                # 13. ПЕРЕДАЁМ ОЧИСТКУ В BRIDGE
                # ============================================================
                #
                # _send_zb_data() одновременно обновит локальный кэш.
                #
                # Поэтому если Bridge сейчас отключён:
                #
                #     - состояние не потеряется;
                #     - в кэше уже будут нулевые результаты;
                #     - после reconnect _resync_bridge_state()
                #       повторно передаст их в Bridge.
                # ====================================================

                self._send_zb_data(
                    [spectrum_reset_update]
                )

                # ====================================================
                # 14. СООБЩЕНИЕ ОПЕРАТОРУ
                # ============================================================

                if new_full:

                    self.ui.textEdit.append(
                        (
                            # f"Цистерна №{posit} заповнена. "
                            # "Спектр, історію та попередні "
                            # "результати ідентифікації скинуто."
                            f"{self.tr("barrel_name")} №{posit} {self.tr("cistern_full")}. "
                            f"{self.tr("spectre_reset")}"
                        )
                    )

                else:

                    self.ui.textEdit.append(
                        (
                            # f"Цистерна №{posit} спорожнена. "
                            # "Спектр, історію та попередні "
                            # "результати ідентифікації скинуто."
                            f"{self.tr("barrel_name")} №{posit} {self.tr("cistern_emptied")}. "
                            f"{self.tr("spectre_reset")}"
                        )
                    )

                # ====================================================
                # 15. ФОРМИРУЕМ СИСТЕМНОЕ СОБЫТИЕ
                # ============================================================

                if new_full:

                    event_type = "cistern_filled"

                    event_description = (
                        f"{self.tr("cistern_label")} {posit} {self.tr("cistern_full")}."
                    )

                else:

                    event_type = "cistern_drained"

                    event_description = (
                        f"{self.tr("cistern_label")}{posit} {self.tr("cistern_emptied")}."
                    )

                # ====================================================
                # 16. СОХРАНЯЕМ СИСТЕМНОЕ СОБЫТИЕ
                # ============================================================
                #
                # Ошибка БД не должна отменять уже выполненную
                # синхронизацию состояния цистерны.
                # ====================================================

                try:

                    self.on_system_event(
                        serial_number,
                        event_type,
                        event_description
                    )

                except Exception as event_error:

                    self.ui.textEdit.append(
                        (
                            #"[DB] Помилка збереження системної події "
                            f"{self.tr("error_system_event_save")}"
                            f"'{event_type}' для ZB{posit}, "
                            f"SN {serial_number}: {event_error}"
                        )
                    )

            # ========================================================
            # 17. ОШИБКА ОДНОЙ ZB НЕ ОСТАНАВЛИВАЕТ ОСТАЛЬНЫЕ
            # ========================================================

            except Exception as e:

                self.ui.textEdit.append(
                    (
                        # "Помилка синхронізації "
                        # f"ZB для SN {serial_number}: {e}"
                         f"{self.tr("error_sync_cist")} {serial_number}: {e}"
                    )
                )

                continue


    def cleanup(self):
        """
        Корректно и последовательно завершает приложение.

        Порядок завершения:

            1. Запрещаем автоматическое восстановление Bridge/PLC.
            2. Останавливаем служебные GUI-таймеры PLC.
            3. Завершаем ModBusBridgeClient.
            4. Останавливаем процесс ModBusBridgeService.
            5. Гарантированно выполняем DeviceManager.stop_all()
               в собственном потоке DeviceManager.
            6. Завершаем QThread DeviceManager.
            7. Записываем событие app_stop.
            8. Сохраняем оставшиеся буферы БД и закрываем SQLite.

        ВАЖНО:
            DeviceManager должен быть полностью остановлен ДО закрытия БД,
            потому что он содержит ссылку на DatabaseManager.

            Повторный вызов cleanup() безопасно игнорируется.
        """

        # ============================================================
        # 1. ЗАЩИТА ОТ ПОВТОРНОГО ВХОДА
        # ============================================================
        #
        # cleanup() является процедурой полного завершения программы.
        # Она не должна выполняться параллельно или повторно.
        # ============================================================

        if getattr(self, "_cleanup_started", False):
            return

        self._cleanup_started = True

        # ============================================================
        # 2. ЗАПРЕЩАЕМ АВТОМАТИЧЕСКОЕ ВОССТАНОВЛЕНИЕ BRIDGE
        # ============================================================
        #
        # После начала shutdown никакое завершение Bridge
        # не должно восприниматься как авария с последующим restart.
        # ============================================================

        self._plc_connection_requested = False

        restart_timer = getattr(
            self,
            "_bridge_restart_timer",
            None
        )

        if (
            restart_timer is not None
            and restart_timer.isActive()
        ):
            restart_timer.stop()

        # ============================================================
        # 3. ОСТАНАВЛИВАЕМ МОНИТОР АКТУАЛЬНОСТИ PLC
        # ============================================================

        plc_monitor_timer = getattr(
            self,
            "_plc_fullness_monitor_timer",
            None
        )

        if (
            plc_monitor_timer is not None
            and plc_monitor_timer.isActive()
        ):
            plc_monitor_timer.stop()

        # ============================================================
        # 4. ЗАВЕРШАЕМ PYTHON -> BRIDGE
        # ============================================================
        #
        # shutdown():
        #
        #   - запрещает reconnect;
        #   - закрывает socket;
        #   - останавливает reader/reconnect threads;
        #   - ожидает их завершения.
        # ============================================================

        if (
            hasattr(self, "modbus_client")
            and self.modbus_client is not None
        ):

            try:

                self.ui.textEdit.append(
                    #"[Bridge] Закриття з'єднання з Bridge..."
                    self.tr("bridge_connection_closing")
                )

                self.modbus_client.shutdown()

                self.ui.textEdit.append(
                    # "[Bridge] З'єднання з Bridge закрито"
                    self.tr("bridge_connection_closed")
                )

            except Exception as e:

                self.ui.textEdit.append(
                    (
                        # "[Bridge] Помилка завершення "
                        # f"ModBusBridgeClient: {e}"
                        f"{self.tr("bridge_closing_error_client")} {e}"
                    )
                )

        # ============================================================
        # 5. ОСТАНАВЛИВАЕМ C++ BRIDGE
        # ============================================================
        #
        # Сначала остановлен Python-клиент, поэтому никакого нового
        # сетевого обмена с Bridge уже возникнуть не должно.
        # ============================================================

        try:

            self.stop_bridge()

        except Exception as e:

            self.ui.textEdit.append(
                (
                    # "[Bridge] Помилка завершення "
                    # f"ModBusBridgeService: {e}"
                    f"{self.tr("bridge_closing_error_service")} {e}"
                )
            )

        # ============================================================
        # 6. ОСТАНАВЛИВАЕМ DEVICEMANAGER
        # ============================================================
        #
        # КРИТИЧЕСКИЙ МОМЕНТ.
        #
        # DeviceManager принадлежит отдельному QThread.
        # Поэтому напрямую вызывать:
        #
        #     self.device_manager.stop_all()
        #
        # нельзя.
        #
        # Но обычный QueuedConnection здесь тоже недостаточен:
        # cleanup() должен ДОСТОВЕРНО знать, что stop_all()
        # завершился, прежде чем выполнять thread.quit()
        # и закрывать БД.
        #
        # Поэтому при работающем потоке используется
        # BlockingQueuedConnection.
        # ============================================================

        device_thread = getattr(
            self,
            "device_manager_thread",
            None
        )

        device_manager = getattr(
            self,
            "device_manager",
            None
        )

        if (
            device_manager is not None
            and device_thread is not None
            and device_thread.isRunning()
        ):

            try:

                QMetaObject.invokeMethod(
                    device_manager,
                    "stop_all",
                    Qt.ConnectionType.BlockingQueuedConnection
                )

            except Exception as e:

                self.ui.textEdit.append(
                    (
                        # "Помилка при зупинці "
                        # f"DeviceManager: {e}"
                         f"{self.tr("bridge_error_devicemanager_stop")} {e}"
                    )
                )

        # ============================================================
        # 7. ЗАВЕРШАЕМ ПОТОК DEVICEMANAGER
        # ============================================================
        #
        # После BlockingQueuedConnection мы уже знаем, что:
        #
        #   running = False;
        #   poll_timer остановлен;
        #   error_timer остановлен;
        #   COM-порт закрыт;
        #   текущий запрос сброшен.
        #
        # Теперь можно завершать event loop самого QThread.
        # ============================================================

        if (
            device_thread is not None
            and device_thread.isRunning()
        ):

            device_thread.quit()

            # В нормальной ситуации поток должен завершиться быстро.
            #
            # Даём ему достаточно времени для штатного выхода.
            if not device_thread.wait(5000):

                # ----------------------------------------------------
                # АВАРИЙНЫЙ РЕЗЕРВ
                # ----------------------------------------------------
                #
                # terminate() небезопасен и поэтому НЕ является
                # нормальным способом остановки потока.
                #
                # Здесь он используется только как последний резерв,
                # если поток вопреки штатной процедуре не завершился.
                #
                # Это лучше, чем позволить уничтожить работающий
                # QThread при завершении QApplication.
                # ----------------------------------------------------

                self.ui.textEdit.append(
                    (
                        # "Попередження: потік DeviceManager "
                        # "не завершився штатно. "
                        # "Виконується аварійна зупинка."
                        self.tr("bridge_error_devicemanager_thread")
                    )
                )

                device_thread.terminate()
                device_thread.wait()

        # ============================================================
        # 8. СОХРАНЯЕМ СОБЫТИЕ О ЗАВЕРШЕНИИ ПРОГРАММЫ
        # ============================================================
        #
        # Это выполняется ДО DatabaseManager.close(), пока SQLite
        # гарантированно ещё доступен.
        #
        # Ошибка записи события не должна помешать последующей
        # попытке сохранить измерительные буферы.
        # ============================================================

        db_manager = getattr(
            self,
            "db_manager",
            None
        )

        if db_manager is not None:

            try:

                db_manager.save_system_event(
                    None,
                    "app_stop",
                    self.tr("db_program_stop")
                )

            except Exception as e:

                self.ui.textEdit.append(
                    (
                        # "[DB] Помилка збереження події "
                        # f"app_stop: {e}"
                        f"{self.tr("bridge_error_systemevent_save")} {e}"
                    )
                )

            # ========================================================
            # 9. СОХРАНЯЕМ БУФЕРЫ И ЗАКРЫВАЕМ БД
            # ========================================================
            #
            # DatabaseManager.close() самостоятельно:
            #
            #   - останавливает wall_timer;
            #   - останавливает cistern_timer;
            #   - останавливает cleanup_timer;
            #   - сохраняет wall_buffer;
            #   - сохраняет cistern_buffer;
            #   - закрывает SQLite.
            #
            # Даже если app_stop сохранить не удалось, close()
            # всё равно обязательно выполняется.
            # ========================================================

            try:

                db_manager.close()

            except Exception as e:

                # На данном этапе программа уже завершается,
                # поэтому ошибку нельзя исправить повторным запуском
                # рабочего цикла.
                #
                # Но обязательно фиксируем её для оператора/лога.
                self.ui.textEdit.append(
                    (
                        # "[DB] Помилка при завершенні "
                        # f"роботи бази даних: {e}"
                        f"{self.tr("bridge_error_db_save")} {e}"
                    )
                )

        # ============================================================
        # 10. ЗАВЕРШЕНИЕ CLEANUP
        # ============================================================

        self.ui.textEdit.append(
            # "Програма завершена"
            self.tr("ui_program_ended")
        )



    def is_bridge_connected(self) -> bool:
        """
        Перевіряє, чи встановлено з'єднання з Bridge (ModBusBridgeClient).
        
        Вихід:
            True - якщо з'єднання активне
            False - якщо з'єднання відсутнє або клієнт не створено
        """
        if hasattr(self, 'modbus_client') and self.modbus_client is not None:
            return self.modbus_client.is_connected()
        return False


    def start_polling_and_test_system(self):
        """
        Запускает циклический опрос приборов.

        DeviceManager работает в отдельном QThread,
        поэтому запуск выполняется через queued-вызов start_all().
        """

        # ============================================================
        # 1. ПРОВЕРЯЕМ DEVICEMANAGER
        # ============================================================

        if self.device_manager is None:

            self.ui.textEdit.append(
                #"Помилка: DeviceManager не створено"
                self.tr("ui_polling_error_1")
            )

            return

        # ============================================================
        # 2. ПЕРЕДАЁМ КОМАНДУ START В ПОТОК DEVICEMANAGER
        # ============================================================

        try:

            invoked = QMetaObject.invokeMethod(
                self.device_manager,
                "start_all",
                Qt.ConnectionType.QueuedConnection
            )

        except Exception as e:

            self.ui.textEdit.append(
                (
                    #"Помилка запуску системи: "
                    f"{self.tr("ui_polling_error_2")}"
                    f"{e}"
                )
            )

            return

        # ============================================================
        # 3. ПРОВЕРЯЕМ, ЧТО QT ПРИНЯЛ КОМАНДУ
        # ============================================================

        if not invoked:

            self.ui.textEdit.append(
                # "Помилка: не вдалося передати команду "
                # "запуску в потік DeviceManager"
                self.tr("ui_polling_error_3")
            )

            return

        # ============================================================
        # 4. ОБНОВЛЯЕМ GUI
        # ============================================================

        if self.butt_replace_device:
            self.butt_replace_device.setEnabled(False)

        if hasattr(self, "butt_search_dev"):
            self.butt_search_dev.setEnabled(False)

        if self.butt_system_start:
            self.butt_system_start.setEnabled(False)

        if self.butt_system_stop:
            self.butt_system_stop.setEnabled(True)

        self.ui.textEdit.append(
            self.tr("ui_system_started")
        )

        for card in self.cards_by_sn.values():
            if isinstance(card, DeviceCardBarrel):
                card.unfreeze_spectrum_timer()
                   
    def on_device_connection_status(
        self,
        serial_number: str,
        connected: bool,
        crc_error: bool
    ):
        """
        Обрабатывает текущее состояние связи прибора.

        Правила:

            connected=False
                -> текущий запрос завершился timeout;
                -> GUI показывает отсутствие связи;
                -> для CZ последнее числовое значение температуры
                сохраняется, но temperature_valid снимается.

            connected=True, crc_error=True
                -> пакет физически получен, но повреждён;
                -> это НЕ считается восстановлением после
                подтверждённой потери прибора.

            connected=True, crc_error=False
                -> получен корректный пакет.

        Событие connection_restored создаётся только для прибора,
        который ранее был подтверждённо признан потерянным после
        5 последовательных неответов.

        В текущей штатной логике после 5 неответов такой прибор
        больше не опрашивается и далее должен проходить процедуру
        замены. Проверку connection_restored здесь сохраняем как
        защитный механизм на случай корректного ответа, пришедшего
        до окончательного прекращения обмена.
        """

        # ============================================================
        # 1. НАХОДИМ GUI-КАРТОЧКУ ПРИБОРА
        # ============================================================

        card = self.cards_by_sn.get(
            serial_number
        )

        # ============================================================
        # 2. ОБНОВЛЯЕМ GUI-СОСТОЯНИЕ СВЯЗИ
        # ============================================================

        if card:

            card.set_connection_status(
                connected,
                crc_error
            )

            # ========================================================
            # 3. TIMEOUT ДЛЯ НАСТЕННОГО ПРИБОРА CZ
            # ========================================================
            #
            # Последнее успешно полученное числовое значение
            # температуры НЕ уничтожаем.
            #
            # Timestamp последнего успешного измерения также
            # НЕ изменяем.
            #
            # Но после потери связи мы больше не можем считать
            # сохранённую температуру актуально подтверждённой.
            #
            # Поэтому следующая запись RadDose в БД получит:
            #
            #     temperature_valid = False
            #
            # при сохранённом:
            #
            #     last_temperature
            #     last_temperature_timestamp
            # ========================================================

            # if (
            #     not connected
            #     and getattr(
            #         card,
            #         "location_type",
            #         None
            #     ) == "room"
            # ):

            #     if hasattr(
            #         card,
            #         "temperature_valid"
            #     ):
            #         card.temperature_valid = False
            if not connected and card:
                card.temperature_valid = False

        # ============================================================
        # 4. ПРОВЕРЯЕМ НАЛИЧИЕ СПИСКА ПОДТВЕРЖДЁННО
        #    ПОТЕРЯННЫХ ПРИБОРОВ
        # ============================================================

        if not hasattr(
            self,
            "_confirmed_offline_devices"
        ):
            return

        # ============================================================
        # 5. ПРИБОР НЕ БЫЛ ПОДТВЕРЖДЁННО ПОТЕРЯН
        # ============================================================

        if (
            serial_number
            not in self._confirmed_offline_devices
        ):
            return

        # ============================================================
        # 6. ВОССТАНОВЛЕНИЕМ СЧИТАЕТСЯ ТОЛЬКО
        #    ПОЛНОСТЬЮ КОРРЕКТНЫЙ ОТВЕТ
        # ============================================================

        if not connected:
            return

        if crc_error:
            return

        # ============================================================
        # 7. УДАЛЯЕМ ПРИБОР ИЗ МНОЖЕСТВА OFFLINE
        # ============================================================

        self._confirmed_offline_devices.discard(
            serial_number
        )

        # ============================================================
        # 8. СОХРАНЯЕМ СИСТЕМНОЕ СОБЫТИЕ
        # ============================================================

        try:

            self.on_system_event(
                serial_number,
                "connection_restored",
                (
                    # "Зв'язок з приладом відновлено "
                    # "після підтвердженої втрати зв'язку."
                    self.tr("ui_system_event_connection_established")
                )
            )

        except Exception as e:

            # Ошибка БД не должна ломать обработку GUI
            # или цикл работы программы.

            self.ui.textEdit.append(
                (
                    # "[DB] Помилка збереження системної події "
                    # f"'connection_restored' для SN "
                    f"{self.tr("ui_system_event_error_saving")}"
                    f"{serial_number}: {e}"
                )
            )



    def on_device_missing(self, serial_number: str):
        """
        Обрабатывает подтверждённый выход прибора из строя.

        Метод вызывается DeviceManager только после пяти
        последовательных неответов прибора.

        После этого:

            1. прибор считается подтверждённо offline;
            2. незавершённый спектральный цикл удаляется;
            3. оператору разрешается выполнить замену прибора;
            4. запоминается SN неисправного прибора;
            5. в состояние Bridge записывается device_connection = 0.

        ВАЖНО:

            device_connection = 0 должен попасть в локальный Python-кэш
            даже тогда, когда Bridge в данный момент отключён.

            Поэтому здесь нельзя делать ранний:

                if not self.is_bridge_connected():
                    return

            и нельзя напрямую использовать:

                modbus_client.send_zb(...)
                modbus_client.send_cz(...)

            Для передачи используются _send_zb_data() / _send_cz_data(),
            которые сначала обновляют локальное состояние Python.
        """

        # ============================================================
        # 1. МНОЖЕСТВО ПОДТВЕРЖДЁННО НЕИСПРАВНЫХ ПРИБОРОВ
        # ============================================================

        if not hasattr(
            self,
            "_confirmed_offline_devices"
        ):
            self._confirmed_offline_devices = set()

        self._confirmed_offline_devices.add(
            serial_number
        )

        # ============================================================
        # 2. РАЗРЕШАЕМ ОПЕРАТОРУ ЗАМЕНУ ПРИБОРА
        # ============================================================

        if (
            hasattr(self, "butt_replace_device")
            and self.butt_replace_device
        ):
            self.butt_replace_device.setEnabled(
                True
            )

        # ============================================================
        # 3. ЗАПОМИНАЕМ SN НЕИСПРАВНОГО ПРИБОРА
        # ============================================================

        self.missing_device_sn = serial_number

        # ============================================================
        # 4. ИЩЕМ GUI-КАРТОЧКУ ПРИБОРА
        # ============================================================

        card = self.cards_by_sn.get(
            serial_number
        )

        if card is None:

            self.ui.textEdit.append(
                (
                    # "Помилка обробки втрати зв'язку: "
                    # f"картку приладу SN {serial_number} не знайдено."
                    f"{self.tr("ui_ondevice_error_1")} {serial_number} {self.tr("not_found")}."
                )
            )

            return

        # ============================================================
        # 5. ПРЕРЫВАЕМ НЕЗАВЕРШЁННЫЙ СПЕКТРАЛЬНЫЙ ЦИКЛ
        # ============================================================
        #
        # Один обычный timeout НЕ сбрасывает спектр.
        #
        # Но сюда мы попадаем только после ПЯТИ последовательных
        # неответов, когда прибор уже окончательно признан неисправным.
        #
        # Поэтому незавершённый спектр такого прибора больше нельзя
        # использовать или продолжать после его замены.
        # ============================================================

        if (
            isinstance(card, DeviceCardBarrel)
            and getattr(
                card,
                "spectrum_active",
                False
            )
        ):

            card.reset_spectrum()

            self.ui.textEdit.append(
                (
                    # "Накопичення спектру перервано: "
                    # f"прилад SN {serial_number} "
                    # "не відповів 5 разів поспіль."
                    f"{self.tr("ui_ondevice_error_2")} {serial_number} {self.tr("ui_ondevice_error_2_1")}"
                )
            )

        # ============================================================
        # 6. ПРОВЕРЯЕМ НОМЕР ПОЗИЦИИ
        # ============================================================

        try:
            position = int(
                card.posit_number
            )

        except (TypeError, ValueError):

            self.ui.textEdit.append(
                (
                    # "Помилка передачі стану несправного приладу "
                    # f"SN {serial_number}: "
                    # f"некоректна позиція '{card.posit_number}'."
                    f"{self.tr("ui_ondevice_error_3")} {serial_number}: "
                    f"{self.tr("ui_ondevice_error_3_1")} '{card.posit_number}'."
                )
            )

            return

        # ============================================================
        # 7. ФОРМИРУЕМ ЧАСТИЧНОЕ ОБНОВЛЕНИЕ
        # ============================================================

        connection_update = {
            "number": position,
            "device_connection": 0
        }

        # ============================================================
        # 8. ПРИБОР ЦИСТЕРНЫ ZB
        # ============================================================

        if card.location_type == "cistern":

            if not 1 <= position <= 9:

                self.ui.textEdit.append(
                    (
                        # "Помилка передачі стану несправного приладу "
                        # f"SN {serial_number}: "
                        # f"позиція ZB{position} поза діапазоном 1..9."
                        f"{self.tr("ui_ondevice_error_4")} {serial_number}: "
                        f"{self.tr("ui_ondevice_error_4_1")}{position} {self.tr("ui_ondevice_error_4_2")}"
                    )
                )

                return

            # --------------------------------------------------------
            # Используем именно _send_zb_data().
            #
            # Даже если Bridge сейчас отсутствует, этот метод сохранит
            # device_connection=0 в _bridge_zb_state.
            #
            # После восстановления Bridge п.26 выполнит resync и PLC
            # получит правильное состояние прибора.
            # --------------------------------------------------------

            if not self._send_zb_data(
                [connection_update]
            ):

                # Отсутствие Bridge здесь НЕ является потерей состояния:
                # оно уже сохранено в Python-кэше.
                self.ui.textEdit.append(
                    (
                        # "[ZB] Стан втрати зв'язку збережено локально "
                        # f"для SN {serial_number}, ZB{position}. "
                        # "Передача в PLC буде виконана після "
                        # "відновлення Bridge."
                        f"{self.tr("ui_ondevice_error_5")} {serial_number}, ZB{position}. "
                        f"{self.tr("ui_ondevice_error_5_2")}"
                    )
                )

            return

        # ============================================================
        # 9. НАСТЕННЫЙ ПРИБОР CZ
        # ============================================================

        if card.location_type == "room":

            if not 1 <= position <= 3:

                self.ui.textEdit.append(
                    (
                        # "Помилка передачі стану несправного приладу "
                        # f"SN {serial_number}: "
                        # f"позиція CZ{position} поза діапазоном 1..3."
                        f"{self.tr("ui_ondevice_error_4")} {serial_number}: "
                        f"{self.tr("ui_ondevice_error_4_1_1")}{position} {self.tr("ui_ondevice_error_4_3")}"
                    )
                )

                return

            # --------------------------------------------------------
            # Аналогично ZB состояние сначала попадает
            # в локальный _bridge_cz_state.
            # --------------------------------------------------------

            if not self._send_cz_data(
                [connection_update]
            ):

                self.ui.textEdit.append(
                    (
                        # "[CZ] Стан втрати зв'язку збережено локально "
                        # f"для SN {serial_number}, CZ{position}. "
                        # "Передача в PLC буде виконана після "
                        # "відновлення Bridge."
                        f"{self.tr("ui_ondevice_error_5_1")} {serial_number}, CZ{position}. "
                        f"{self.tr("ui_ondevice_error_5_2")}"
                    )
                )

            return

        # ============================================================
        # 10. НЕИЗВЕСТНЫЙ ТИП РАЗМЕЩЕНИЯ
        # ============================================================

        self.ui.textEdit.append(
            (
                # "Помилка передачі стану несправного приладу "
                # f"SN {serial_number}: "
                # f"невідомий location_type '{card.location_type}'."
                f"{self.tr("ui_ondevice_error_3")} {serial_number}: "
                f"{self.tr("ui_ondevice_error_6")} '{card.location_type}'."
            )
        )



    def open_replace_dialog(self):
        """
        Открывает диалог замены приборов.

        Для процедуры ЗАМЕНЫ в список разрешённых приборов попадают
        только те активные приборы, которые ранее были окончательно
        признаны неисправными и находятся в
        self._confirmed_offline_devices.

        Это предотвращает случайную замену исправного прибора.

        Если одновременно отказало несколько приборов, оператор
        сможет выбрать любой из них.

        Неактивные приборы передаются отдельно для существующей
        функции их ручной активации.
        """

        # ============================================================
        # 1. ПОЛУЧАЕМ МНОЖЕСТВО ПОДТВЕРЖДЁННО НЕИСПРАВНЫХ ПРИБОРОВ
        # ============================================================

        # failed_serials = set(
        #     getattr(
        #         self,
        #         "_confirmed_offline_devices",
        #         set()
        #     )
        # )

        # # ============================================================
        # # 2. ЗАМЕНА РАЗРЕШЕНА ТОЛЬКО ПОСЛЕ ПОДТВЕРЖДЁННОГО ОТКАЗА
        # # ============================================================

        # if not failed_serials:

        #     QMessageBox.warning(
        #         self.ui,
        #         self.tr("ui_replace_title"),
        #         (
        #             self.tr("ui_replace_not_found")
        #         )
        #     )

        #     return

        # # ============================================================
        # # 3. ПОЛУЧАЕМ АКТИВНЫЕ ПРИБОРЫ ИЗ БД
        # # ============================================================

        # active_devices = (
        #     self.db_manager.get_all_active_devices()
        # )

        # # ============================================================
        # # 4. ОСТАВЛЯЕМ ТОЛЬКО ПОДТВЕРЖДЁННО НЕИСПРАВНЫЕ
        # # ============================================================

        # failed_devices = []

        # for device in active_devices:

        #     serial_number = str(
        #         device.get(
        #             "serial_number",
        #             ""
        #         )
        #     )

        #     if serial_number in failed_serials:
        #         failed_devices.append(
        #             device
        #         )

        # # ============================================================
        # # 5. ЗАЩИТА ОТ РАССИНХРОНИЗАЦИИ СОСТОЯНИЯ И БД
        # # ============================================================
        
        
        # if not failed_devices:

        #     QMessageBox.warning(
        #         self.ui,
        #         self.tr("ui_replace_title"),
        #         (
        #             self.tr("ui_replace_not_found_db")
        #         )
        #     )

        #     return

        # # ============================================================
        # # 6. ПОЛУЧАЕМ НЕАКТИВНЫЕ ПРИБОРЫ
        # # ============================================================

        # inactive_devices = (
        #     self.db_manager.get_inactive_devices()
        # )

        # # ============================================================
        # # 7. ОТКРЫВАЕМ ДИАЛОГ
        # # ============================================================
        # #
        # # В active_devices диалога передаём НЕ все активные приборы,
        # # а только подтверждённо неисправные.
        # #
        # # Поэтому combo_old_device физически не сможет предложить
        # # оператору исправный прибор для замены.
        # # ============================================================

        # dialog = DeviceReplaceDialog(
        #     self.db_manager,
        #     failed_devices,
        #     inactive_devices,
        #     parent=self.ui,
        #     app=self
        # )
        if getattr(self.device_manager, "running", False):
            QMessageBox.warning(
                self.ui,
                self.tr("ui_replace_title"),
                #"Спочатку зупиніть систему, потім виконайте заміну приладу."
                self.tr("dr_error_stop_replace_running")
            )
            return

        # dialog.exec()
        failed_serials = set(
            getattr(self, "_confirmed_offline_devices", set())
        )

        active_devices = self.db_manager.get_all_active_devices()
        failed_devices = [
            device for device in active_devices
            if str(device.get("serial_number", "")) in failed_serials
        ]
        inactive_devices = self.db_manager.get_inactive_devices()

        if not failed_devices and not inactive_devices:
            QMessageBox.warning(
                self.ui,
                self.tr("ui_replace_title"),
                self.tr("ui_replace_not_found_db"),
            )
            return

        dialog = DeviceReplaceDialog(
            self.db_manager,
            failed_devices,
            inactive_devices,
            parent=self.ui,
            app=self,
        )
        dialog.exec()



    def on_search_devices(self):
        """
            Запуск поиска приборов с блокировкой кнопки
        """
        # Блокируем кнопки поиска и опроса
        self.butt_search_dev.setEnabled(False)
        self.butt_system_start.setEnabled(False)    
        self.butt_system_stop.setEnabled(False)

        self.ui.textEdit.append(self.tr("ui_search_started"))
        # Запускаем поиск
        self.search_devices.emit()           



    def _normalize_spectrum(self, spectrum, T):
        """
        Корекція вхідного спектру на мертвий час та нормування по часу.

        Формула консультанта:
            sum_k = sum(k_i)
            T1 = T - DEAD_TIME_COEFF * sum_k
            n_i = k_i / T1

        Повертає list[float] довжиною 1023 або None, якщо вхідні
        дані не дозволяють виконати коректний розрахунок.
        """

        # ------------------------------------------------------------
        # 1. ПЕРЕВІРКА ЧАСУ T
        # ------------------------------------------------------------
        try:
            real_time = float(T)
        except (TypeError, ValueError):
            return None

        if not math.isfinite(real_time) or real_time <= 0.0:
            return None

        # ------------------------------------------------------------
        # 2. ПЕРЕВІРКА 1023 КАНАЛІВ
        # ------------------------------------------------------------
        if not isinstance(spectrum, (list, tuple, np.ndarray)):
            return None

        if len(spectrum) != 1023:
            return None

        checked = []

        for value in spectrum:
            try:
                value_f = float(value)
            except (TypeError, ValueError):
                return None

            # Сирі накопичені імпульси повинні бути кінцевими та
            # не можуть бути від'ємними.
            if not math.isfinite(value_f) or value_f < 0.0:
                return None

            checked.append(value_f)

        # ------------------------------------------------------------
        # 3. КОРЕКЦІЯ НА МЕРТВИЙ ЧАС
        # ------------------------------------------------------------
        sum_k = math.fsum(checked)
        T1 = real_time - self.DEAD_TIME_COEFF * sum_k

        # Якщо T1 <= 0, формула фізично/математично непридатна.
        # Старий код мовчки підміняв T1 на T; тепер цього не робимо.
        if not math.isfinite(T1) or T1 <= 0.0:
            return None

        # ------------------------------------------------------------
        # 4. НОРМУВАННЯ ARR_1
        # ------------------------------------------------------------
        return [value / T1 for value in checked]



    def _subtract_background(self, arr1):
        """
        Віднімає підготовлений консультантом фоновий спектр.

        background.txt вже приведений до потрібного масштабу, тому
        додатково нормувати його тут НЕ потрібно.

        Повертає ARR_2 або None, якщо фон чи ARR_1 некоректні.
        Розрахунок без фону не продовжується.
        """

        # ------------------------------------------------------------
        # 1. ПЕРЕВІРКА ARR_1
        # ------------------------------------------------------------
        if not isinstance(arr1, (list, tuple, np.ndarray)):
            return None

        if len(arr1) != 1023:
            return None

        arr1_checked = []
        for value in arr1:
            try:
                value_f = float(value)
            except (TypeError, ValueError):
                return None

            if not math.isfinite(value_f):
                return None

            arr1_checked.append(value_f)

        # ------------------------------------------------------------
        # 2. ОТРИМУЄМО ОБОВ'ЯЗКОВИЙ ФОНОВИЙ СПЕКТР
        # ------------------------------------------------------------
        bg = self.calibration_spectra.get("background")

        # load_calibration_spectra вже перевіряє точну довжину 1024,
        # але тут залишаємо захист на випадок зміни даних у runtime.
        if bg is None or not isinstance(bg, (list, tuple, np.ndarray)):
            return None

        if len(bg) != 1024:
            return None

        background = []
        for value in bg[:1023]:
            try:
                value_f = float(value)
            except (TypeError, ValueError):
                return None

            if not math.isfinite(value_f):
                return None

            background.append(value_f)

        # ------------------------------------------------------------
        # 3. ФОРМУЄМО ARR_2
        # ------------------------------------------------------------
        # Від'ємні значення ARR_2 допустимі як результат віднімання
        # фону; штучно обрізати їх до нуля на цьому етапі не можна.
        return [
            arr1_checked[i] - background[i]
            for i in range(1023)
        ]


    def _calculate_window_sum(self, spectrum, start, end):
        """
            Обчислення суми значень каналів у заданому вікні.
            
            Вхід:
                spectrum - list[float] спектр
                start - початковий канал (включно)
                end - кінцевий канал (включно)
            
            Вихід:
                float - сума значень у вікні
            
            Примітка:
                Канали в спектрі індексуються з 0, але в описі алгоритму - з 1.
                Тому start і end передаються як в описі (з 1),
                а в коді використовується зсув на -1.
        """
        # Перевірка меж
        if start < 1:
            start = 1
        if end > 1023:
            end = 1023
        
        # Зсув індексу (канал 1 -> індекс 0)
        idx_start = start - 1
        idx_end = end - 1  # включно
        
        return sum(spectrum[idx_start:idx_end + 1])


    def _calculate_limits(self, sum_clean, sum_raw, T, sigma=2):
        """
        Розрахунок верхньої та нижньої меж статистичного відхилення.
            
            Вхід:
                sum_clean - сума по вікну з ARR_2 (після віднімання фону)
                sum_raw - сума по вікну з ARR_1 (до віднімання фону)
                T - час вимірювання в секундах
                sigma - коефіцієнт (2 - стандарт, 1 - для Tc в резерві)
            
            Вихід:
                dict { "upper": float, "lower": float }
            
            Формула:
                upper = sum_clean + sigma * sqrt(sum_raw / T)
                lower = sum_clean - sigma * sqrt(sum_raw / T)
        """       
        
        std = math.sqrt(sum_raw / T) if T > 0 else 0.0
        delta = sigma * std
        
        return {
            "upper": sum_clean + delta,
            "lower": sum_clean - delta
        }


    def _load_base_spectrum(self, name):
        """
        Повертає базовий спектр довжиною 1023 канали.

        Для логічного імені "base_I" використовується файл
        calibration/I-131.txt. Сам файл уже підготовлений консультантом
        у потрібному масштабі та повторно не нормується.

        Якщо спектр відсутній або пошкоджений, повертається None.
        Нульове доповнення короткого масиву більше не виконується.
        """

        # ------------------------------------------------------------
        # 1. ВИЗНАЧАЄМО ФАКТИЧНЕ ІМ'Я
        # ------------------------------------------------------------
        spectrum_name = "I-131" if name == "base_I" else name

        # ------------------------------------------------------------
        # 2. ОТРИМУЄМО ЗАВАНТАЖЕНИЙ ЕТАЛОН
        # ------------------------------------------------------------
        spectrum = self.calibration_spectra.get(spectrum_name)

        if spectrum is None:
            return None

        if not isinstance(spectrum, (list, tuple, np.ndarray)):
            return None

        # Калібрувальний файл повинен мати рівно 1024 значення.
        if len(spectrum) != 1024:
            return None

        # ------------------------------------------------------------
        # 3. ПОВЕРТАЄМО ТІЛЬКИ 1023 СПЕКТРАЛЬНІ КАНАЛИ
        # ------------------------------------------------------------
        result = []

        for value in spectrum[:1023]:
            try:
                value_f = float(value)
            except (TypeError, ValueError):
                return None

            if not math.isfinite(value_f):
                return None

            result.append(value_f)

        return result
     

    def _calculate_decay_coefficient(self, T, half_life_minutes):
        """
        Розрахунок коефіцієнта розпаду за час вимірювання.
        
        Вхід:
            T - час вимірювання в секундах
            half_life_minutes - період напіврозпаду в хвилинах
        
        Вихід:
            float - коефіцієнт розпаду
        
        Формула:
            K = (1/2) ^ ((T/60) / half_life_minutes)
        """
        time_hours = T / 60.0  # хвилини
        return (0.5) ** (time_hours / half_life_minutes)

    
    def _get_cistern_volume(self, posit_number):
        """
        Повертає об'єм цистерни в літрах за її номером.
        
        Вхід:
            posit_number - int номер цистерни (1..9)
        
        Вихід:
            float - об'єм у літрах
        
        Дані:
            ZB1, ZB2 -> 12020 л
            ZB3..ZB9 -> 13394 л
        """
        if posit_number in (1, 2):
            return 12020.0
        elif posit_number in (3, 4, 5, 6, 7, 8, 9):
            return 13394.0
        else:
            # Якщо номер невідомий, повертаємо значення за замовчуванням (13 394 л)
            # і логуємо попередження
            self.ui.textEdit.append(f"Увага: невідомий номер цистерни {posit_number}, використано об'єм 13394 л")
            return 13394.0


    def _identify_group_A(self, arr1, arr2, real_time, volume, history):
        """Група A (18F, 99mTc), алгоритм F,Tc_2_updated.docx.

        Один виклик = одна година. Динамічний Tc належить попередній
        годині; прямий Tc і F — поточній. Історія зберігається окремо
        для кожної цистерни та скидається тільки при її спорожненні.
        """
        # 1. Перевірка параметрів і підготовка спектральних площ.
        if len(arr1) != 1023 or len(arr2) != 1023:
            raise ValueError("Група A: очікується 1023 канали ARR_1/ARR_2")
        real_time, volume = float(real_time), float(volume)
        if not math.isfinite(real_time) or real_time <= 0:
            raise ValueError("Група A: некоректний час вимірювання")
        if not math.isfinite(volume) or volume < 0:
            raise ValueError("Група A: некоректний об'єм")
        if any(not math.isfinite(float(v)) for v in arr1) or any(
            not math.isfinite(float(v)) for v in arr2
        ):
            raise ValueError("Група A: спектр містить некоректні значення")

        f_window = self.GROUP_A_WINDOWS["18F"]
        tc_window = self.GROUP_A_WINDOWS["99mTc"]
        f_clean = self._calculate_window_sum(arr2, *f_window)
        f_raw = self._calculate_window_sum(arr1, *f_window)
        tc_clean = self._calculate_window_sum(arr2, *tc_window)
        tc_raw = self._calculate_window_sum(arr1, *tc_window)
        f_coeff = self.GROUP_A_COEFFICIENTS["18F"]
        tc_coeff = self.GROUP_A_COEFFICIENTS["99mTc"]

        # 2. Історія: пошкоджені дані не можна непомітно вважати
        #    новою першою годиною — це спотворить часову прив'язку.
        if history is None or history == {}:
            k_f = self._calculate_decay_coefficient(
                real_time, self.GROUP_A_HALF_LIFE["18F"]
            )
            k_tc = self._calculate_decay_coefficient(
                real_time, self.GROUP_A_HALF_LIFE["99mTc"]
            )
            if not math.isfinite(k_f) or not math.isfinite(k_tc) or abs(k_tc - k_f) < 1e-12:
                raise ValueError("Група A: некоректні коефіцієнти розпаду")
            state = {
                "cycle": 0, "K_F": k_f, "K_Tc": k_tc,
                "previous_Tc_arr2": None, "previous_Tc_arr1": None,
                "previous_Tc_time": None, "tc_use_direct": False,
                "tc_switch_pending": False, "tc_ratio": None,
                "f_extrapolate": False, "tc_extrapolate": False,
                "f_negative_count": 0, "tc_negative_count": 0,
                "f_results": {}, "tc_results": {},
                "reference_time": real_time,
            }
        else:
            required = {
                "cycle", "K_F", "K_Tc", "previous_Tc_arr2",
                "previous_Tc_arr1", "previous_Tc_time",
                "tc_use_direct", "tc_switch_pending", "f_extrapolate",
                "tc_extrapolate", "f_negative_count", "tc_negative_count",
                "f_results", "tc_results",
            }
            if not isinstance(history, dict) or not required.issubset(history):
                raise ValueError("Група A: неповна історія; автоматичний скидання заборонено")
            state = dict(history)
            if not isinstance(state["cycle"], int) or state["cycle"] < 1:
                raise ValueError("Група A: некоректний номер циклу")
            for key in ("K_F", "K_Tc", "previous_Tc_arr2",
                        "previous_Tc_arr1", "previous_Tc_time"):
                if not math.isfinite(float(state[key])):
                    raise ValueError(f"Група A: некоректне поле {key}")
            if state["previous_Tc_time"] <= 0 or state["previous_Tc_arr1"] < 0:
                raise ValueError("Група A: некоректні попередні дані Tc")
            if abs(state["K_Tc"] - state["K_F"]) < 1e-12:
                raise ValueError("Група A: некоректні K_F/K_Tc")
            if not isinstance(state["f_results"], dict) or not isinstance(state["tc_results"], dict):
                raise ValueError("Група A: некоректні таблиці результатів")
            state["f_results"] = {int(k): dict(v) for k, v in state["f_results"].items()}
            state["tc_results"] = {int(k): dict(v) for k, v in state["tc_results"].items()}

        hour = state["cycle"] + 1
        tc_previous_hour_result = None
        tc_ratio = None

        # 3. Фтор: вимірювання або екстраполяція з попередньої години.
        if state["f_extrapolate"]:
            prev_f = state["f_results"].get(hour - 1)
            if prev_f is None:
                raise ValueError("Група A: немає попереднього F для екстраполяції")
            f_conc = prev_f["concentration"] * 0.685175
            f_upper = prev_f["conc_upper"] * 0.685175
            f_lower = prev_f["conc_lower"] * 0.685175
            f_area = f_conc / f_coeff
            f_limits = {"upper": f_upper / f_coeff, "lower": f_lower / f_coeff}
            f_algorithm = "extrapolation"
        else:
            f_area = f_clean
            f_limits = self._calculate_limits(
                f_clean, f_raw, real_time, self.GROUP_A_SIGMA["18F"]
            )
            f_conc = f_area * f_coeff
            f_upper = f_limits["upper"] * f_coeff
            f_lower = f_limits["lower"] * f_coeff
            f_algorithm = "measured"

        if f_lower > 0 and f_upper > 0:
            f_detected = "Є"
        elif f_upper > 0 and f_lower <= 0:
            f_detected = "МОЖЕ БУТИ"
        else:
            f_detected = "НЕМАЄ"
        f_result = {
            "available": True, "activity": f_conc * volume,
            "concentration": f_conc, "activity_upper": f_upper * volume,
            "activity_lower": f_lower * volume, "conc_upper": f_upper,
            "conc_lower": f_lower, "detected": f_detected,
            "sum_clean": f_area, "sum_raw": f_raw if f_algorithm == "measured" else None,
            "limits": f_limits, "reference_hour": hour,
            "algorithm": f_algorithm, "extrapolated": state["f_extrapolate"],
        }
        state["f_results"][hour] = {
            "concentration": f_conc, "conc_upper": f_upper, "conc_lower": f_lower
        }

        # 4. Умови переходу F: дві від'ємні години або відношення
        #    центральних питомих активностей (h)/(h-2) > 0.7.
        if not state["f_extrapolate"]:
            f_negative = min(2, state["f_negative_count"] + 1) if min(
                f_conc, f_upper, f_lower
            ) < 0 else 0
            state["f_negative_count"] = f_negative
            f_ratio_trigger = False
            old_f = state["f_results"].get(hour - 2)
            if old_f is not None and old_f["concentration"] > 0:
                f_ratio_trigger = f_conc / old_f["concentration"] > 0.7
            if f_negative >= 2 or f_ratio_trigger:
                state["f_extrapolate"] = True  # Починаючи з наступної години.

        # 5. Технецій. Спочатку перевіряємо умову п. 10/13,
        #    а потім обираємо спосіб розрахунку. Після переходу
        #    на прямий спосіб співвідношення більше не перевіряємо.
        tc_calculations = []
        if hour == 1:
            pass  # Перший результат Tc з'явиться після другої години.
        elif state["tc_extrapolate"]:
            # Екстраполяція виконується за годиною, до якої належить
            # результат, а не за номером поточного циклу вимірювання.
            last_hour = max(state["tc_results"], default=0)
            if last_hour == 0:
                raise ValueError("Група A: немає Tc для екстраполяції")
            prev = state["tc_results"][last_hour]
            tc_calculations.append((
                last_hour + 1, prev["concentration"] * 0.890927 / tc_coeff,
                {"upper": prev["conc_upper"] * 0.890927 / tc_coeff,
                 "lower": prev["conc_lower"] * 0.890927 / tc_coeff},
                "extrapolation", None,
            ))
        elif state["tc_use_direct"]:
            tc_calculations.append((
                hour, tc_clean,
                self._calculate_limits(tc_clean, tc_raw, real_time, self.GROUP_A_SIGMA["99mTc"]),
                "direct", tc_raw,
            ))
        else:
            # Відношення з п. 10/13: S(h) / (S(h-1) * K_Tc).
            denominator = state["previous_Tc_arr2"] * state["K_Tc"]
            if denominator != 0:
                tc_ratio = tc_clean / denominator
            # Якщо знаменник нульовий, відношення не визначене:
            # не перемикаємо спосіб розрахунку за невідомим критерієм.
            if tc_ratio is not None and math.isfinite(tc_ratio) and tc_ratio >= 1.0:
                # Пункт 13: ОБИДВА результати прямі. Перший належить
                # попередній годині та використовує її ARR_1 і час.
                prev_area = state["previous_Tc_arr2"]
                prev_raw = state["previous_Tc_arr1"]
                prev_time = state["previous_Tc_time"]
                tc_calculations.append((
                    hour - 1, prev_area,
                    self._calculate_limits(prev_area, prev_raw, prev_time,
                                           self.GROUP_A_SIGMA["99mTc"]),
                    "direct", prev_raw,
                ))
                tc_calculations.append((
                    hour, tc_clean,
                    self._calculate_limits(tc_clean, tc_raw, real_time,
                                           self.GROUP_A_SIGMA["99mTc"]),
                    "direct", tc_raw,
                ))
                state["tc_use_direct"] = True
            else:
                # Пункт 10: динаміка розпаду; результат для години h-1.
                tc_dynamic = (
                    tc_clean - state["K_F"] * state["previous_Tc_arr2"]
                ) / (state["K_Tc"] - state["K_F"])
                tc_calculations.append((
                    hour - 1, tc_dynamic,
                    self._calculate_limits(tc_dynamic, tc_raw, real_time,
                                           self.GROUP_A_SIGMA["99mTc"]),
                    "dynamic", tc_raw,
                ))

        # Поле з попередньої версії зберігаємо для сумісності історії.
        state["tc_switch_pending"] = False

        # 6. Послідовно обробляємо результати Tc за годинами належності.
        tc_result = None
        tc_extrapolation_next = False
        for reference_hour, tc_area, tc_limits, tc_algorithm, tc_raw_result in tc_calculations:
            tc_conc = tc_area * tc_coeff
            tc_upper = tc_limits["upper"] * tc_coeff
            tc_lower = tc_limits["lower"] * tc_coeff
            if tc_lower > 0 and tc_upper > 0:
                tc_detected = "Є"
            elif tc_upper > 0 and tc_lower <= 0:
                tc_detected = "МОЖЕ БУТИ"
            else:
                tc_detected = "НЕМАЄ"
            current_tc_result = {
                "available": True, "activity": tc_conc * volume,
                "concentration": tc_conc, "activity_upper": tc_upper * volume,
                "activity_lower": tc_lower * volume, "conc_upper": tc_upper,
                "conc_lower": tc_lower, "detected": tc_detected,
                "sum_clean": tc_area, "sum_raw": tc_raw_result,
                "limits": tc_limits, "delay_cycles": hour - reference_hour,
                "reference_hour": reference_hour, "algorithm": tc_algorithm,
                "extrapolated": tc_algorithm == "extrapolation",
            }
            if reference_hour in state["tc_results"]:
                raise ValueError("Група A: дубль результату Tc за годину")
            state["tc_results"][reference_hour] = {
                "concentration": tc_conc, "conc_upper": tc_upper,
                "conc_lower": tc_lower,
            }
            if tc_result is not None:
                tc_previous_hour_result = tc_result
            tc_result = current_tc_result

            # Умова екстраполяції перевіряється лише для виміряних
            # результатів, а режим починається з наступної години.
            if not state["tc_extrapolate"]:
                if min(tc_conc, tc_upper, tc_lower) < 0:
                    state["tc_negative_count"] = min(2, state["tc_negative_count"] + 1)
                else:
                    state["tc_negative_count"] = 0
                old_tc = state["tc_results"].get(reference_hour - 6)
                tc_ratio_trigger = (
                    old_tc is not None
                    and old_tc["concentration"] > 0
                    and tc_conc / old_tc["concentration"] > 0.7
                )
                if state["tc_negative_count"] >= 2 or tc_ratio_trigger:
                    tc_extrapolation_next = True

        # Переходимо до екстраполяції лише після обробки всіх
        # результатів цього циклу (особливо двох прямих у п. 13).
        if tc_extrapolation_next:
            state["tc_extrapolate"] = True

        if tc_result is None:
            tc_result = {
                "available": False, "activity": None, "concentration": None,
                "activity_upper": None, "activity_lower": None,
                "conc_upper": None, "conc_lower": None, "detected": None,
                "sum_clean": tc_clean, "sum_raw": tc_raw, "limits": None,
                "delay_cycles": 1, "reference_hour": None,
                "algorithm": None, "extrapolated": False,
            }

        # 7. Завершення циклу. Коефіцієнти розпаду не змінюємо.
        state["cycle"] = hour
        state["previous_Tc_arr2"] = tc_clean
        state["previous_Tc_arr1"] = tc_raw
        state["previous_Tc_time"] = real_time
        state["tc_ratio"] = tc_ratio
        tc_result["tc_ratio"] = tc_ratio
        tc_result["tc_use_direct"] = state["tc_use_direct"]
        return {
            "group": "A", "isotopes": ["18F", "99mTc"],
            "18F": f_result, "99mTc": tc_result,
            "tc_previous_hour_result": tc_previous_hour_result,
            "real_time": real_time, "history_updated": state,
        }



    def _identify_group_B(self, arr1, arr2, real_time, volume):
        """
        Ідентифікація ізотопів для групи B (цистерни ZB4–ZB9).

        Ізотопи:
            - 90Y
            - 131I
            - 177Lu

        Алгоритм виконується строго в послідовності:

            1. 90Y по ARR_2.
            2. Масштабування базового спектра I-131 по зоні 90–150.
            3. Розрахунок 131I по масштабованому спектру ARR_3.
            4. Формування ARR_4 = ARR_2 - ARR_3.
            5. Розрахунок 177Lu по ARR_4.

        ВАЖЛИВО:

            - розрахунковий час T для алгоритму групи B фіксований
            і дорівнює 3600 секунд;

            - ARR_1 повинен бути вже підготовлений у identify_isotopes_alim()
            з використанням цього ж T = 3600 с;

            - базовий спектр I-131.txt є обов'язковим;

            - якщо базовий спектр відсутній або некоректний,
            розрахунок групи B не продовжується;

            - від'ємні значення ARR_2, ARR_3, ARR_4, площ та активностей
            допустимі та НЕ обрізаються до нуля;

            - для статистичних меж 131I під квадратним коренем
            використовується сума каналів 90–150 з ARR_2,
            відповідно до контрольного Excel консультанта;

            - попередні спектральні цикли для групи B не використовуються.
        """

        # ============================================================
        # 0. БАЗОВА ПЕРЕВІРКА ВХІДНИХ ДАНИХ
        # ============================================================

        if len(arr1) != 1023 or len(arr2) != 1023:
            self.ui.textEdit.append(
                "Помилка групи B: ARR_1 та ARR_2 повинні містити "
                "рівно 1023 канали."
            )
            return None

        try:
            volume = float(volume)
        except (TypeError, ValueError):
            self.ui.textEdit.append(
                "Помилка групи B: некоректний об'єм цистерни."
            )
            return None

        if not math.isfinite(volume) or volume <= 0.0:
            self.ui.textEdit.append(
                f"Помилка групи B: некоректний об'єм цистерни: {volume}."
            )
            return None

        # ------------------------------------------------------------
        # Для алгоритму групи B консультант підтвердив:
        #
        #     T = 3600 секунд.
        #
        # Фактичний час ПК може відрізнятися на декілька секунд,
        # але у формулах алгоритму використовується саме 3600.
        # ------------------------------------------------------------

        calculation_time = 3600.0

        # ============================================================
        # 1. 90Y
        # ============================================================

        isotope_Y = "90Y"
        window_Y = self.GROUP_B_WINDOWS[isotope_Y]
        coeff_Y = self.GROUP_B_COEFFICIENTS[isotope_Y]
        sigma_Y = self.GROUP_B_SIGMA[isotope_Y]

        # Центральна площа 90Y береться з ARR_2.
        sum_Y_clean = self._calculate_window_sum(
            arr2,
            window_Y[0],
            window_Y[1]
        )

        # Для статистичної похибки використовується ARR_1.
        sum_Y_raw = self._calculate_window_sum(
            arr1,
            window_Y[0],
            window_Y[1]
        )

        limits_Y = self._calculate_limits(
            sum_Y_clean,
            sum_Y_raw,
            calculation_time,
            sigma_Y
        )

        # Питома активність.
        conc_Y = sum_Y_clean * coeff_Y

        # Загальна активність.
        activity_Y = conc_Y * volume

        # Межі питомої активності.
        conc_Y_upper = limits_Y["upper"] * coeff_Y
        conc_Y_lower = limits_Y["lower"] * coeff_Y

        # Межі загальної активності.
        activity_Y_upper = conc_Y_upper * volume
        activity_Y_lower = conc_Y_lower * volume

        # Правило ідентифікації однакове для всіх алгоритмів.
        if limits_Y["upper"] > 0.0 and limits_Y["lower"] > 0.0:
            detected_Y = "Є"

        elif limits_Y["upper"] > 0.0 and limits_Y["lower"] <= 0.0:
            detected_Y = "МОЖЕ БУТИ"

        else:
            detected_Y = "НЕМАЄ"

        # ============================================================
        # 2. 131I — БАЗОВИЙ СПЕКТР
        # ============================================================

        isotope_I = "131I"
        window_I = self.GROUP_B_WINDOWS[isotope_I]
        coeff_I = self.GROUP_B_COEFFICIENTS[isotope_I]
        sigma_I = self.GROUP_B_SIGMA[isotope_I]

        # Базовий спектр I-131 є ОБОВ'ЯЗКОВИМ.
        #
        # За відповіддю консультанта не допускається резервний
        # прямий розрахунок йоду без I-131.txt.
        base_spectrum = self._load_base_spectrum("base_I")

        if base_spectrum is None:
            self.ui.textEdit.append(
                "Помилка групи B: базовий спектр I-131.txt "
                "відсутній або пошкоджений. "
                "Розрахунок групи B скасовано."
            )
            return None

        if len(base_spectrum) != 1023:
            self.ui.textEdit.append(
                "Помилка групи B: базовий спектр I-131 "
                "повинен містити рівно 1023 спектральні канали."
            )
            return None

        # ============================================================
        # 3. КОЕФІЦІЄНТ МАСШТАБУВАННЯ ЙОДУ
        # ============================================================

        # Для групи B і чисельник, і знаменник коефіцієнта
        # масштабування беруться у вікні 90–150.
        sum_I_arr2 = self._calculate_window_sum(
            arr2,
            window_I[0],
            window_I[1]
        )

        sum_base_I = self._calculate_window_sum(
            base_spectrum,
            window_I[0],
            window_I[1]
        )

        # За словами консультанта базовий спектр незмінний,
        # тому його площа 90–150 у штатному стані не повинна
        # бути нульовою або від'ємною.
        #
        # Якщо це все-таки сталося, це означає пошкодження
        # калібрувальних даних. Підміняти алгоритм іншим
        # способом розрахунку заборонено.
        if (
            not math.isfinite(sum_base_I)
            or sum_base_I <= 0.0
        ):
            self.ui.textEdit.append(
                "Помилка групи B: некоректна площа базового "
                f"спектра I-131 у каналах 90–150: {sum_base_I}. "
                "Розрахунок скасовано."
            )
            return None

        # Чисельник може бути додатним, нульовим або від'ємним.
        #
        # Консультант прямо підтвердив, що його не потрібно
        # обмежувати нулем або брати по модулю.
        scale_I = sum_I_arr2 / sum_base_I

        if not math.isfinite(scale_I):
            self.ui.textEdit.append(
                "Помилка групи B: отримано некоректний коефіцієнт "
                f"масштабування I-131: {scale_I}."
            )
            return None

        # ============================================================
        # 4. ARR_3 — МАСШТАБОВАНИЙ БАЗОВИЙ СПЕКТР ЙОДУ
        # ============================================================

        arr3 = [
            value * scale_I
            for value in base_spectrum
        ]

        # Від'ємні значення ARR_3 допустимі.
        if any(not math.isfinite(value) for value in arr3):
            self.ui.textEdit.append(
                "Помилка групи B: ARR_3 містить некоректні "
                "числові значення."
            )
            return None

        # ============================================================
        # 5. ПЛОЩА ТА МЕЖІ 131I
        # ============================================================

        # Центральна площа 131I визначається вже по ARR_3.
        sum_I_clean = self._calculate_window_sum(
            arr3,
            window_I[0],
            window_I[1]
        )

        # ВАЖЛИВО:
        #
        # консультант окремо підтвердив, що під квадратним
        # коренем для статистичних границь йоду потрібно
        # використовувати суму 90–150 саме з ARR_1.
        sum_I_raw = self._calculate_window_sum(
            arr1,
            window_I[0],
            window_I[1]
        )

        limits_I = self._calculate_limits(
            sum_I_clean,
            sum_I_raw,
            calculation_time,
            sigma_I
        )

        conc_I = sum_I_clean * coeff_I
        activity_I = conc_I * volume

        conc_I_upper = limits_I["upper"] * coeff_I
        conc_I_lower = limits_I["lower"] * coeff_I

        activity_I_upper = conc_I_upper * volume
        activity_I_lower = conc_I_lower * volume

        if limits_I["upper"] > 0.0 and limits_I["lower"] > 0.0:
            detected_I = "Є"

        elif limits_I["upper"] > 0.0 and limits_I["lower"] <= 0.0:
            detected_I = "МОЖЕ БУТИ"

        else:
            detected_I = "НЕМАЄ"

        # ============================================================
        # 6. ARR_4 = ARR_2 - ARR_3
        # ============================================================

        # Ніякого fallback ARR_4 = ARR_2 більше немає.
        #
        # Якщо ARR_3 не вдалося отримати, метод уже завершився вище.
        arr4 = [
            arr2[i] - arr3[i]
            for i in range(1023)
        ]

        # Від'ємні значення ARR_4 дозволені консультантом.
        if any(not math.isfinite(value) for value in arr4):
            self.ui.textEdit.append(
                "Помилка групи B: ARR_4 містить некоректні "
                "числові значення."
            )
            return None

        # ============================================================
        # 7. 177Lu
        # ============================================================

        isotope_Lu = "177Lu"
        window_Lu = self.GROUP_B_WINDOWS[isotope_Lu]
        coeff_Lu = self.GROUP_B_COEFFICIENTS[isotope_Lu]
        sigma_Lu = self.GROUP_B_SIGMA[isotope_Lu]

        # Центральна площа Lu береться з ARR_4.
        sum_Lu_clean = self._calculate_window_sum(
            arr4,
            window_Lu[0],
            window_Lu[1]
        )

        # Для статистичної складової використовується ARR_1.
        sum_Lu_raw = self._calculate_window_sum(
            arr1,
            window_Lu[0],
            window_Lu[1]
        )

        limits_Lu = self._calculate_limits(
            sum_Lu_clean,
            sum_Lu_raw,
            calculation_time,
            sigma_Lu
        )

        conc_Lu = sum_Lu_clean * coeff_Lu
        activity_Lu = conc_Lu * volume

        conc_Lu_upper = limits_Lu["upper"] * coeff_Lu
        conc_Lu_lower = limits_Lu["lower"] * coeff_Lu

        activity_Lu_upper = conc_Lu_upper * volume
        activity_Lu_lower = conc_Lu_lower * volume

        if limits_Lu["upper"] > 0.0 and limits_Lu["lower"] > 0.0:
            detected_Lu = "Є"

        elif limits_Lu["upper"] > 0.0 and limits_Lu["lower"] <= 0.0:
            detected_Lu = "МОЖЕ БУТИ"

        else:
            detected_Lu = "НЕМАЄ"

        # ============================================================
        # 8. ФОРМУЄМО РЕЗУЛЬТАТ
        # ============================================================

        result = {
            "group": "B",

            # Порядок тут залишаємо сумісним з поточним GUI / Bridge.
            "isotopes": ["131I", "177Lu", "90Y"],

            "131I": {
                "activity": activity_I,
                "concentration": conc_I,
                "activity_upper": activity_I_upper,
                "activity_lower": activity_I_lower,
                "conc_upper": conc_I_upper,
                "conc_lower": conc_I_lower,
                "detected": detected_I,
                "sum_clean": sum_I_clean,
                "sum_raw": sum_I_raw,
                "limits": limits_I
            },

            "177Lu": {
                "activity": activity_Lu,
                "concentration": conc_Lu,
                "activity_upper": activity_Lu_upper,
                "activity_lower": activity_Lu_lower,
                "conc_upper": conc_Lu_upper,
                "conc_lower": conc_Lu_lower,
                "detected": detected_Lu,
                "sum_clean": sum_Lu_clean,
                "sum_raw": sum_Lu_raw,
                "limits": limits_Lu
            },

            "90Y": {
                "activity": activity_Y,
                "concentration": conc_Y,
                "activity_upper": activity_Y_upper,
                "activity_lower": activity_Y_lower,
                "conc_upper": conc_Y_upper,
                "conc_lower": conc_Y_lower,
                "detected": detected_Y,
                "sum_clean": sum_Y_clean,
                "sum_raw": sum_Y_raw,
                "limits": limits_Y
            },

            # Фактичний час ПК залишаємо як діагностичну інформацію.
            "real_time": real_time,

            # Додатково явно фіксуємо час, який використаний
            # у математичних формулах.
            "calculation_time": calculation_time,

            "components": {
                "iodine_scaled": arr3,
                "after_iodine_subtraction": arr4
            }
        }

        return result
    
























































    def _identify_group_reserve(
        self,
        arr1,
        arr2,
        real_time,
        volume,
        history,
        hour_valid=True,
        invalid_reason=None
    ):
        """
        Ідентифікація ізотопів для резервної цистерни ZB3.

        Ізотопи:

            - 90Y
            - 131I
            - 177Lu
            - 18F
            - 99mTc

        Алгоритм реалізовано відповідно до окремого алгоритму
        "F, Tc, I, Lu, Y" та відповідей консультанта.

        ================================================================
        ОСНОВНІ ПРАВИЛА
        ================================================================

        1. Розрахунковий час алгоритму:

                T = 3600 секунд

        незалежно від фактичного часу ПК.

        real_time передається сюди тільки як діагностичне значення.

        2. Послідовність обробки:

                ARR_1
                ↓
                ARR_2
                ↓
                90Y
                ↓
                масштабування I-131
                ↓
                ARR_3
                ↓
                131I
                ↓
                ARR_4 = ARR_2 - ARR_3
                ↓
                177Lu
                ↓
                18F
                ↓
                99mTc

        3. Для I-131:

        - масштабування базового спектра:
                115...150;

        - кінцева площа 131I:
                90...150;

        - статистична складова:
                ARR_2[90...150].

        4. Для 99mTc:

        - зона:
                12...64;

        - початкові межі:
                ± 1 sigma;

        - кожна година зберігається в історії;

        - починаючи з 7-ї години поточний цикл порівнюється
            з циклом рівно 6 годин тому:

                7 ↔ 1
                8 ↔ 2
                9 ↔ 3
                ...

        - ratio = стара_площа / поточна_площа;

        - ratio <= 2:
                алгоритм Tc + Lu;

        - ratio > 2:
                алгоритм Tc + F;

        - якщо ratio < 1.5:
                поточний результат СПОЧАТКУ розраховується
                за алгоритмом Tc + Lu,
                а екстраполяція починається тільки
                з НАСТУПНОЇ години;

        - після переходу до екстраполяції назад до
            шестигодинного алгоритму вже не повертаємося
            до спорожнення / нового заповнення цистерни;

        - екстраполяція:

                previous_upper * 0.890899
                previous_lower * 0.890899

            де upper/lower — межі ПИТОМОЇ активності Tc.

        5. Перші 6 годин остаточного результату Tc немає:

                available = False

        6. Якщо один часовий цикл неможливо коректно обробити,
        то за наявності попереднього остаточного результату Tc
        використовується екстраполяція.

        Якщо попереднього результату Tc ще немає,
        результат Tc залишається unavailable.

        7. Від'ємні значення ARR_2 / ARR_3 / ARR_4 та площ
        не обрізаються.
        """

        # ============================================================
        # 0. КОНСТАНТИ РЕЗЕРВНОГО АЛГОРИТМУ
        # ============================================================

        # За відповіддю консультанта всі часові формули
        # резервного алгоритму побудовані для одного
        # годинного циклу.
        calculation_time = 3600.0

        # Періоди напіврозпаду, які використовуються
        # саме у резервному алгоритмі.
        #
        # ВАЖЛИВО:
        # для Tc тут 360 хвилин, а НЕ 360.1 з групи A.
        tc_half_life_minutes = 360.0
        lu_half_life_minutes = 9570.0
        f_half_life_minutes = 110.0

        delay_hours = self.GROUP_RESERVE_TC_DELAY_HOURS
        f_extrapolation_coeff = 0.685175
        extrapolation_coeff = (
            0.890927
         )
        

        isotope_Tc = "99mTc"
        coeff_Tc = self.GROUP_RESERVE_COEFFICIENTS[
            isotope_Tc
        ]

        # ============================================================
        # 1. ПЕРЕВІРКА ОБ'ЄМУ
        # ============================================================

        try:
            volume = float(volume)

        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Reserve: об'єм цистерни повинен бути числовим."
            ) from exc

        if (
            not math.isfinite(volume)
            or volume <= 0.0
        ):
            raise ValueError(
                f"Reserve: некоректний об'єм цистерни: {volume}."
            )

        # ============================================================
        # 2. ФАКТИЧНИЙ ЧАС ПК — ТІЛЬКИ ДІАГНОСТИКА
        # ============================================================

        try:
            diagnostic_real_time = float(real_time)

        except (TypeError, ValueError):
            diagnostic_real_time = 0.0

        if not math.isfinite(diagnostic_real_time):
            diagnostic_real_time = 0.0

        # ============================================================
        # 3. ПІДГОТОВКА / ПЕРЕВІРКА ІСТОРІЇ Tc
        # ============================================================
        #
        # Старий формат history принципово відрізнявся від нового.
        #
        # Тому після оновлення програми стару або пошкоджену
        # структуру не намагаємося "вгадувати".
        #
        # Безпечніше почати шестигодинний алгоритм заново.

        history_valid = False

        if isinstance(history, dict):

            if history.get("algorithm") == "reserve":

                try:
                    hist_hour_index = int(
                        history.get("hour_index", 0)
                    )

                    hist_entries = history.get(
                        "tc_hours",
                        []
                    )

                    hist_extrapolation = bool(
                        history.get(
                            "extrapolation_started",
                            False
                        )
                    )

                    history_valid = (
                        hist_hour_index >= 0
                        and isinstance(hist_entries, list)
                    )

                except (TypeError, ValueError):
                    history_valid = False

        if not history_valid:

            history = {
                "algorithm": "reserve",

                # Номер поточного годинного циклу.
                "hour_index": 0,

                # Останні почасові початкові вимірювання Tc.
                #
                # Кожен запис містить:
                #
                #     hour
                #     timestamp
                #     valid
                #     sum_clean
                #     sum_raw
                #     upper
                #     lower
                #
                # upper/lower тут — ПОЧАТКОВІ межі площі Tc
                # з ARR_4 до шестигодинного розділення.
                "tc_hours": [],

                # Незворотний режим екстраполяції.
                "extrapolation_started": False,

                # Останні кінцеві межі ПИТОМОЇ активності Tc.
                #
                # Саме ці значення множаться на 0.890899.
                "last_result_conc_upper": None,
                "last_result_conc_lower": None,

                # До якої старої години відносився останній
                # виданий результат.
                "last_result_reference_hour": None,
                "last_result_reference_timestamp": None
            }

        # Постійний режим F та останні вимірювання для порівняння h/h-2.
        history.setdefault("f_extrapolation_started", False)
        history.setdefault("f_measurements", [])
        history.setdefault("last_f_result", None)
        history.setdefault("tc_backfill_results", [])
        history.setdefault("tc_last_valid", None)
        history.setdefault("tc_last_valid_hour", None)
        history.setdefault("tc_current_hour_mode", False)


        # # Коефіцієнти розпаду за ФАКТИЧНИЙ час між циклами, а не за
        # # «одну годину» (після перерваного циклу минає більше години).
        # now_wall = time.time()
        # prev_wall = history.get("last_cycle_walltime")
        # elapsed_h = 1.0
        # if prev_wall is not None:
        #     elapsed_h = max(1.0, (now_wall - prev_wall) / 3600.0)
        # history["last_cycle_walltime"] = now_wall

        # f_extrapolation_coeff = 0.685175 ** elapsed_h
        # extrapolation_coeff = (
        #     0.890927 ** elapsed_h
        # )

        # ============================================================
        # 4. НОВИЙ ГОДИННИЙ ЦИКЛ
        # ============================================================

        current_hour = (
            int(history.get("hour_index", 0))
            + 1
        )

        history["hour_index"] = current_hour

        # Додаткові історичні значення Tc лише для цього циклу.
        history["tc_backfill_results"] = []

        # Час завершення саме цього спектрального циклу.
        #
        # Це не T алгоритму.
        current_timestamp = (
            QDateTime.currentDateTime().toString(
                Qt.DateFormat.ISODate
            )
        )

        history.setdefault("tc_hour_timestamps", {})
        history["tc_hour_timestamps"][str(current_hour)] = current_timestamp
        # Зберігаємо останні 8 міток (для заповнення 6 годин).
        history["tc_hour_timestamps"] = {
            key: value for key, value in history["tc_hour_timestamps"].items()
            if int(key) >= current_hour - 8
        }

        # ============================================================
        # 5. ДОПОМІЖНІ ЛОКАЛЬНІ ФУНКЦІЇ
        # ============================================================

        def make_unavailable_isotope():
            """
            Формує результат ізотопу, який для поточного
            годинного циклу неможливо коректно розрахувати.
            """

            return {
                "available": False,
                "activity": None,
                "concentration": None,
                "activity_upper": None,
                "activity_lower": None,
                "conc_upper": None,
                "conc_lower": None,
                "detected": None,
                "sum_clean": None,
                "sum_raw": None,
                "limits": None
            }

        def tc_status(upper, lower):
            """
            Єдине погоджене правило ідентифікації ізотопу.
            """

            if upper > 0.0 and lower > 0.0:
                return "Є"

            if upper > 0.0 and lower <= 0.0:
                return "МОЖЕ БУТИ"

            return "НЕМАЄ"

        def get_reference_entry(reference_hour):
            """
            Повертає початковий запис Tc рівно шестигодинної
            давності.
            """

            for entry in history.get("tc_hours", []):

                if entry.get("hour") == reference_hour:
                    return entry

            return None

        def trim_history():
            """
            Для 24/7 роботи не дозволяємо списку tc_hours
            рости нескінченно.

            Для наступного циклу необхідні тільки останні
            сім годинних записів.
            """

            min_hour_to_keep = max(
                1,
                current_hour - delay_hours
            )

            history["tc_hours"] = [
                entry
                for entry in history.get("tc_hours", [])
                if entry.get("hour", 0) >= min_hour_to_keep
            ]

        def build_tc_unavailable(
            reason=None,
            reference_hour=None,
            reference_timestamp=None
        ):
            """
            Формує стан "остаточного результату Tc ще немає".
            """

            data = make_unavailable_isotope()

            data.update({
                "delay_hours": delay_hours,
                "reference_hour": reference_hour,
                "reference_timestamp": reference_timestamp,
                "extrapolated": False,
                "ratio": None,
                "reason": reason
            })

            return data

        def extrapolate_previous_tc(
            reference_hour,
            reference_timestamp,
            reason
        ):
            """
            Екстраполює ПОПЕРЕДНІ КІНЦЕВІ межі питомої
            активності Tc.

            Цей шлях використовується:

            1. після остаточного переходу в режим екстраполяції;
            2. як резервна обробка одного невдалого годинного циклу.

            ВАЖЛИВО:
            разова помилка години сама по собі НЕ переводить
            алгоритм назавжди в extrapolation_started.
            """

            try:
                previous_upper = float(
                    history.get(
                        "last_result_conc_upper"
                    )
                )

                previous_lower = float(
                    history.get(
                        "last_result_conc_lower"
                    )
                )

            except (TypeError, ValueError):

                return build_tc_unavailable(
                    reason=reason,
                    reference_hour=reference_hour,
                    reference_timestamp=reference_timestamp
                )

            if (
                not math.isfinite(previous_upper)
                or not math.isfinite(previous_lower)
            ):
                return build_tc_unavailable(
                    reason=reason,
                    reference_hour=reference_hour,
                    reference_timestamp=reference_timestamp
                )

            # --------------------------------------------------------
            # ЕКСТРАПОЛЯЦІЯ ПИТОМОЇ АКТИВНОСТІ
            # --------------------------------------------------------

            conc_upper = (
                previous_upper
                * extrapolation_coeff
            )

            conc_lower = (
                previous_lower
                * extrapolation_coeff
            )

            concentration = (
                conc_upper + conc_lower
            ) / 2.0

            # Загальна активність.
            activity = (
                concentration
                * volume
            )

            activity_upper = (
                conc_upper
                * volume
            )

            activity_lower = (
                conc_lower
                * volume
            )

            # Для сумісності result["limits"] з рештою
            # алгоритмів переводимо питомі межі назад
            # у еквівалентні межі площі.
            upper_area = (
                conc_upper / coeff_Tc
            )

            lower_area = (
                conc_lower / coeff_Tc
            )

            central_area = (
                concentration / coeff_Tc
            )

            detected = tc_status(
                conc_upper,
                conc_lower
            )

            # Цей результат стає основою для наступної
            # екстраполяції.
            history[
                "last_result_conc_upper"
            ] = conc_upper

            history[
                "last_result_conc_lower"
            ] = conc_lower

            history[
                "last_result_reference_hour"
            ] = reference_hour

            history[
                "last_result_reference_timestamp"
            ] = reference_timestamp

            return {
                "available": True,

                "activity": activity,
                "concentration": concentration,

                "activity_upper": activity_upper,
                "activity_lower": activity_lower,

                "conc_upper": conc_upper,
                "conc_lower": conc_lower,

                "detected": detected,

                "sum_clean": central_area,
                "sum_raw": None,

                "limits": {
                    "upper": upper_area,
                    "lower": lower_area
                },

                "delay_hours": delay_hours,
                "reference_hour": reference_hour,
                "reference_timestamp": reference_timestamp,

                "extrapolated": True,
                "ratio": None,
                "reason": reason
            }

        def f_from_previous(reason):
            """Продовження F незалежно від валідності поточного спектра."""
            previous = history.get("last_f_result")
            if not isinstance(previous, dict) or not previous.get("available"):
                return make_unavailable_isotope()
            factor = f_extrapolation_coeff
            result = dict(previous)
            for key in ("concentration", "conc_upper", "conc_lower",
                        "activity", "activity_upper", "activity_lower",
                        "sum_clean"):
                if isinstance(result.get(key), (int, float)):
                    result[key] *= factor
            if isinstance(result.get("limits"), dict):
                result["limits"] = {key: val * factor for key, val in result["limits"].items()}
            result["sum_raw"] = None
            result["detected"] = tc_status(result["conc_upper"], result["conc_lower"])
            result["extrapolated"] = True
            result["reason"] = reason
            history["last_f_result"] = dict(result)
            return result

        def tc_result_at_hour(source, hour, timestamp, reason):
            """Створює Tc для заданої години без шестигодинного відставання."""
            result = dict(source)
            for key in ("concentration", "conc_upper", "conc_lower",
                        "activity", "activity_upper", "activity_lower", "sum_clean"):
                if isinstance(result.get(key), (int, float)):
                    result[key] *= extrapolation_coeff
            if isinstance(result.get("limits"), dict):
                result["limits"] = {key: val * extrapolation_coeff for key, val in result["limits"].items()}
            result["sum_raw"] = None
            result.update({"reference_hour": hour, "reference_timestamp": timestamp,
                        "delay_hours": delay_hours, "extrapolated": True,
                        "algorithm": "Tc extrapolation", "ratio": None,
                        "reason": reason})
            result["detected"] = tc_status(result["conc_upper"], result["conc_lower"])
            return result

        def hour_timestamp(hour):
            if hour == current_hour:
                return current_timestamp
            entry = get_reference_entry(hour)
            if entry is not None:
                return entry.get("timestamp")
            return history.get("tc_hour_timestamps", {}).get(str(hour))

        def switch_tc_to_current_hour(tc_data, reference_hour, reference_timestamp):
            """Заповнює невидані години і переводить Tc на поточний час."""
            negative = any(tc_data.get(key) is not None and tc_data[key] < 0
                        for key in ("concentration", "conc_upper", "conc_lower"))
            ratio = tc_data.get("ratio")
            ratio_trigger = ratio is not None and ratio < 1.5
            if not negative and not ratio_trigger:
                if tc_data.get("available"):
                    history["tc_last_valid"] = dict(tc_data)
                    history["tc_last_valid_hour"] = reference_hour
                return tc_data

            # Якщо перший Tc негативний — зберігаємо його як є,
            # екстраполяцію починаємо з другої години.
            last_valid = history.get("tc_last_valid")
            last_valid_hour = history.get("tc_last_valid_hour")
            if negative and last_valid is not None and last_valid_hour is not None:
                source = dict(last_valid)
                start_hour = int(last_valid_hour) + 1
            else:
                source = dict(tc_data)
                start_hour = reference_hour + 1


            # Зберігаємо розраховане значення опорної години,
            # оскільки основний результат цього виклику вже
            # відповідатиме поточній годині.
            if source is tc_data or (not negative and ratio_trigger):
                history["tc_backfill_results"].append(dict(tc_data))

            # Історія часу зберігається окремо до переходу, щоб
            # після обрізання tc_hours мітки не втрачались.
            backfill = []
            for hour in range(start_hour, current_hour + 1):
                source = tc_result_at_hour(source, hour, hour_timestamp(hour),
                                        "Постійна екстраполяція Tc")
                if hour < current_hour:
                    backfill.append(dict(source))
            history["tc_backfill_results"].extend(backfill)
            history["extrapolation_started"] = True
            history["tc_current_hour_mode"] = True
            history["last_result_conc_upper"] = source["conc_upper"]
            history["last_result_conc_lower"] = source["conc_lower"]
            history["last_result_reference_hour"] = current_hour
            history["last_result_reference_timestamp"] = current_timestamp
            return source

        def finalize_f_result(result):
            """Перевіряє h/h-2 та запам'ятовує результат F."""
            if history["f_extrapolation_started"]:
                return f_from_previous("Постійна екстраполяція F")
            measurements = history["f_measurements"]
            prior = next((item for item in measurements
                        if item["hour"] == current_hour - 2), None)
            if prior is not None and prior["concentration"] > 0:
                if result["concentration"] / prior["concentration"] > 0.7:
                    history["f_extrapolation_started"] = True
            measurements.append({"hour": current_hour,
                                "concentration": result["concentration"]})
            history["f_measurements"] = [item for item in measurements
                                        if item["hour"] >= current_hour - 2]
            result["extrapolated"] = False
            history["last_f_result"] = dict(result)
            return result

        def make_invalid_hour_result(reason):
            """
            Обробляє повністю невдалий годинний цикл ZB3.

            Інші чотири ізотопи в такому циклі недоступні.

            Для Tc:
                - години 1...6: результату ще немає;
                - після 6-ї години за наявності попереднього
                результату виконуємо погоджену екстраполяцію.
            """

            # --------------------------------------------------------
            # Зберігаємо сам факт існування цієї години.
            # --------------------------------------------------------

            history["tc_hours"].append({
                "hour": current_hour,
                "timestamp": current_timestamp,
                "valid": False,
                "sum_clean": None,
                "sum_raw": None,
                "upper": None,
                "lower": None
            })

            reference_hour = (
                current_hour - delay_hours
            )

            reference_entry = (
                get_reference_entry(reference_hour)
                if reference_hour >= 1
                else None
            )

            reference_timestamp = (
                reference_entry.get("timestamp")
                if isinstance(reference_entry, dict)
                else None
            )

            # --------------------------------------------------------
            # Перші 6 годин — фінального Tc ще немає.
            # --------------------------------------------------------

            if current_hour <= delay_hours:

                tc_data = build_tc_unavailable(
                    reason=reason
                )

            else:

                # Після 6-ї години при помилці використовуємо
                # погоджену екстраполяцію попереднього
                # кінцевого результату.
                if history.get("tc_current_hour_mode"):
                    tc_data = extrapolate_previous_tc(
                        current_hour, current_timestamp, reason
                    )
                else:
                    tc_data = extrapolate_previous_tc(
                        reference_hour, reference_timestamp, reason
                    )

            trim_history()

            unavailable = make_unavailable_isotope()

            return {
                "group": "reserve",

                "isotopes": [
                    "18F",
                    "99mTc",
                    "131I",
                    "177Lu",
                    "90Y"
                ],

                "18F": f_from_previous(reason),

                "99mTc": tc_data,

                "131I": dict(unavailable),
                "177Lu": dict(unavailable),
                "90Y": dict(unavailable),

                "real_time": diagnostic_real_time,
                "calculation_time": calculation_time,

                # Поточний годинний спектр повністю
                # розрахувати не вдалося.
                "measurement_valid": False,

                "invalid_reason": reason,

                            "history_updated": history
            }

        # ============================================================
        # 6. ЯКЩО ПОТОЧНА ГОДИНА ВЖЕ ПОЗНАЧЕНА ЯК НЕВАЛІДНА
        # ============================================================

        if not hour_valid:

            return make_invalid_hour_result(
                invalid_reason
                or
                "Некоректний годинний спектральний цикл."
            )

        # ============================================================
        # 7. ПЕРЕВІРКА ARR_1 / ARR_2
        # ============================================================

        if (
            not isinstance(
                arr1,
                (list, tuple, np.ndarray)
            )
            or
            not isinstance(
                arr2,
                (list, tuple, np.ndarray)
            )
        ):
            return make_invalid_hour_result(
                "ARR_1 або ARR_2 мають некоректний тип."
            )

        if (
            len(arr1) != 1023
            or
            len(arr2) != 1023
        ):
            return make_invalid_hour_result(
                "ARR_1 або ARR_2 мають некоректну довжину."
            )

        # ============================================================
        # 8. 90Y
        # ============================================================

        isotope_Y = "90Y"

        window_Y = self.GROUP_RESERVE_WINDOWS[
            isotope_Y
        ]

        coeff_Y = self.GROUP_RESERVE_COEFFICIENTS[
            isotope_Y
        ]

        sigma_Y = self.GROUP_RESERVE_SIGMA[
            isotope_Y
        ]

        # Центральна площа після віднімання фону.
        sum_Y_clean = self._calculate_window_sum(
            arr2,
            window_Y[0],
            window_Y[1]
        )

        # Статистична складова — з ARR_1.
        sum_Y_raw = self._calculate_window_sum(
            arr1,
            window_Y[0],
            window_Y[1]
        )

        limits_Y = self._calculate_limits(
            sum_Y_clean,
            sum_Y_raw,
            calculation_time,
            sigma_Y
        )

        conc_Y = (
            sum_Y_clean
            * coeff_Y
        )

        activity_Y = (
            conc_Y
            * volume
        )

        conc_Y_upper = (
            limits_Y["upper"]
            * coeff_Y
        )

        conc_Y_lower = (
            limits_Y["lower"]
            * coeff_Y
        )

        activity_Y_upper = (
            conc_Y_upper
            * volume
        )

        activity_Y_lower = (
            conc_Y_lower
            * volume
        )

        detected_Y = tc_status(
            limits_Y["upper"],
            limits_Y["lower"]
        )

        # ============================================================
        # 9. 131I — БАЗОВИЙ СПЕКТР
        # ============================================================

        isotope_I = "131I"

        # Кінцеве вікно активності I.
        window_I = self.GROUP_RESERVE_WINDOWS[
            isotope_I
        ]

        # Окреме вікно для масштабування базового I.
        base_window_I = (
            self.GROUP_RESERVE_BASE_I_WINDOW
        )

        coeff_I = self.GROUP_RESERVE_COEFFICIENTS[
            isotope_I
        ]

        sigma_I = self.GROUP_RESERVE_SIGMA[
            isotope_I
        ]

        # Базовий I-131 є обов'язковим.
        base_spectrum = self._load_base_spectrum(
            "base_I"
        )

        if base_spectrum is None:

            return make_invalid_hour_result(
                "Базовий спектр I-131.txt відсутній "
                "або пошкоджений."
            )

        if len(base_spectrum) != 1023:

            return make_invalid_hour_result(
                "Базовий спектр I-131 має некоректну "
                "довжину."
            )

        # ============================================================
        # 10. МАСШТАБУВАННЯ I — 115...150
        # ============================================================

        sum_I_arr2_base = (
            self._calculate_window_sum(
                arr2,
                base_window_I[0],
                base_window_I[1]
            )
        )

        sum_base_I = (
            self._calculate_window_sum(
                base_spectrum,
                base_window_I[0],
                base_window_I[1]
            )
        )

        # За інформацією консультанта базовий спектр
        # незмінний і ця площа у штатному стані
        # не повинна бути <= 0.
        #
        # Якщо це сталося, вважаємо поточний цикл
        # нерозрахованим, а НЕ змінюємо формулу.
        if (
            not math.isfinite(sum_base_I)
            or
            sum_base_I <= 0.0
        ):
            return make_invalid_hour_result(
                "Некоректна площа базового спектра "
                "I-131 у каналах 115-150."
            )

        # Поточна площа ARR_2 може бути навіть
        # нульовою або від'ємною.
        scale_I = (
            sum_I_arr2_base
            / sum_base_I
        )

        if not math.isfinite(scale_I):

            return make_invalid_hour_result(
                "Некоректний коефіцієнт "
                "масштабування I-131."
            )

        # ============================================================
        # 11. ARR_3
        # ============================================================

        arr3 = [
            value * scale_I
            for value in base_spectrum
        ]

        if any(
            not math.isfinite(value)
            for value in arr3
        ):
            return make_invalid_hour_result(
                "ARR_3 містить некоректні значення."
            )

        # ============================================================
        # 12. КІНЦЕВИЙ 131I — 90...150
        # ============================================================

        sum_I_clean = (
            self._calculate_window_sum(
                arr3,
                window_I[0],
                window_I[1]
            )
        )

        # За уточненням консультанта:
        #
        # під квадратним коренем для I
        # використовується ARR_2[90..150] згідно з Excel.
        sum_I_raw = (
            self._calculate_window_sum(
                arr1,
                window_I[0],
                window_I[1]
            )
        )

        limits_I = self._calculate_limits(
            sum_I_clean,
            sum_I_raw,
            calculation_time,
            sigma_I
        )

        conc_I = (
            sum_I_clean
            * coeff_I
        )

        activity_I = (
            conc_I
            * volume
        )

        conc_I_upper = (
            limits_I["upper"]
            * coeff_I
        )

        conc_I_lower = (
            limits_I["lower"]
            * coeff_I
        )

        activity_I_upper = (
            conc_I_upper
            * volume
        )

        activity_I_lower = (
            conc_I_lower
            * volume
        )

        detected_I = tc_status(
            limits_I["upper"],
            limits_I["lower"]
        )

        # ============================================================
        # 13. ARR_4 = ARR_2 - ARR_3
        # ============================================================

        arr4 = [
            arr2[i] - arr3[i]
            for i in range(1023)
        ]

        # Від'ємні значення ARR_4 ДОПУСТИМІ.
        #
        # Перевіряємо тільки NaN / inf.
        if any(
            not math.isfinite(value)
            for value in arr4
        ):
            return make_invalid_hour_result(
                "ARR_4 містить некоректні значення."
            )

        # ============================================================
        # 14. 177Lu
        # ============================================================

        isotope_Lu = "177Lu"

        window_Lu = self.GROUP_RESERVE_WINDOWS[
            isotope_Lu
        ]

        coeff_Lu = self.GROUP_RESERVE_COEFFICIENTS[
            isotope_Lu
        ]

        sigma_Lu = self.GROUP_RESERVE_SIGMA[
            isotope_Lu
        ]

        sum_Lu_clean = (
            self._calculate_window_sum(
                arr4,
                window_Lu[0],
                window_Lu[1]
            )
        )

        sum_Lu_raw = (
            self._calculate_window_sum(
                arr1,
                window_Lu[0],
                window_Lu[1]
            )
        )

        limits_Lu = self._calculate_limits(
            sum_Lu_clean,
            sum_Lu_raw,
            calculation_time,
            sigma_Lu
        )

        conc_Lu = (
            sum_Lu_clean
            * coeff_Lu
        )

        activity_Lu = (
            conc_Lu
            * volume
        )

        conc_Lu_upper = (
            limits_Lu["upper"]
            * coeff_Lu
        )

        conc_Lu_lower = (
            limits_Lu["lower"]
            * coeff_Lu
        )

        activity_Lu_upper = (
            conc_Lu_upper
            * volume
        )

        activity_Lu_lower = (
            conc_Lu_lower
            * volume
        )

        detected_Lu = tc_status(
            limits_Lu["upper"],
            limits_Lu["lower"]
        )

        # ============================================================
        # 15. 18F
        # ============================================================

        isotope_F = "18F"

        window_F = self.GROUP_RESERVE_WINDOWS[
            isotope_F
        ]

        coeff_F = self.GROUP_RESERVE_COEFFICIENTS[
            isotope_F
        ]

        sigma_F = self.GROUP_RESERVE_SIGMA[
            isotope_F
        ]

        sum_F_clean = (
            self._calculate_window_sum(
                arr4,
                window_F[0],
                window_F[1]
            )
        )

        sum_F_raw = (
            self._calculate_window_sum(
                arr1,
                window_F[0],
                window_F[1]
            )
        )

        limits_F = self._calculate_limits(
            sum_F_clean,
            sum_F_raw,
            calculation_time,
            sigma_F
        )

        conc_F = (
            sum_F_clean
            * coeff_F
        )

        activity_F = (
            conc_F
            * volume
        )

        conc_F_upper = (
            limits_F["upper"]
            * coeff_F
        )

        conc_F_lower = (
            limits_F["lower"]
            * coeff_F
        )

        activity_F_upper = (
            conc_F_upper
            * volume
        )

        activity_F_lower = (
            conc_F_lower
            * volume
        )

        detected_F = tc_status(
            limits_F["upper"],
            limits_F["lower"]
        )

        # Результат F спочатку формується з поточного ARR_4.
        f_data = finalize_f_result({
            "available": True,
            "activity": activity_F, "concentration": conc_F,
            "activity_upper": activity_F_upper, "activity_lower": activity_F_lower,
            "conc_upper": conc_F_upper, "conc_lower": conc_F_lower,
            "detected": detected_F, "sum_clean": sum_F_clean,
            "sum_raw": sum_F_raw, "limits": limits_F
        })

        # ============================================================
        # 16. ПОТОЧНИЙ ПОЧАТКОВИЙ РОЗРАХУНОК 99mTc
        # ============================================================

        window_Tc = self.GROUP_RESERVE_WINDOWS[
            isotope_Tc
        ]

        sigma_Tc = self.GROUP_RESERVE_SIGMA[
            isotope_Tc
        ]

        # Поточна площа Tc після вилучення I.
        sum_Tc_clean_current = (
            self._calculate_window_sum(
                arr4,
                window_Tc[0],
                window_Tc[1]
            )
        )

        # Статистична складова Tc з ARR_1.
        sum_Tc_raw_current = (
            self._calculate_window_sum(
                arr1,
                window_Tc[0],
                window_Tc[1]
            )
        )

        current_limits_Tc = (
            self._calculate_limits(
                sum_Tc_clean_current,
                sum_Tc_raw_current,
                calculation_time,
                sigma_Tc
            )
        )

        # ============================================================
        # 17. ЗБЕРІГАЄМО ПОТОЧНУ ГОДИНУ Tc
        # ============================================================

        current_tc_entry = {
            "hour": current_hour,
            "timestamp": current_timestamp,
            "valid": True,

            "sum_clean": sum_Tc_clean_current,
            "sum_raw": sum_Tc_raw_current,

            "upper": current_limits_Tc["upper"],
            "lower": current_limits_Tc["lower"]
        }

        history["tc_hours"].append(
            current_tc_entry
        )

        # ============================================================
        # 18. ПЕРШІ ШІСТЬ ГОДИН
        # ============================================================
        #
        # Ми вже зберегли:
        #
        #     - площу;
        #     - upper;
        #     - lower;
        #     - timestamp.
        #
        # Але фінального результату Tc ще немає.

        if current_hour <= delay_hours:

            tc_data = build_tc_unavailable(
                reason=(
                    "Для розрахунку 99mTc необхідно "
                    "накопичити 6 годин історії."
                )
            )

            trim_history()

            result = {
                "group": "reserve",

                "isotopes": [
                    "18F",
                    "99mTc",
                    "131I",
                    "177Lu",
                    "90Y"
                ],

                "18F": f_data,

                "99mTc": tc_data,

                "131I": {
                    "available": True,
                    "activity": activity_I,
                    "concentration": conc_I,
                    "activity_upper": activity_I_upper,
                    "activity_lower": activity_I_lower,
                    "conc_upper": conc_I_upper,
                    "conc_lower": conc_I_lower,
                    "detected": detected_I,
                    "sum_clean": sum_I_clean,
                    "sum_raw": sum_I_raw,
                    "limits": limits_I
                },

                "177Lu": {
                    "available": True,
                    "activity": activity_Lu,
                    "concentration": conc_Lu,
                    "activity_upper": activity_Lu_upper,
                    "activity_lower": activity_Lu_lower,
                    "conc_upper": conc_Lu_upper,
                    "conc_lower": conc_Lu_lower,
                    "detected": detected_Lu,
                    "sum_clean": sum_Lu_clean,
                    "sum_raw": sum_Lu_raw,
                    "limits": limits_Lu
                },

                "90Y": {
                    "available": True,
                    "activity": activity_Y,
                    "concentration": conc_Y,
                    "activity_upper": activity_Y_upper,
                    "activity_lower": activity_Y_lower,
                    "conc_upper": conc_Y_upper,
                    "conc_lower": conc_Y_lower,
                    "detected": detected_Y,
                    "sum_clean": sum_Y_clean,
                    "sum_raw": sum_Y_raw,
                    "limits": limits_Y
                },

                "real_time": diagnostic_real_time,
                "calculation_time": calculation_time,

                "measurement_valid": True,

                "components": {
                    "iodine_scaled": arr3,
                    "after_iodine_subtraction": arr4
                },

                            "history_updated": history
            }

            return result

        # ============================================================
        # 19. ВИЗНАЧАЄМО ГОДИНУ 6 ГОДИН ТОМУ
        # ============================================================

        reference_hour = (
            current_hour
            - delay_hours
        )

        reference_entry = get_reference_entry(
            reference_hour
        )

        reference_timestamp = (
            reference_entry.get("timestamp")
            if isinstance(reference_entry, dict)
            else None
        )

        # ============================================================
        # 20. ЯКЩО МИ ВЖЕ У ПОСТІЙНІЙ ЕКСТРАПОЛЯЦІЇ
        # ============================================================
        #
        # Після ratio < 1.5 повернення до ratio / p17 / p18
        # більше немає до нового заповнення цистерни.

        if history.get(
            "extrapolation_started",
            False
        ):

            tc_data = extrapolate_previous_tc(
                current_hour,
                current_timestamp,
                "Постійний режим екстраполяції 99mTc."
            )

            trim_history()

        else:

            # ========================================================
            # 21. ПЕРЕВІРЯЄМО ШЕСТИГОДИННИЙ ОПОРНИЙ ЗАПИС
            # ========================================================

            reference_valid = (
                isinstance(reference_entry, dict)
                and reference_entry.get("valid") is True
            )

            if not reference_valid:

                # Немає коректного вимірювання рівно 6 годин тому.
                #
                # За погодженим правилом використовуємо
                # екстраполяцію попереднього кінцевого результату,
                # якщо він уже існує.
                tc_data = extrapolate_previous_tc(
                    reference_hour,
                    reference_timestamp,
                    (
                        "Відсутній коректний Tc-запис "
                        "рівно 6 годин тому."
                    )
                )

                trim_history()

            else:

                # ====================================================
                # 22. ОТРИМУЄМО СТАРІ ДАНІ Tc
                # ====================================================

                try:
                    old_sum = float(
                        reference_entry["sum_clean"]
                    )

                    old_upper = float(
                        reference_entry["upper"]
                    )

                    old_lower = float(
                        reference_entry["lower"]
                    )

                except (
                    KeyError,
                    TypeError,
                    ValueError
                ):

                    tc_data = extrapolate_previous_tc(
                        reference_hour,
                        reference_timestamp,
                        "Пошкоджений шестигодинний Tc-запис."
                    )

                    trim_history()

                else:

                    # ================================================
                    # 23. RATIO
                    # ================================================
                    #
                    # Порівнюємо площу шестигодинної давності
                    # з поточною:
                    #
                    #     ratio = OLD / CURRENT
                    #
                    # Для Tc з періодом близько 6 годин таке
                    # відношення природно знаходиться біля 2.

                    if (
                        not math.isfinite(
                            sum_Tc_clean_current
                        )
                        or
                        abs(
                            sum_Tc_clean_current
                        ) < 1e-12
                    ):

                        # Ділення на нуль або практично нуль
                        # неможливе.
                        #
                        # Алгоритм не підміняємо вигаданим ratio.
                        tc_data = extrapolate_previous_tc(
                            reference_hour,
                            reference_timestamp,
                            (
                                "Неможливо визначити ratio Tc: "
                                "поточна площа дорівнює нулю."
                            )
                        )

                        trim_history()

                    else:

                        ratio = (
                            old_sum
                            / sum_Tc_clean_current
                        )

                        if not math.isfinite(ratio):

                            tc_data = extrapolate_previous_tc(
                                reference_hour,
                                reference_timestamp,
                                "Отримано некоректний ratio Tc."
                            )

                            trim_history()

                        else:

                            # ========================================
                            # 24. КОЕФІЦІЄНТИ РОЗПАДУ ЗА 6 ГОДИН
                            # ========================================

                            six_hours_seconds = (
                                calculation_time
                                * delay_hours
                            )

                            K_Tc = (
                                self._calculate_decay_coefficient(
                                    six_hours_seconds,
                                    tc_half_life_minutes
                                )
                            )

                            K_Lu = (
                                self._calculate_decay_coefficient(
                                    six_hours_seconds,
                                    lu_half_life_minutes
                                )
                            )

                            K_F = (
                                self._calculate_decay_coefficient(
                                    six_hours_seconds,
                                    f_half_life_minutes
                                )
                            )

                            if (
                                not math.isfinite(K_Tc)
                                or
                                not math.isfinite(K_Lu)
                                or
                                not math.isfinite(K_F)
                            ):
                                tc_data = extrapolate_previous_tc(
                                    reference_hour,
                                    reference_timestamp,
                                    (
                                        "Некоректні коефіцієнти "
                                        "розпаду Tc/Lu/F."
                                    )
                                )

                                trim_history()

                            else:

                                # ====================================
                                # 25. ВИБІР p17 / p18
                                # ====================================
                                #
                                # ratio < 1.5:
                                #
                                #     ПОТОЧНИЙ результат все одно
                                #     рахуємо за p17 Tc+Lu;
                                #
                                #     тільки НАСТУПНІ години
                                #     переходять на екстраполяцію.
                                #
                                # ratio == 1.5:
                                #
                                #     звичайний режим.
                                #
                                # ratio <= 2:
                                #
                                #     p17 Tc+Lu.
                                #
                                # ratio > 2:
                                #
                                #     p18 Tc+F.

                                use_p17 = (
                                    ratio <= 2.0
                                )

                                start_extrapolation_after_this = (
                                    ratio < 1.5
                                )

                                if use_p17:

                                    denominator = (
                                        K_Tc - K_Lu
                                    )

                                    if abs(denominator) < 1e-12:

                                        tc_data = (
                                            extrapolate_previous_tc(
                                                reference_hour,
                                                reference_timestamp,
                                                (
                                                    "K_Tc - K_Lu "
                                                    "занадто малий."
                                                )
                                            )
                                        )

                                        trim_history()

                                    else:

                                        # ============================
                                        # p17 — Tc + Lu
                                        # ============================
                                        #
                                        # Перехресні upper/lower
                                        # підтверджені консультантом.
                                        #
                                        # ВАЖЛИВО:
                                        # old_upper / old_lower —
                                        # це СТАРІ МЕЖІ Tc,
                                        # а не межі Lu або Y.

                                        dynamic_upper = (
                                            current_limits_Tc["lower"]
                                            - K_Lu * old_upper
                                        ) / denominator

                                        dynamic_lower = (
                                            current_limits_Tc["upper"]
                                            - K_Lu * old_lower
                                        ) / denominator

                                        # Межі ПИТОМОЇ активності.
                                        conc_Tc_upper = (
                                            dynamic_upper
                                            * coeff_Tc
                                        )

                                        conc_Tc_lower = (
                                            dynamic_lower
                                            * coeff_Tc
                                        )

                                        # Центральна питома активність
                                        # за прямою вказівкою консультанта.
                                        conc_Tc = (
                                            conc_Tc_upper
                                            + conc_Tc_lower
                                        ) / 2.0

                                        activity_Tc = (
                                            conc_Tc
                                            * volume
                                        )

                                        activity_Tc_upper = (
                                            conc_Tc_upper
                                            * volume
                                        )

                                        activity_Tc_lower = (
                                            conc_Tc_lower
                                            * volume
                                        )

                                        detected_Tc = tc_status(
                                            conc_Tc_upper,
                                            conc_Tc_lower
                                        )

                                        history[
                                            "last_result_conc_upper"
                                        ] = conc_Tc_upper

                                        history[
                                            "last_result_conc_lower"
                                        ] = conc_Tc_lower

                                        history[
                                            "last_result_reference_hour"
                                        ] = reference_hour

                                        history[
                                            "last_result_reference_timestamp"
                                        ] = reference_timestamp

                                        # Перехід у постійну
                                        # екстраполяцію відбудеться
                                        # вже з НАСТУПНОЇ години.
                                        if (
                                            start_extrapolation_after_this
                                        ):
                                            history[
                                                "extrapolation_started"
                                            ] = True

                                        tc_data = {
                                            "available": True,

                                            "activity": activity_Tc,
                                            "concentration": conc_Tc,

                                            "activity_upper":
                                                activity_Tc_upper,

                                            "activity_lower":
                                                activity_Tc_lower,

                                            "conc_upper":
                                                conc_Tc_upper,

                                            "conc_lower":
                                                conc_Tc_lower,

                                            "detected":
                                                detected_Tc,

                                            # Центральний еквівалент
                                            # площі.
                                            "sum_clean": (
                                                dynamic_upper
                                                + dynamic_lower
                                            ) / 2.0,

                                            # Для діагностики
                                            # залишаємо стару raw-площу,
                                            # до якої відноситься результат.
                                            "sum_raw":
                                                reference_entry.get(
                                                    "sum_raw"
                                                ),

                                            "limits": {
                                                "upper":
                                                    dynamic_upper,
                                                "lower":
                                                    dynamic_lower
                                            },

                                            "delay_hours":
                                                delay_hours,

                                            "reference_hour":
                                                reference_hour,

                                            "reference_timestamp":
                                                reference_timestamp,

                                            "ratio": ratio,

                                            "algorithm":
                                                "Tc+Lu",

                                            "extrapolated": False,

                                            "extrapolation_starts_next":
                                                start_extrapolation_after_this
                                        }

                                        trim_history()

                                else:

                                    denominator = (
                                        K_Tc - K_F
                                    )

                                    if abs(denominator) < 1e-12:

                                        tc_data = (
                                            extrapolate_previous_tc(
                                                reference_hour,
                                                reference_timestamp,
                                                (
                                                    "K_Tc - K_F "
                                                    "занадто малий."
                                                )
                                            )
                                        )

                                        trim_history()

                                    else:

                                        # ============================
                                        # p18 — Tc + F
                                        # ============================
                                        #
                                        # Як і у p17,
                                        # old_upper / old_lower —
                                        # це СТАРІ МЕЖІ Tc.

                                        dynamic_upper = (
                                            current_limits_Tc["lower"]
                                            - K_F * old_upper
                                        ) / denominator

                                        dynamic_lower = (
                                            current_limits_Tc["upper"]
                                            - K_F * old_lower
                                        ) / denominator

                                        conc_Tc_upper = (
                                            dynamic_upper
                                            * coeff_Tc
                                        )

                                        conc_Tc_lower = (
                                            dynamic_lower
                                            * coeff_Tc
                                        )

                                        conc_Tc = (
                                            conc_Tc_upper
                                            + conc_Tc_lower
                                        ) / 2.0

                                        activity_Tc = (
                                            conc_Tc
                                            * volume
                                        )

                                        activity_Tc_upper = (
                                            conc_Tc_upper
                                            * volume
                                        )

                                        activity_Tc_lower = (
                                            conc_Tc_lower
                                            * volume
                                        )

                                        detected_Tc = tc_status(
                                            conc_Tc_upper,
                                            conc_Tc_lower
                                        )

                                        history[
                                            "last_result_conc_upper"
                                        ] = conc_Tc_upper

                                        history[
                                            "last_result_conc_lower"
                                        ] = conc_Tc_lower

                                        history[
                                            "last_result_reference_hour"
                                        ] = reference_hour

                                        history[
                                            "last_result_reference_timestamp"
                                        ] = reference_timestamp

                                        tc_data = {
                                            "available": True,

                                            "activity":
                                                activity_Tc,

                                            "concentration":
                                                conc_Tc,

                                            "activity_upper":
                                                activity_Tc_upper,

                                            "activity_lower":
                                                activity_Tc_lower,

                                            "conc_upper":
                                                conc_Tc_upper,

                                            "conc_lower":
                                                conc_Tc_lower,

                                            "detected":
                                                detected_Tc,

                                            "sum_clean": (
                                                dynamic_upper
                                                + dynamic_lower
                                            ) / 2.0,

                                            "sum_raw":
                                                reference_entry.get(
                                                    "sum_raw"
                                                ),

                                            "limits": {
                                                "upper":
                                                    dynamic_upper,
                                                "lower":
                                                    dynamic_lower
                                            },

                                            "delay_hours":
                                                delay_hours,

                                            "reference_hour":
                                                reference_hour,

                                            "reference_timestamp":
                                                reference_timestamp,

                                            "ratio":
                                                ratio,

                                            "algorithm":
                                                "Tc+F",

                                            "extrapolated":
                                                False,

                                            "extrapolation_starts_next":
                                                False
                                        }

                                        trim_history()

        # Рішення про незворотний перехід Tc приймаємо після
        # обчислення p17/p18, не змінюючи самі формули консультанта.
        if tc_data.get("available") and not history.get("tc_current_hour_mode"):
            tc_data = switch_tc_to_current_hour(tc_data, reference_hour, reference_timestamp)

        # ============================================================
        # 26. ФОРМУЄМО ЗАГАЛЬНИЙ РЕЗУЛЬТАТ
        # ============================================================

        result = {
            "group": "reserve",

            # Порядок залишаємо стабільним для GUI / Bridge.
            "isotopes": [
                "18F",
                "99mTc",
                "131I",
                "177Lu",
                "90Y"
            ],

            "18F": f_data,

            "99mTc": tc_data,

            "131I": {
                "available": True,

                "activity": activity_I,
                "concentration": conc_I,

                "activity_upper": activity_I_upper,
                "activity_lower": activity_I_lower,

                "conc_upper": conc_I_upper,
                "conc_lower": conc_I_lower,

                "detected": detected_I,

                "sum_clean": sum_I_clean,
                "sum_raw": sum_I_raw,

                "limits": limits_I
            },

            "177Lu": {
                "available": True,

                "activity": activity_Lu,
                "concentration": conc_Lu,

                "activity_upper": activity_Lu_upper,
                "activity_lower": activity_Lu_lower,

                "conc_upper": conc_Lu_upper,
                "conc_lower": conc_Lu_lower,

                "detected": detected_Lu,

                "sum_clean": sum_Lu_clean,
                "sum_raw": sum_Lu_raw,

                "limits": limits_Lu
            },

            "90Y": {
                "available": True,

                "activity": activity_Y,
                "concentration": conc_Y,

                "activity_upper": activity_Y_upper,
                "activity_lower": activity_Y_lower,

                "conc_upper": conc_Y_upper,
                "conc_lower": conc_Y_lower,

                "detected": detected_Y,

                "sum_clean": sum_Y_clean,
                "sum_raw": sum_Y_raw,

                "limits": limits_Y
            },

            # Фактичне ПК-часове значення.
            "real_time": diagnostic_real_time,

            # Реальне математичне T алгоритму.
            "calculation_time": calculation_time,

            "measurement_valid": True,

            "components": {
                "iodine_scaled": arr3,
                "after_iodine_subtraction": arr4
            },

                        "history_updated": history
        }

        return result




    def identify_isotopes_alim(
        self,
        spectrum,
        cistern_position,
        history=None
    ):
        """
        Головний вхід у алгоритм ідентифікації ALIM.

        Формат spectrum:

            1023 спектральні канали
            +
            фактичний час спектрального циклу ПК.

        ================================================================
        ЧАСОВА СЕМАНТИКА
        ================================================================

        actual_cycle_time:
            фактичний час циклу, виміряний ПК.

        calculation_time:
            час T, який використовується у математичному алгоритмі.

        За контрольними Excel консультанта:

            група A:
                T = 3600 с

            група B:
                T = 3600 с

            reserve / ZB3:
                T = 3600 с

        Отже для цих алгоритмів:

            T1 = 3600 - DEAD_TIME_COEFF * sum(k)

        Фактичний час ПК залишається тільки діагностичною
        інформацією і не впливає на математичне T.

        """

        # ============================================================
        # 1. БЕЗПЕЧНА ПОЧАТКОВА ІСТОРІЯ
        # ============================================================

        safe_history = (
            history
            if isinstance(history, dict)
            else {}
        )

        # ============================================================
        # 2. ПЕРЕВІРЯЄМО ФОРМАТ СПЕКТРУ
        # ============================================================

        if not isinstance(
            spectrum,
            (list, tuple, np.ndarray)
        ):
            self.ui.textEdit.append(
                "Помилка ALIM: спектр має некоректний тип."
            )
            return None, safe_history

        if len(spectrum) != 1024:
            self.ui.textEdit.append(
                f"Помилка ALIM: очікується 1024 значення "
                f"(1023 канали + T), отримано {len(spectrum)}."
            )
            return None, safe_history

        # ============================================================
        # 3. ФАКТИЧНИЙ ЧАС ЦИКЛУ ПК
        # ============================================================

        try:
            actual_cycle_time = float(
                spectrum[1023]
            )

        except (TypeError, ValueError):

            self.ui.textEdit.append(
                "Помилка ALIM: фактичний час накопичення "
                "не є числом."
            )

            return None, safe_history

        if (
            not math.isfinite(actual_cycle_time)
            or
            actual_cycle_time <= 0.0
        ):
            self.ui.textEdit.append(
                f"Помилка ALIM: некоректний фактичний "
                f"час циклу={actual_cycle_time}."
            )

            return None, safe_history

        # ============================================================
        # 4. ВИЗНАЧАЄМО ГРУПУ ДО НОРМУВАННЯ
        # ============================================================
        #
        # Це принципово важливо.
        #
        # Для B та reserve необхідно знати групу ДО створення ARR_1,
        # тому що для них T1 повинен розраховуватися від T=3600.

        if cistern_position not in self.cistern_groups:

            self.ui.textEdit.append(
                f"Помилка ALIM: невідомий номер цистерни "
                f"{cistern_position}."
            )

            return None, safe_history

        group = self.cistern_groups[
            cistern_position
        ]

        # ============================================================
        # 5. ОТРИМУЄМО ОБ'ЄМ ЦИСТЕРНИ
        # ============================================================

        volume = self._get_cistern_volume(
            cistern_position
        )

        try:
            volume = float(volume)

        except (TypeError, ValueError):

            self.ui.textEdit.append(
                f"Помилка ALIM: некоректний об'єм "
                f"цистерни {cistern_position}."
            )

            return None, safe_history

        if (
            not math.isfinite(volume)
            or
            volume <= 0.0
        ):
            self.ui.textEdit.append(
                f"Помилка ALIM: некоректний об'єм "
                f"цистерни {cistern_position}: {volume}."
            )

            return None, safe_history

        # ============================================================
        # 6. ВИЗНАЧАЄМО РОЗРАХУНКОВИЙ T
        # ============================================================
        #
        # За контрольними Excel консультанта для всіх трьох груп
        # математичний час алгоритму фіксований:
        #
        #     A       -> T = 3600 с
        #     B       -> T = 3600 с
        #     reserve -> T = 3600 с
        #
        # Фактичний час ПК зберігається окремо лише для діагностики.

        if group in ("A", "B", "reserve"):

            # --------------------------------------------------------
            # Для трьохізотопного алгоритму групи B
            # та п'ятиізотопного резервного алгоритму ZB3
            # консультант підтвердив:
            #
            #               T = 3600 секунд.
            # --------------------------------------------------------

            calculation_time = 3600.0
        else:
            self.ui.textEdit.append(
                f"Помилка ALIM: невідома група цистерни '{group}'."
            )
            return None, safe_history

        # ============================================================
        # 7. ДОПОМІЖНА ОБРОБКА НЕВАЛІДНОЇ ГОДИНИ RESERVE
        # ============================================================
        #
        # У резервному алгоритмі важливо не просто пропустити
        # невдалий спектр.
        #
        # Якщо пропустити годину, послідовність:
        #
        #       7 ↔ 1
        #       8 ↔ 2
        #       9 ↔ 3
        #
        # буде порушена.
        #
        # Тому резервний алгоритм повинен знати, що фізично
        # годинний цикл відбувся, але результат спектру невалідний.

        def process_invalid_reserve_hour(reason):
            """
            Передає невалідну годину в алгоритм ZB3.

            Сам _identify_group_reserve() вирішує:

            - якщо кінцевого Tc ще немає -> available=False;
            - якщо попередній Tc вже є -> екстраполяція;
            - інші ізотопи поточного невалідного спектру
            залишаються unavailable.
            """

            if group != "reserve":
                return None, safe_history

            self.ui.textEdit.append(
                f"ZB3: поточний спектральний цикл "
                f"позначено як невалідний: {reason}"
            )

            result = self._identify_group_reserve(
                None,
                None,
                actual_cycle_time,
                volume,
                safe_history,
                hour_valid=False,
                invalid_reason=reason
            )

            if not result:
                return None, safe_history

            updated_history = result.pop(
                "history_updated",
                safe_history
            )

            return result, updated_history

        # ============================================================
        # 8. ПЕРЕВІРЯЄМО СИРІ 1023 КАНАЛИ
        # ============================================================

        raw_spectrum = []

        for index, value in enumerate(
            spectrum[:1023]
        ):

            try:
                value_f = float(value)

            except (TypeError, ValueError):

                reason = (
                    f"канал {index} не є числом"
                )

                if group == "reserve":
                    return process_invalid_reserve_hour(
                        reason
                    )

                self.ui.textEdit.append(
                    f"Помилка ALIM: {reason}."
                )

                return None, safe_history

            # --------------------------------------------------------
            # Сирі відліки детектора повинні бути:
            #
            #     - скінченними;
            #     - не від'ємними.
            #
            # Від'ємні значення дозволяються вже пізніше,
            # після віднімання фону в ARR_2 / ARR_4.
            # --------------------------------------------------------

            if (
                not math.isfinite(value_f)
                or
                value_f < 0.0
            ):

                reason = (
                    f"некоректне значення каналу "
                    f"{index}: {value_f}"
                )

                if group == "reserve":
                    return process_invalid_reserve_hour(
                        reason
                    )

                self.ui.textEdit.append(
                    f"Помилка ALIM: {reason}."
                )

                return None, safe_history

            raw_spectrum.append(
                value_f
            )

        # ============================================================
        # 9. ARR_1 — НОРМУВАННЯ З УРАХУВАННЯМ МЕРТВОГО ЧАСУ
        # ============================================================
        #
        # Для B / reserve:
        #
        #     calculation_time = 3600
        #
        # тому всередині _normalize_spectrum():
        #
        #     T1 = 3600 - DEAD_TIME_COEFF * sum(k)
        #
        # Для A поки використовується фактичний час.

        arr1 = self._normalize_spectrum(
            raw_spectrum,
            calculation_time
        )

        if arr1 is None:

            sum_k = math.fsum(
                raw_spectrum
            )

            corrected_time = (
                calculation_time
                - self.DEAD_TIME_COEFF * sum_k
            )

            reason = (
                "неможливо виконати нормування спектру "
                f"(T={calculation_time:.6f} с, "
                f"T1={corrected_time:.6f} с)"
            )

            if group == "reserve":

                return process_invalid_reserve_hour(
                    reason
                )

            self.ui.textEdit.append(
                f"Помилка ALIM: {reason}."
            )

            return None, safe_history

        # ============================================================
        # 10. ARR_2 — ВІДНІМАННЯ ФОНУ
        # ============================================================

        arr2 = self._subtract_background(
            arr1
        )

        if arr2 is None:

            reason = (
                "коректний background.txt недоступний; "
                "розрахунок без віднімання фону заборонено"
            )

            if group == "reserve":

                return process_invalid_reserve_hour(
                    reason
                )

            self.ui.textEdit.append(
                f"Помилка ALIM: {reason}."
            )

            return None, safe_history

        # ============================================================
        # 11. ВИКЛИКАЄМО АЛГОРИТМ ПОТРІБНОЇ ГРУПИ
        # ============================================================

        if group == "A":

            result = self._identify_group_A(
                arr1,
                arr2,
                calculation_time,
                volume,
                safe_history
            )

            if not result:
                return None, safe_history

            updated_history = result.pop(
                "history_updated",
                {}
            )

        elif group == "B":

            result = self._identify_group_B(
                arr1,
                arr2,

                # Фактичний час передається тільки
                # як діагностичне значення.
                actual_cycle_time,

                volume
            )

            if not result:
                return None, safe_history

            updated_history = {}

        elif group == "reserve":

            result = self._identify_group_reserve(
                arr1,
                arr2,

                # Усередині reserve T вже жорстко 3600.
                # actual_cycle_time потрібен для діагностики.
                actual_cycle_time,

                volume,
                safe_history,

                hour_valid=True
            )

            if not result:
                return None, safe_history

            updated_history = result.pop(
                "history_updated",
                safe_history
            )

        else:

            self.ui.textEdit.append(
                f"Помилка ALIM: невідома група "
                f"цистерни '{group}'."
            )

            return None, safe_history

        # ============================================================
        # 12. ДІАГНОСТИЧНА ІНФОРМАЦІЯ ПРО ЧАС
        # ============================================================

        if isinstance(result, dict):

            # Фактичний час ПК.
            result["real_time"] = (
                actual_cycle_time
            )

            # Час, використаний математичним алгоритмом.
            result["calculation_time"] = (
                calculation_time
            )

        # ============================================================
        # 13. ПОВЕРТАЄМО РЕЗУЛЬТАТ
        # ============================================================

        return result, updated_history  

    




































    def _build_zb_raddose_update(
        self,
        card,
        serial_number,
        temperature,
        paed,
        high_failure,
        low_failure,
        result_valid,
        temperature_valid = False
    ):
        """
        Формирует ОБЫЧНОЕ обновление ZB после пакета RadDose.

        Этот пакет обновляет только оперативные параметры детектора:

            - number;
            - sn;
            - temperature;
            - paed;
            - high_sensitivity;
            - low_sensitivity;
            - valid;
            - device_connection.

        ВАЖНО:

        Здесь намеренно НЕТ:

            ready_to_drain
            isotopes

        Эти поля являются результатом спектрального анализа
        содержимого цистерны и не должны обнуляться каждым
        очередным измерением ПАЕД.

        Последний корректный спектральный результат должен
        сохраняться до:

            - следующего спектрального расчёта;
            - изменения состояния цистерны full/empty;
            - другого явного технологического сброса.
        """

        # ============================================================
        # 1. ПРОВЕРЯЕМ КАРТОЧКУ
        # ============================================================

        if card is None:
            raise ValueError(
                "Cannot build ZB RadDose update: card is None"
            )

        # ============================================================
        # 2. ПРОВЕРЯЕМ ПОЗИЦИЮ ZB
        # ============================================================

        try:
            position = int(
                card.posit_number
            )

        except (TypeError, ValueError) as exc:
            raise ValueError(
                "Cannot build ZB RadDose update: invalid position"
            ) from exc

        if not 1 <= position <= 9:
            raise ValueError(
                (
                    "Cannot build ZB RadDose update: "
                    f"ZB position {position} is outside range 1..9"
                )
            )

        # ============================================================
        # 3. СЕРИЙНЫЙ НОМЕР
        # ============================================================

        sn_text = str(
            serial_number
        ).strip()

        serial_value = (
            int(sn_text)
            if sn_text.isdigit()
            else 0
        )

        # ============================================================
        # 4. ФОРМИРУЕМ ЧАСТИЧНОЕ ОБНОВЛЕНИЕ
        # ============================================================
        #
        # ready_to_drain и isotopes здесь специально отсутствуют.
        # ============================================================

        update =  {
            "number": position,

            "sn": serial_value,

            #"temperature": temperature,

            "paed": paed,

            "high_sensitivity": (
                0 if high_failure else 1
            ),

            "low_sensitivity": (
                0 if low_failure else 1
            ),

            "valid": (
                0 if result_valid else 1
            ),

            "device_connection": 1
        }
        # Температуру передаємо лише після першого успішного вимірювання,
        # інакше в ПЛК піде фіктивне 0.0 °C.
        if temperature_valid:
            update["temperature"] = temperature

        return update



    # def _send_zb_data(self, zb_list):
    #     """
    #     Сохраняет и отправляет обновления ZB в ModBusBridgeService.

    #     ВАЖНО:

    #     Последнее известное состояние каждой позиции ZB сохраняется
    #     локально независимо от того, подключён Bridge или нет.

    #     Благодаря этому после временной потери соединения можно
    #     повторно передать PLC актуальное состояние всех ZB.

    #     Поддерживаются как:

    #         - полные объекты ZB;
    #         - частичные обновления, например:

    #             {
    #                 "number": 3,
    #                 "ready_to_drain": 1
    #             }

    #             {
    #                 "number": 3,
    #                 "device_connection": 0
    #             }

    #     Частичное обновление объединяется с ранее сохранённым
    #     состоянием этой позиции и не уничтожает остальные поля.
    #     """

    #     # ============================================================
    #     # 1. ПРОВЕРЯЕМ ВХОДНЫЕ ДАННЫЕ
    #     # ============================================================

    #     if not isinstance(zb_list, list):
    #         self.ui.textEdit.append(
    #             #"[ZB] Помилка: очікується список даних ZB."
    #             self.tr("ui_sendzb_error_1")
    #         )
    #         return False

    #     if not zb_list:
    #         return True

    #     # ============================================================
    #     # 2. СОЗДАЁМ КЭШ ПРИ ПЕРВОМ ИСПОЛЬЗОВАНИИ
    #     # ============================================================

    #     if not hasattr(self, "_bridge_zb_state"):
    #         self._bridge_zb_state = {}

    #     valid_updates = []

    #     # ============================================================
    #     # 3. ОБНОВЛЯЕМ ЛОКАЛЬНЫЙ СНИМОК ZB
    #     # ============================================================

    #     for update in zb_list:

    #         if not isinstance(update, dict):
    #             self.ui.textEdit.append(
    #                 #"[ZB] Помилка: некоректний об'єкт ZB."
    #                 self.tr("ui_sendzb_error_2")
    #             )
    #             continue

    #         number = update.get("number")

    #         try:
    #             number = int(number)
    #         except (TypeError, ValueError):
    #             self.ui.textEdit.append(
    #                 #"[ZB] Помилка: некоректний номер ZB."
    #                 self.tr("ui_sendzb_error_3")
    #             )
    #             continue

    #         if not 1 <= number <= 9:
    #             self.ui.textEdit.append(
    #                 #f"[ZB] Помилка: номер ZB{number} поза діапазоном 1..9."
    #                 f"{self.tr("ui_sendzb_error_4")} {number} {self.tr("ui_sendzb_error_4_1")}"
    #             )
    #             continue

    #         # --------------------------------------------------------
    #         # Получаем уже известное состояние позиции.
    #         # --------------------------------------------------------

    #         current_state = dict(
    #             self._bridge_zb_state.get(
    #                 number,
    #                 {"number": number}
    #             )
    #         )

    #         # --------------------------------------------------------
    #         # Объединяем частичное обновление с сохранённым состоянием.
    #         # --------------------------------------------------------

    #         current_state.update(update)

    #         current_state["number"] = number

    #         # --------------------------------------------------------
    #         # Сохраняем полный актуальный снимок этой ZB.
    #         # --------------------------------------------------------

    #         self._bridge_zb_state[number] = current_state

    #         # В текущую отправку передаём именно полученное обновление.
    #         valid_updates.append(update)

    #     if not valid_updates:
    #         return

    #     # ============================================================
    #     # 4. ЕСЛИ BRIDGE НЕ ПОДКЛЮЧЁН
    #     # ============================================================
    #     #
    #     # Данные уже сохранены в кэше.
    #     #
    #     # После восстановления соединения они будут автоматически
    #     # повторно отправлены через _resync_bridge_state().
    #     # ============================================================

    #     if not self.is_bridge_connected():
    #         self.ui.textEdit.append(
    #             #"[ZB] Bridge не підключений, дані збережено для ресинхронізації"
    #             self.tr("ui_sendzb_error_5")
    #         )
    #         self._bridge_offline_notified = True
    #         return False

    #     # ============================================================
    #     # 5. ОТПРАВЛЯЕМ ТЕКУЩЕЕ ОБНОВЛЕНИЕ
    #     # ============================================================

    #     try:

    #         if not self.modbus_client.send_zb(
    #             valid_updates
    #         ):

    #             self.ui.textEdit.append(
    #                 #"[ZB] Помилка при відправці даних"
    #                 self.tr("ui_sendzb_error_6")
    #             )
    #             return False

    #     except Exception as e:

    #         self.ui.textEdit.append(
    #             #f"[ZB] Виняток при відправці: {e}"
    #             f"{self.tr("ui_sendzb_error_7")} {e}"
    #         )
    #         return False
        
    #     return True
    
    def _send_zb_data(self, zb_list):
        """
        Зберігає та надсилає оновлення ZB у ModBusBridgeService.

        Останній відомий стан кожної позиції ZB зберігається локально
        (_bridge_zb_state) незалежно від того, чи підключений Bridge.
        Після відновлення з'єднання він повторно передається через
        _resync_bridge_state().

        Підтримуються повні об'єкти ZB і часткові оновлення, наприклад
            {"number": 3, "device_connection": 0}
        Часткове оновлення об'єднується з уже збереженим станом позиції.

        Повертає:
            True  — дані передано в Bridge (або передавати нічого);
            False — дані НЕ передано: помилка вхідних даних, Bridge
                    не підключений або помилка надсилання.
                    Коректні оновлення при цьому вже збережені в кеші.
        """

        # ============================================================
        # 1. ПЕРЕВІРЯЄМО ВХІДНІ ДАНІ
        # ============================================================

        if not isinstance(zb_list, list):
            self.ui.textEdit.append(
                self.tr("ui_sendzb_error_1")
            )
            return False

        if not zb_list:
            return True

        # ============================================================
        # 2. СТВОРЮЄМО КЕШ ПРИ ПЕРШОМУ ВИКОРИСТАННІ
        # ============================================================

        if not hasattr(self, "_bridge_zb_state"):
            self._bridge_zb_state = {}

        valid_updates = []

        # ============================================================
        # 3. ОНОВЛЮЄМО ЛОКАЛЬНИЙ ЗНІМОК ZB
        # ============================================================

        for update in zb_list:

            if not isinstance(update, dict):
                self.ui.textEdit.append(
                    self.tr("ui_sendzb_error_2")
                )
                continue

            try:
                number = int(update.get("number"))
            except (TypeError, ValueError):
                self.ui.textEdit.append(
                    self.tr("ui_sendzb_error_3")
                )
                continue

            if not 1 <= number <= 9:
                self.ui.textEdit.append(
                    f"{self.tr("ui_sendzb_error_4")} {number} {self.tr("ui_sendzb_error_4_1")}"
                )
                continue

            # Об'єднуємо часткове оновлення з уже відомим станом позиції
            current_state = dict(
                self._bridge_zb_state.get(number, {"number": number})
            )
            current_state.update(update)
            current_state["number"] = number

            self._bridge_zb_state[number] = current_state

            # У поточне надсилання передаємо саме отримане оновлення
            valid_update = dict(update)
            valid_update["number"] = number
            valid_updates.append(valid_update)

        if not valid_updates:
            return False

        # ============================================================
        # 4. BRIDGE НЕ ПІДКЛЮЧЕНИЙ
        # ============================================================
        # Дані вже збережено в кеші й буде передано після
        # відновлення з'єднання (_resync_bridge_state()).
        # Повідомлення виводимо один раз до наступного підключення,
        # щоб не засмічувати журнал на кожному колі опитування.
        # ============================================================

        if not self.is_bridge_connected():
            if not getattr(self, "_bridge_offline_notified", False):
                self.ui.textEdit.append(
                    self.tr("ui_sendzb_error_5")
                )
                self._bridge_offline_notified = True
            return False

        # ============================================================
        # 5. НАДСИЛАЄМО ПОТОЧНЕ ОНОВЛЕННЯ
        # ============================================================

        try:
            if not self.modbus_client.send_zb(valid_updates):
                self.ui.textEdit.append(
                    self.tr("ui_sendzb_error_6")
                )
                return False

        except Exception as e:
            self.ui.textEdit.append(
                f"{self.tr("ui_sendzb_error_7")} {e}"
            )
            return False

        return True



    # def _send_cz_data(self, cz_list):
    #     """
    #     Сохраняет и отправляет обновления настенных детекторов CZ
    #     в ModBusBridgeService.

    #     Последнее известное состояние каждой позиции CZ сохраняется
    #     даже при отсутствии соединения с Bridge.

    #     После восстановления соединения сохранённые состояния
    #     автоматически повторно передаются через
    #     _resync_bridge_state().

    #     ВАЖНО:

    #     В системе существуют только:

    #         CZ1
    #         CZ2
    #         CZ3

    #     Поэтому номер CZ обязательно проверяется до помещения
    #     данных в кэш и до отправки в Bridge.

    #     Это предотвращает возможность записи Bridge в Modbus-адреса,
    #     находящиеся за пределами предусмотренной области CZ.
    #     """

    #     # ============================================================
    #     # 1. ПРОВЕРЯЕМ ВХОДНЫЕ ДАННЫЕ
    #     # ============================================================

    #     if not isinstance(cz_list, list):

    #         self.ui.textEdit.append(
    #             #"[CZ] Помилка: очікується список даних CZ."
    #             self.tr("ui_sendcz_error_1")
    #         )

    #         return False

    #     if not cz_list:
    #         return True

    #     # ============================================================
    #     # 2. СОЗДАЁМ КЭШ ПРИ ПЕРВОМ ИСПОЛЬЗОВАНИИ
    #     # ============================================================

    #     if not hasattr(
    #         self,
    #         "_bridge_cz_state"
    #     ):

    #         self._bridge_cz_state = {}

    #     valid_updates = []

    #     # ============================================================
    #     # 3. ПРОВЕРЯЕМ И СОХРАНЯЕМ КАЖДОЕ ОБНОВЛЕНИЕ
    #     # ============================================================

    #     for update in cz_list:

    #         # --------------------------------------------------------
    #         # Каждый элемент CZ должен быть JSON-совместимым словарём.
    #         # --------------------------------------------------------

    #         if not isinstance(
    #             update,
    #             dict
    #         ):

    #             self.ui.textEdit.append(
    #                 #"[CZ] Помилка: некоректний об'єкт CZ."
    #                 self.tr("ui_sendcz_error_2")
    #             )

    #             continue

    #         # --------------------------------------------------------
    #         # Номер CZ является обязательным.
    #         # --------------------------------------------------------

    #         number = update.get(
    #             "number"
    #         )

    #         try:

    #             number = int(
    #                 number
    #             )

    #         except (TypeError, ValueError):

    #             self.ui.textEdit.append(
    #                 #"[CZ] Помилка: некоректний номер CZ."
    #                 self.tr("ui_sendcz_error_3")
    #             )

    #             continue

    #         # ========================================================
    #         # 4. СТРОГАЯ ПРОВЕРКА CZ1-CZ3
    #         # ========================================================
    #         #
    #         # В Bridge адрес вычисляется относительно номера CZ.
    #         #
    #         # Поэтому нельзя пропускать CZ0, CZ4 и любые другие
    #         # значения за пределами физически предусмотренных
    #         # CZ1-CZ3.
    #         # ========================================================

    #         if not 1 <= number <= 3:

    #             self.ui.textEdit.append(
    #                 (
    #                     # "[CZ] Помилка: "
    #                     # f"номер CZ{number} "
    #                     # "поза допустимим діапазоном 1..3."
    #                     f"{self.tr("ui_sendcz_error_4")}{number} {self.tr("ui_sendcz_error_4_1")}"
    #                 )
    #             )

    #             continue

    #         # ========================================================
    #         # 5. ПОЛУЧАЕМ ПРЕДЫДУЩЕЕ СОСТОЯНИЕ CZ
    #         # ========================================================

    #         current_state = dict(
    #             self._bridge_cz_state.get(
    #                 number,
    #                 {
    #                     "number": number
    #                 }
    #             )
    #         )

    #         # ========================================================
    #         # 6. ОБЪЕДИНЯЕМ ЧАСТИЧНОЕ ОБНОВЛЕНИЕ
    #         # ========================================================
    #         #
    #         # Например:
    #         #
    #         #     {"number": 1, "device_connection": 0}
    #         #
    #         # изменит только состояние связи и не уничтожит
    #         # сохранённые SN, PAED и температуру.
    #         # ========================================================

    #         current_state.update(
    #             update
    #         )

    #         # Номер позиции всегда берём уже после нашей проверки.
    #         current_state["number"] = number

    #         # ========================================================
    #         # 7. СОХРАНЯЕМ АКТУАЛЬНЫЙ СНИМОК CZ
    #         # ========================================================

    #         self._bridge_cz_state[
    #             number
    #         ] = current_state

    #         # В обычной текущей отправке передаём только реально
    #         # полученное обновление.
    #         valid_update = dict(
    #             update
    #         )

    #         valid_update["number"] = number

    #         valid_updates.append(
    #             valid_update
    #         )

    #     # ============================================================
    #     # 8. ПОСЛЕ ПРОВЕРКИ НЕ ОСТАЛОСЬ ДАННЫХ
    #     # ============================================================

    #     if not valid_updates:
    #         return

    #     # ============================================================
    #     # 9. BRIDGE ВРЕМЕННО ОТКЛЮЧЁН
    #     # ============================================================
    #     #
    #     # Ничего не теряем.
    #     #
    #     # Кэш уже обновлён.
    #     #
    #     # После восстановления соединения:
    #     #
    #     #     on_bridge_connected()
    #     #             ↓
    #     #     _resync_bridge_state()
    #     #
    #     # повторно отправит последнее состояние CZ.
    #     # ============================================================

    #     if not self.is_bridge_connected():
    #         if not getattr(self, "_bridge_offline_notified", False):
    #             self.ui.textEdit.append(
    #                 (
    #                     # "[CZ] Bridge не підключений, "
    #                     # "дані збережено для ресинхронізації"
    #                     self.tr("ui_sendcz_error_5")
    #                 )
    #             )
    #             self._bridge_offline_notified = True

    #         return False

    #     # ============================================================
    #     # 10. ОТПРАВЛЯЕМ В BRIDGE
    #     # ============================================================

    #     try:

    #         if not self.modbus_client.send_cz(
    #             valid_updates
    #         ):

    #             self.ui.textEdit.append(
    #                 #"[CZ] Помилка при відправці даних"
    #                 self.tr("ui_sendcz_error_6")
    #             )
    #             return False

    #     except Exception as e:

    #         self.ui.textEdit.append(
    #             (
    #                 # "[CZ] Виняток при відправці: "
    #                 # f"{e}"
    #                 f"{self.tr("ui_sendcz_error_7")} {e}"
    #             )
    #         )
    #         return False
    #     return True
    
    def _send_cz_data(self, cz_list):
        """
        Зберігає та надсилає оновлення настінних детекторів CZ
        у ModBusBridgeService.

        Останній відомий стан кожної позиції CZ зберігається локально
        (_bridge_cz_state) навіть без з'єднання з Bridge і після
        відновлення передається через _resync_bridge_state().

        Допустимі лише CZ1–CZ3: Bridge обчислює адреси регістрів від
        номера CZ, тож номер перевіряється до запису в кеш і надсилання.

        Повертає:
            True  — дані передано в Bridge (або передавати нічого);
            False — дані НЕ передано (див. _send_zb_data()).
        """

        # ============================================================
        # 1. ПЕРЕВІРЯЄМО ВХІДНІ ДАНІ
        # ============================================================

        if not isinstance(cz_list, list):
            self.ui.textEdit.append(
                self.tr("ui_sendcz_error_1")
            )
            return False

        if not cz_list:
            return True

        # ============================================================
        # 2. СТВОРЮЄМО КЕШ ПРИ ПЕРШОМУ ВИКОРИСТАННІ
        # ============================================================

        if not hasattr(self, "_bridge_cz_state"):
            self._bridge_cz_state = {}

        valid_updates = []

        # ============================================================
        # 3. ПЕРЕВІРЯЄМО Й ЗБЕРІГАЄМО КОЖНЕ ОНОВЛЕННЯ
        # ============================================================

        for update in cz_list:

            if not isinstance(update, dict):
                self.ui.textEdit.append(
                    self.tr("ui_sendcz_error_2")
                )
                continue

            try:
                number = int(update.get("number"))
            except (TypeError, ValueError):
                self.ui.textEdit.append(
                    self.tr("ui_sendcz_error_3")
                )
                continue

            # Строго CZ1–CZ3: інакше Bridge писав би поза областю CZ
            if not 1 <= number <= 3:
                self.ui.textEdit.append(
                    f"{self.tr("ui_sendcz_error_4")}{number} {self.tr("ui_sendcz_error_4_1")}"
                )
                continue

            # Об'єднуємо часткове оновлення з уже відомим станом позиції
            # (наприклад, {"number": 1, "device_connection": 0} не стирає SN, ПАЕД, температуру)
            current_state = dict(
                self._bridge_cz_state.get(number, {"number": number})
            )
            current_state.update(update)
            current_state["number"] = number

            self._bridge_cz_state[number] = current_state

            valid_update = dict(update)
            valid_update["number"] = number
            valid_updates.append(valid_update)

        if not valid_updates:
            return False

        # ============================================================
        # 4. BRIDGE НЕ ПІДКЛЮЧЕНИЙ
        # ============================================================

        if not self.is_bridge_connected():
            if not getattr(self, "_bridge_offline_notified", False):
                self.ui.textEdit.append(
                    self.tr("ui_sendcz_error_5")
                )
                self._bridge_offline_notified = True
            return False

        # ============================================================
        # 5. НАДСИЛАЄМО В BRIDGE
        # ============================================================

        try:
            if not self.modbus_client.send_cz(valid_updates):
                self.ui.textEdit.append(
                    self.tr("ui_sendcz_error_6")
                )
                return False

        except Exception as e:
            self.ui.textEdit.append(
                f"{self.tr("ui_sendcz_error_7")} {e}"
            )
            return False

        return True





    def _resync_bridge_state(self):
        """
        Повторно отправляет в ModBusBridgeService последнее известное
        состояние всех ZB и CZ.

        Метод вызывается после восстановления соединения:

            Python -> Bridge

        Цель:

            PLC не должен оставаться со старыми значениями только потому,
            что часть измерений произошла в момент отсутствия Bridge.

        ВАЖНО:

        Отправляются именно сохранённые последние состояния каждой
        позиции, а не искусственно сформированные нулевые значения.
        """

        # ============================================================
        # 1. УБЕЖДАЕМСЯ, ЧТО BRIDGE ДЕЙСТВИТЕЛЬНО ПОДКЛЮЧЁН
        # ============================================================

        if not self.is_bridge_connected():
            return

        # ============================================================
        # 2. СОБИРАЕМ ПОЛНЫЙ СНИМОК ZB
        # ============================================================

        zb_state = getattr(
            self,
            "_bridge_zb_state",
            {}
        )

        zb_snapshot = []

        for number in sorted(zb_state.keys()):

            state = zb_state.get(number)

            if isinstance(state, dict):
                zb_snapshot.append(
                    dict(state)
                )

        # ============================================================
        # 3. СОБИРАЕМ ПОЛНЫЙ СНИМОК CZ
        # ============================================================

        cz_state = getattr(
            self,
            "_bridge_cz_state",
            {}
        )

        cz_snapshot = []

        for number in sorted(cz_state.keys()):

            state = cz_state.get(number)

            if isinstance(state, dict):
                cz_snapshot.append(
                    dict(state)
                )

        # ============================================================
        # 4. ОТПРАВЛЯЕМ ZB
        # ============================================================

        if zb_snapshot:

            try:

                if self.modbus_client.send_zb(
                    zb_snapshot
                ):

                    self.ui.textEdit.append(
                        (
                            # "[Bridge] Ресинхронізація ZB завершена: "
                            # f"{len(zb_snapshot)} позицій."
                            f" {self.tr("bridge_resync_zb_complete")} {len(zb_snapshot)} {self.tr("bridge_resync_position")}."
                        )
                    )

                else:

                    self.ui.textEdit.append(
                        #"[Bridge] Помилка ресинхронізації ZB."
                        self.tr("bridge_resync_zb_error")
                    )

            except Exception as e:

                self.ui.textEdit.append(
                    (
                        #"[Bridge] Виняток при ресинхронізації ZB: "
                        f"{self.tr("bridge_resync_zb_exception")}"
                        f"{e}"
                    )
                )

        # ============================================================
        # 5. ОТПРАВЛЯЕМ CZ
        # ============================================================

        if cz_snapshot:

            try:

                if self.modbus_client.send_cz(
                    cz_snapshot
                ):

                    self.ui.textEdit.append(
                        (
                            # "[Bridge] Ресинхронізація CZ завершена: "
                            # f"{len(cz_snapshot)} позицій."
                            f" {self.tr("bridge_resync_cz_complete")} {len(cz_snapshot)} {self.tr("bridge_resync_position")}."
                        )
                    )

                else:

                    self.ui.textEdit.append(
                        #"[Bridge] Помилка ресинхронізації CZ."
                        self.tr("bridge_resync_cz_error")
                    )

            except Exception as e:

                self.ui.textEdit.append(
                    (
                        #"[Bridge] Виняток при ресинхронізації CZ: "
                        f"{self.tr("bridge_resync_cz_exception")}"
                        f"{e}"
                    )
                )



    def _calculate_ready_to_drain(
        self,
        posit_number,
        activity_upper_dict,
        concentration_upper_dict
    ):
        """
        Розрахунок готовності цистерни до зливу відповідно до
        прийнятої для проєкту інтерпретації вимог Закону / постанови 1320.

        ================================================================
        ПРИЙНЯТІ ПРАВИЛА
        ================================================================

        1. Для концентрації приймаємо:

                1 кг рідини == 1 літр

        Тому результати програми:

                Бк/л

        переводимо у нормативні:

                кБк/кг

        за формулою:

                C_kBq_kg = C_Bq_l / 1000

        2. Для перестраховки при ready_to_drain використовуємо
        НЕ центральні значення, а ВЕРХНІ статистичні межі:

                activity_upper
                conc_upper

        3. Якщо верхня статистична межа вийшла від'ємною,
        її нормативний внесок приймаємо рівним нулю:

                max(value, 0)

        4. Для суміші ізотопів обчислюємо:

                activity_ratio_sum =
                    Σ(A_upper_i / A0_i)

                concentration_ratio_sum =
                    Σ(C_upper_i / C0_i)

        5. Злив дозволяється тільки якщо ОБИДВІ умови виконані:

                concentration_ratio_sum <= 1

                activity_ratio_sum <= 1000

        6. Якщо хоча б одного необхідного результату немає,
        він має неправильний тип, NaN або inf:

                ready_to_drain = 0

        Тобто будь-яка невизначеність трактується безпечно.
        """

        # ============================================================
        # 1. ПЕРЕВІРКА ВХІДНИХ СЛОВНИКІВ
        # ============================================================

        if not isinstance(activity_upper_dict, dict):
            return 0

        if not isinstance(concentration_upper_dict, dict):
            return 0

        # ============================================================
        # 2. ВИЗНАЧАЄМО ГРУПУ ЦИСТЕРНИ
        # ============================================================

        group = self.cistern_groups.get(
            posit_number
        )

        if group not in (
            "A",
            "B",
            "reserve"
        ):
            return 0

        # ============================================================
        # 3. НОРМАТИВНІ ЗНАЧЕННЯ
        # ============================================================
        #
        # activity_limit:
        #     Бк
        #
        # concentration_limit:
        #     кБк/кг
        #
        # Для концентрації програма передає Бк/л,
        # тому перед порівнянням виконується / 1000.
        #
        # I-133:
        #     10 кБк/кг,
        # а НЕ 100 кБк/кг.

        limits = {
            "18F": {
                "activity": 1_000_000.0,
                "concentration": 10.0
            },

            "99mTc": {
                "activity": 10_000_000.0,
                "concentration": 100.0
            },

            "131I": {
                "activity": 1_000_000.0,
                "concentration": 10.0
            },

            "177Lu": {
                "activity": 10_000_000.0,
                "concentration": 1000.0
            },

            "90Y": {
                "activity": 100_000.0,
                "concentration": 1000.0
            }
        }

        # ============================================================
        # 4. ЯКІ ІЗОТОПИ ПОВИННІ БУТИ ДЛЯ КОЖНОЇ ГРУПИ
        # ============================================================

        if group == "A":

            required_isotopes = (
                "18F",
                "99mTc"
            )

        elif group == "B":

            required_isotopes = (
                "131I",
                "177Lu",
                "90Y"
            )

        else:

            # ZB3 — одна суміш усіх п'яти ізотопів.
            #
            # Не ділимо її штучно на групу A + групу B.
            required_isotopes = (
                "18F",
                "99mTc",
                "131I",
                "177Lu",
                "90Y"
            )

        # ============================================================
        # 5. РОЗРАХОВУЄМО НОРМОВАНІ СУМИ
        # ============================================================

        activity_ratio_sum = 0.0
        concentration_ratio_sum = 0.0

        for isotope in required_isotopes:

            # --------------------------------------------------------
            # Відсутність хоча б одного обов'язкового результату
            # означає, що рішення про злив приймати не можна.
            # --------------------------------------------------------

            if isotope not in activity_upper_dict:
                return 0

            if isotope not in concentration_upper_dict:
                return 0

            try:
                activity_upper = float(
                    activity_upper_dict[isotope]
                )

                concentration_upper_bq_l = float(
                    concentration_upper_dict[isotope]
                )

            except (TypeError, ValueError):
                return 0

            # --------------------------------------------------------
            # NaN / inf категорично не допускаємо.
            # --------------------------------------------------------

            if not math.isfinite(activity_upper):
                return 0

            if not math.isfinite(
                concentration_upper_bq_l
            ):
                return 0

            # --------------------------------------------------------
            # За погодженим правилом негативний статистичний
            # результат не повинен компенсувати позитивний внесок
            # іншого ізотопу.
            #
            # Тому:
            #
            #     negative -> 0
            # --------------------------------------------------------

            activity_upper = max(
                activity_upper,
                0.0
            )

            concentration_upper_bq_l = max(
                concentration_upper_bq_l,
                0.0
            )

            # --------------------------------------------------------
            # Переведення:
            #
            #     Бк/л -> кБк/кг
            #
            # при прийнятому:
            #
            #     1 кг == 1 л
            # --------------------------------------------------------

            concentration_upper_kbq_kg = (
                concentration_upper_bq_l
                / 1000.0
            )

            isotope_limits = limits[
                isotope
            ]

            activity_limit = float(
                isotope_limits["activity"]
            )

            concentration_limit = float(
                isotope_limits["concentration"]
            )

            # Додатковий захист від помилки констант.
            if (
                activity_limit <= 0.0
                or
                concentration_limit <= 0.0
            ):
                return 0

            activity_ratio_sum += (
                activity_upper
                / activity_limit
            )

            concentration_ratio_sum += (
                concentration_upper_kbq_kg
                / concentration_limit
            )

        # ============================================================
        # 6. ФІНАЛЬНА ПЕРЕВІРКА
        # ============================================================

        if (
            not math.isfinite(activity_ratio_sum)
            or
            not math.isfinite(
                concentration_ratio_sum
            )
        ):
            return 0

        # ============================================================
        # 7. READY_TO_DRAIN
        # ============================================================
        #
        # Для дозволу зливу обидві умови повинні
        # виконуватися одночасно.
        #
        # Межові значення допускаємо:
        #
        #     concentration_ratio_sum == 1
        #     activity_ratio_sum == 1000
        #
        # оскільки нормативне перевищення починається
        # саме ПОНАД відповідною межею.

        if (
            concentration_ratio_sum <= 1.0
            and
            activity_ratio_sum <= 1000.0 #1000.0 or 1.0
        ):
            return 1

        return 0


    def _send_ready_to_drain_update(self, posit_number, ready_to_drain):
        """
        Відправляє оновлення статусу ready_to_drain для цистерни в Bridge.
        """
        if not self.is_bridge_connected():
            return
        
        zb_object = {
            "number": posit_number,
            "ready_to_drain": ready_to_drain
        }
        
        try:
            if not self.modbus_client.send_zb([zb_object]):
                self.ui.textEdit.append(f"[ZB] Помилка при відправці ready_to_drain для ZB{posit_number}")
        except Exception as e:
            self.ui.textEdit.append(f"[ZB] Виняток при відправці ready_to_drain: {e}")


    def _send_replacement_to_bridge(self, zb_number: int, new_sn: int):
        """
        Отправляет информацию о замене прибора в Bridge.
        
        Вход:
            zb_number - номер цистерны (1..9)
            new_sn - новый серийный номер прибора
        """
        if not self.is_bridge_connected():
            self.ui.textEdit.append(
                # f"[REPLACEMENT] Bridge не подключен, "
                # f"данные о замене ZB{zb_number}->{new_sn} не отправлены"
                f"{self.tr("bridge_replacement_disconnected")}{zb_number}->{new_sn} {self.tr("bridge_replacement_not_sent")}"
            )
            return
        
        try:
            success = self.modbus_client.send_replacement(zb_number, new_sn)
            if not success:
                self.ui.textEdit.append(
                    # f"[REPLACEMENT] Ошибка при отправке замены ZB{zb_number}->{new_sn}"
                    f"{self.tr("bridge_replacement_error")} {zb_number}->{new_sn}"
                )
        except Exception as e:
            self.ui.textEdit.append(
                # f"[REPLACEMENT] Исключение при отправке замены ZB{zb_number}->{new_sn}: {e}"
                f"{self.tr("bridge_replacement_exception")}{zb_number}->{new_sn}: {e}"
            )

    
  
def main():
    """
    Точка входу в програму.

    Перед запуском програми встановлюємо робочу директорію
    в каталог, де знаходиться app.py.

    Це необхідно, щоб усі відносні шляхи програми:
        _UI/
        config/
        calibration/
        data/
        ModBusBridgeService_Runtime/
    працювали однаково незалежно від того, звідки була
    запущена програма: IDE, ярлик Windows, автозапуск тощо.

    Після цього перевіряємо пароль і запускаємо основне вікно.
    """

    # ============================================================
    # 1. ВСТАНОВЛЮЄМО РОБОЧУ ДИРЕКТОРІЮ ПРОГРАМИ
    # ============================================================

    # Отримуємо абсолютний шлях до каталогу,
    # в якому знаходиться поточний файл app.py.
    #application_dir = os.path.dirname(os.path.abspath(__file__))
    application_dir = get_app_dir()
    os.chdir(application_dir)

    # Робимо цей каталог поточною робочою директорією.
    #
    # Після цього всі відносні шляхи, наприклад:
    #   config/config.txt
    #   data/clinic.db
    #   calibration/background.txt
    #   _UI/main_window_form.ui
    #
    # будуть шукатися саме відносно каталогу програми.
    os.chdir(application_dir)

    # ============================================================
    # 2. СТВОРЮЄМО QT APPLICATION
    # ============================================================

    app = QApplication(sys.argv)

    icon_path = os.path.join(get_app_dir(), "_UI", "icons", "app.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    # ============================================================
    # 3. АВТОРИЗАЦІЯ
    # ============================================================

    password_dialog = PasswordDialog()

    # exec() повертає:
    #   QDialog.Accepted
    # або
    #   QDialog.Rejected
    result = password_dialog.exec()

    # Якщо користувач натиснув Cancel —
    # завершуємо програму штатно.
    if result != QDialog.Accepted:
        sys.exit(0)

    # ============================================================
    # 4. СТВОРЮЄМО ГОЛОВНЕ ВІКНО
    # ============================================================

    window = App()
    
    
    # Перед повним завершенням QApplication викликаємо cleanup(),
    # щоб коректно зупинити потоки, таймери, Bridge і БД.
    app.aboutToQuit.connect(window.cleanup)

    # ============================================================
    # 5. ЗАПУСКАЄМО ГОЛОВНИЙ ЦИКЛ QT
    # ============================================================

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

import os
import csv
from datetime import datetime

from PySide6.QtWidgets import QMainWindow, QFileDialog, QMessageBox, QHeaderView
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile, QDateTime, Qt, QLocale
from PySide6.QtGui import QStandardItemModel, QStandardItem

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from plot_tools import PlotInteractor, make_toolbar
import sys
from database.db_manager import DatabaseManager
import json

from translations import TRANSLATIONS

class DBViewWindow(QMainWindow):
    def __init__(self, db_manager: DatabaseManager, parent=None, language="uk"):
        super().__init__(parent)
        
        self.db_manager = db_manager
        self.language = language
        self.current_tab = "paed"  # paed, activity, events
        
        # Загружаем UI
        loader = QUiLoader()
        ui_file = QFile("_UI/db_view.ui")
        ui_file.open(QFile.ReadOnly)
        self.ui = loader.load(ui_file)
        ui_file.close()
        
        if self.ui is None:
            raise RuntimeError("Не удалось загрузить UI/db_view.ui")
        
        self.setCentralWidget(self.ui.centralWidget())
        self.setWindowTitle("База даних - перегляд даних")
        self.resize(1200, 800)

        self.ui.combo_location_type_paed.setItemData(0, "all")
        self.ui.combo_location_type_paed.setItemData(1, "cistern")
        self.ui.combo_location_type_paed.setItemData(2, "room")
        self.ui.combo_group_paed.setItemData(0, "all")
        self.ui.combo_group_paed.setItemData(1, "A")
        self.ui.combo_group_paed.setItemData(2, "B")
        self.ui.combo_group_paed.setItemData(3, "reserve")
        self.ui.combo_group_activity.setItemData(0, "all")
        self.ui.combo_group_activity.setItemData(1, "A")
        self.ui.combo_group_activity.setItemData(2, "B")
        self.ui.combo_group_activity.setItemData(3, "reserve")
        self.ui.combo_event_type.setItemData(0, "all")

        self.ui.combo_activity_metric.addItem(self.tr("table_concentration"),"concentration")
        self.ui.combo_activity_metric.addItem(self.tr("table_activity"), "activity")

        self.update_language()
        
        # Инициализация графиков
        self.init_plots()
        
        # Подключаем сигналы
        self.setup_connections()
        
        # Загружаем списки приборов
        self.load_devices_lists()
        
        # Устанавливаем начальные даты (последние 7 дней)
        self.set_default_dates()

    def tr(self, key):
        language_text = TRANSLATIONS.get(self.language, {})
        return language_text.get(
            key,
            TRANSLATIONS["uk"].get(key, key)
        )

    def update_language(self, language=None):
        if language is not None:
            self.language = language

        self.setWindowTitle(self.tr("db_title"))
        self.ui.tabWidget.setTabText(0, self.tr("db_tab_paed"))
        self.ui.tabWidget.setTabText(1, self.tr("db_tab_activity"))
        self.ui.tabWidget.setTabText(2, self.tr("db_tab_events"))

        self.ui.groupBox_filters_paed.setTitle(self.tr("db_filters"))
        self.ui.groupBox_filters_activity.setTitle(self.tr("db_filters"))
        self.ui.groupBox_filters_events.setTitle(self.tr("db_filters"))

        self.ui.label_date_from_paed.setText(self.tr("db_date_from"))
        self.ui.label_date_from_activity.setText(self.tr("db_date_from"))
        self.ui.label_date_from_events.setText(self.tr("db_date_from"))

        self.ui.label_date_to_paed.setText(self.tr("db_date_to"))
        self.ui.label_date_to_activity.setText(self.tr("db_date_to"))
        self.ui.label_date_to_events.setText(self.tr("db_date_to"))

        self.ui.btn_all_period_paed.setText(self.tr("db_all_period"))
        self.ui.btn_all_period_activity.setText(self.tr("db_all_period"))
        self.ui.btn_all_period_events.setText(self.tr("db_all_period"))

        self.ui.activityGraphLabel.setText(self.tr("db_choose_graph"))
        self.ui.activity_log_checkbox.setText(self.tr("log_scale"))
        self.ui.paed_log_checkbox.setText(self.tr("log_scale"))

        self.ui.btn_apply_paed.setText(self.tr("db_show"))
        self.ui.btn_apply_activity.setText(self.tr("db_show"))
        self.ui.btn_apply_events.setText(self.tr("db_show"))

        self.ui.label_location_type_paed.setText(self.tr("location_type_paed"))
        self.ui.label_device_paed.setText(self.tr("device_paed"))
        self.ui.label_device_activity.setText(self.tr("device_activity_cistern"))
        self.ui.label_group_paed.setText(self.tr("group_paed"))
        self.ui.label_group_activity.setText(self.tr("group_paed"))

        self.ui.btn_export_csv_paed.setText(self.tr("save_csv"))
        self.ui.btn_export_csv_activity.setText(self.tr("save_csv"))
        self.ui.btn_export_csv_events.setText(self.tr("save_csv"))

        self.ui.btn_export_png_paed.setText(self.tr("save_png"))
        self.ui.btn_export_png_activity.setText(self.tr("save_png"))

        self.ui.label_event_type.setText(self.tr("event_type"))
        self.ui.label_device_events.setText(self.tr("device_paed"))
        self.ui.btn_reset_filters_paed.setText(self.tr("reset_filters"))
        self.ui.btn_reset_filters_activity.setText(self.tr("reset_filters"))
        self.ui.btn_reset_filters_events.setText(self.tr("reset_filters"))

        self.ui.combo_location_type_paed.setItemText(0, self.tr("db_all"))
        self.ui.combo_location_type_paed.setItemText(1, self.tr("cistern"))
        self.ui.combo_location_type_paed.setItemText(2, self.tr("room"))

        self.ui.combo_group_paed.setItemText(0, self.tr("db_all"))
        self.ui.combo_group_paed.setItemText(1, self.tr("group_A"))
        self.ui.combo_group_paed.setItemText(2, self.tr("group_B"))
        self.ui.combo_group_paed.setItemText(3, self.tr("group_R"))
        self.ui.combo_group_activity.setItemText(0, self.tr("db_all"))
        self.ui.combo_group_activity.setItemText(1, self.tr("group_A"))
        self.ui.combo_group_activity.setItemText(2, self.tr("group_B"))
        self.ui.combo_group_activity.setItemText(3, self.tr("group_R"))

        self.ui.combo_event_type.setItemText(0, self.tr("db_all"))

        locale_name = {
            "uk": "uk_UA",
            "en": "en_GB",
            "pl": "pl_PL",
        }.get(self.language, "uk_UA")

        locale = QLocale(locale_name)

        for name in (
            "dateFrom_paed", "dateTo_paed",
            "dateFrom_activity", "dateTo_activity",
            "dateFrom_events", "dateTo_events",
        ):
            editor = getattr(self.ui, name)
            editor.setLocale(locale)
            editor.calendarWidget().setLocale(locale)

    def init_plots(self):
        """Инициализирует виджеты графиков для вкладок ПАЕД и Активность"""
        # Вкладка ПАЕД
        self.figure_paed = Figure(figsize=(8, 4))
        self.canvas_paed = FigureCanvas(self.figure_paed)
        self.ax_paed = self.figure_paed.add_subplot(111)
        
        # Заменяем placeholder на реальный график
        plot_container = self.ui.frame_plot_paed
        if plot_container:
            # Очищаем контейнер
            for child in plot_container.children():
                if isinstance(child, FigureCanvas):
                    child.deleteLater()
            # Добавляем canvas
            layout = plot_container.layout()
            if layout:
                layout.addWidget(self.canvas_paed)
                # self.toolbar_paed = make_toolbar(self.canvas_paed, plot_container)
                # layout.insertWidget(0, self.toolbar_paed)
        self.paed_interactor = PlotInteractor(
            self.canvas_paed, self.ax_paed,
            toolbar=None, keep_view_on_replot=False,
        )
        
        # Вкладка Активность
        self.figure_activity = Figure(figsize=(8, 4))
        self.canvas_activity = FigureCanvas(self.figure_activity)
        self.ax_activity = self.figure_activity.add_subplot(111)
        
        plot_container_activity = self.ui.frame_plot_activity
        if plot_container_activity:
            for child in plot_container_activity.children():
                if isinstance(child, FigureCanvas):
                    child.deleteLater()
            layout = plot_container_activity.layout()
            if layout:
                layout.addWidget(self.canvas_activity)
                # self.toolbar_paed = make_toolbar(self.canvas_activity, plot_container)
                # layout.insertWidget(0, self.toolbar_paed)
        self.activity_interactor = PlotInteractor(
            self.canvas_activity, self.ax_activity,
            toolbar=None, keep_view_on_replot=False,
        )

    @staticmethod
    def _excel_separators():
        """
        Десятковий знак і роздільник списку з регіональних налаштувань
        Windows — саме їх Excel використовує при відкритті CSV.
        """
        decimal_point = QLocale.system().decimalPoint()
        list_sep = None

        if sys.platform == "win32":
            try:
                import winreg
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    r"Control Panel\International",
                ) as key:
                    list_sep = winreg.QueryValueEx(key, "sList")[0]
                    decimal_point = winreg.QueryValueEx(key, "sDecimal")[0]
            except OSError:
                pass

        if not list_sep or len(list_sep) != 1:
            list_sep = ";" if decimal_point == "," else ","

        return decimal_point, list_sep
    
    def setup_connections(self):
        # Вкладка ПАЕД
        self.ui.btn_apply_paed.clicked.connect(lambda: self.load_paed_data())
        self.ui.btn_reset_filters_paed.clicked.connect(lambda: self.reset_filters("paed"))
        self.ui.btn_all_period_paed.clicked.connect(lambda: self.set_all_period("paed"))
        self.ui.btn_export_csv_paed.clicked.connect(lambda: self.export_csv("paed"))
        self.ui.btn_export_png_paed.clicked.connect(lambda: self.export_png("paed"))
        self.ui.combo_location_type_paed.currentIndexChanged.connect(self.on_location_type_changed)
        self.ui.activity_log_checkbox.toggled.connect(lambda _checked: self.load_activity_data() )
        self.ui.paed_log_checkbox.toggled.connect(lambda _checked: self.load_paed_data() )
        
        # Вкладка Активность
        self.ui.btn_apply_activity.clicked.connect(lambda: self.load_activity_data())
        self.ui.btn_reset_filters_activity.clicked.connect(lambda: self.reset_filters("activity"))
        self.ui.btn_all_period_activity.clicked.connect(lambda: self.set_all_period("activity"))
        self.ui.btn_export_csv_activity.clicked.connect(lambda: self.export_csv("activity"))
        self.ui.btn_export_png_activity.clicked.connect(lambda: self.export_png("activity"))
        
        # Вкладка Системные события
        self.ui.btn_apply_events.clicked.connect(lambda: self.load_events_data())
        self.ui.btn_reset_filters_events.clicked.connect(lambda: self.reset_filters("events"))
        self.ui.btn_all_period_events.clicked.connect(lambda: self.set_all_period("events"))
        self.ui.btn_export_csv_events.clicked.connect(lambda: self.export_csv("events"))
        
        # Переключение вкладок
        self.ui.tabWidget.currentChanged.connect(self.on_tab_changed)
    
    def on_tab_changed(self, index):
        """При переключении вкладки загружаем данные"""
        if index == 0:
            self.current_tab = "paed"
            self.load_paed_data()
        elif index == 1:
            self.current_tab = "activity"
            self.load_activity_data()
        elif index == 2:
            self.current_tab = "events"
            self.load_events_data()

    
    def load_devices_lists(self):
        """
        Загружает в окно просмотра БД список всех приборов,
        включая ранее заменённые.

        Это необходимо для просмотра полной истории измерений
        за весь срок хранения БД.
        """

        # ------------------------------------------------------------
        # 1. ПОЛУЧАЕМ ВСЕ ПРИБОРЫ
        # ------------------------------------------------------------

        devices = self.db_manager.get_all_devices_for_history()

        cisterns = [
            d for d in devices
            if d["location_type"] == "cistern"
        ]

        rooms = [
            d for d in devices
            if d["location_type"] == "room"
        ]

        # ------------------------------------------------------------
        # 2. СОХРАНЯЕМ СЛОВАРЬ ПРИБОРОВ
        # ------------------------------------------------------------

        self.devices_dict = {}

        for device in cisterns + rooms:
            self.devices_dict[device["serial_number"]] = device

        # ------------------------------------------------------------
        # 3. ВКЛАДКА ПАЕД
        # ------------------------------------------------------------
        #
        # Сам список приборов будет формироваться методом
        # on_location_type_changed().
        # ------------------------------------------------------------

        self.ui.combo_device_paed.clear()
        self.ui.combo_device_paed.addItem(
            self.tr("choose_device")
        )

        # ------------------------------------------------------------
        # 4. ВКЛАДКА АКТИВНОСТИ
        # ------------------------------------------------------------
        #
        # Активность относится только к детекторам цистерн.
        # ------------------------------------------------------------

        self.ui.combo_device_activity.clear()
        self.ui.combo_device_activity.addItem(
            self.tr("choose_cistern")
        )

        for device in cisterns:

            active_text = (
                ""
                if device["is_active"]
                #else " [замінений]"
                else self.tr("db_device_replaced")
            )

            self.ui.combo_device_activity.addItem(
                (
                    f"{self.tr("cistern")} №{device['position_number']} "
                    f"(SN: {device['serial_number']})"
                    f"{active_text}"
                ),
                device["serial_number"]
            )

        # ------------------------------------------------------------
        # 5. ВКЛАДКА СИСТЕМНЫХ СОБЫТИЙ
        # ------------------------------------------------------------

        self.ui.combo_device_events.clear()
        self.ui.combo_device_events.addItem(
            self.tr("devices_all")
        )

        for device in cisterns + rooms:

            active_text = (
                ""
                if device["is_active"]
                #else " [замінений]"
                else self.tr("db_device_replaced")
            )

            location_name = (
                self.tr("barrel_name")
                if device["location_type"] == "cistern"
                else self.tr("room")
            )

            self.ui.combo_device_events.addItem(
                (
                    f"{location_name} "
                    f"№{device['position_number']} "
                    f"(SN: {device['serial_number']})"
                    f"{active_text}"
                ),
                device["serial_number"]
            )



    def on_location_type_changed(self, index):
        """
        Обновляет список приборов при изменении типа расположения.

        При выборе "Всі" показываются все приборы.
        """

        self.ui.combo_device_paed.clear()
        self.ui.combo_device_paed.addItem(
            self.tr("choose_device")
        )

        location_type = (
            self.ui.combo_location_type_paed.currentData()
        )

        devices = (
            self.db_manager.get_all_devices_for_history()
        )

        # ------------------------------------------------------------
        # 1. ФИЛЬТР ПО ТИПУ РАСПОЛОЖЕНИЯ
        # ------------------------------------------------------------

        if location_type == "cistern":

            filtered = [
                d for d in devices
                if d["location_type"] == "cistern"
            ]

            # Группа имеет смысл только для цистерн.
            self.ui.combo_group_paed.setEnabled(True)

        elif location_type == "room":

            filtered = [
                d for d in devices
                if d["location_type"] == "room"
            ]

            # Для комнатных детекторов группы A/B/reserve
            # не используются.
            self.ui.combo_group_paed.setCurrentIndex(0)
            self.ui.combo_group_paed.setEnabled(False)

        else:
            # Выбрано "Всі".
            filtered = devices

            # При отображении одновременно цистерн и комнат
            # фильтр группы не применяется.
            self.ui.combo_group_paed.setCurrentIndex(0)
            self.ui.combo_group_paed.setEnabled(False)

        self.ui.combo_device_paed.setEnabled(True)

        # ------------------------------------------------------------
        # 2. ЗАПОЛНЯЕМ СПИСОК ПРИБОРОВ
        # ------------------------------------------------------------

        for device in filtered:

            active_text = (
                ""
                if device["is_active"]
                #else " [замінений]"
                else self.tr("db_device_replaced")
            )

            location_name = (
                self.tr("barrel_name")
                if device["location_type"] == "cistern"
                else self.tr("room")
            )

            self.ui.combo_device_paed.addItem(
                (
                    f"{location_name} "
                    f"№{device['position_number']} "
                    f"(SN: {device['serial_number']})"
                    f"{active_text}"
                ),
                device["serial_number"]
            )



    
    def get_date_range(self, tab):
        """Возвращает (date_from, date_to) для указанной вкладки"""
        if tab == "paed":
            date_from = self.ui.dateFrom_paed.dateTime().toPython()
            date_to = self.ui.dateTo_paed.dateTime().toPython()
        elif tab == "activity":
            date_from = self.ui.dateFrom_activity.dateTime().toPython()
            date_to = self.ui.dateTo_activity.dateTime().toPython()
        else:  # events
            date_from = self.ui.dateFrom_events.dateTime().toPython()
            date_to = self.ui.dateTo_events.dateTime().toPython()
        return date_from, date_to   
    
   
   
    def load_paed_data(self):
        """
        Загружает ПАЕД выбранного прибора из БД
        и отображает график и таблицу.
        """

        date_from, date_to = self.get_date_range("paed")

        # ------------------------------------------------------------
        # 1. ПРОВЕРЯЕМ КОРРЕКТНОСТЬ ПЕРИОДА
        # ------------------------------------------------------------

        if date_from > date_to:
            QMessageBox.warning(
                self,
                self.tr("warning"),
                #"Початкова дата не може бути пізніше кінцевої."
                self.tr("db_start_date_error")
            )
            return

        # ------------------------------------------------------------
        # 2. ПОЛУЧАЕМ ВЫБРАННЫЙ ПРИБОР
        # ------------------------------------------------------------

        device_sn = self.ui.combo_device_paed.currentData()

        if not device_sn:
            QMessageBox.warning(
                self,
                self.tr("warning"),
                self.tr("choose_device")
            )
            return

        device = self.devices_dict.get(device_sn)

        if device is None:
            QMessageBox.warning(
                self,
                self.tr("error"),
                "Не вдалося визначити тип вибраного приладу."
            )
            return

        # ------------------------------------------------------------
        # 3. ПОЛУЧАЕМ DEVICE_ID
        # ------------------------------------------------------------
        #
        # Используем специальный исторический метод, потому что
        # выбранный прибор может быть уже заменён и иметь is_active = 0.
        # ------------------------------------------------------------

        device_id = (
            self.db_manager.get_device_id_for_history(
                device_sn
            )
        )

        if device_id is None:
            QMessageBox.warning(
                self,
                self.tr("error"),
                self.tr("db_device_not_found")
            )
            return

        # ------------------------------------------------------------
        # 4. ПОЛУЧАЕМ ФИЛЬТР ГРУППЫ
        # ------------------------------------------------------------

        group_filter = (
            self.ui.combo_group_paed.currentData()
        )

        conn = self.db_manager._get_connection()
        cursor = conn.cursor()

        date_from_str = date_from.strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        date_to_str = date_to.strftime(
            "%Y-%m-%d %H:%M:%S"
        )

        # ------------------------------------------------------------
        # 5. ЧИТАЕМ ДАННЫЕ
        # ------------------------------------------------------------

        try:

            if device["location_type"] == "cistern":

                if group_filter != "all":

                    query = """
                        SELECT
                            timestamp,
                            paed,
                            temperature,
                            low_status,
                            high_status,
                            valid,
                            temperature_valid
                        FROM measurements_cistern
                        WHERE device_id = ?
                          AND timestamp BETWEEN ? AND ?
                          AND "group" = ?
                        ORDER BY timestamp
                    """

                    cursor.execute(
                        query,
                        (
                            device_id,
                            date_from_str,
                            date_to_str,
                            group_filter
                        )
                    )

                else:

                    query = """
                        SELECT
                            timestamp,
                            paed,
                            temperature,
                            low_status,
                            high_status,
                            valid,
                            temperature_valid
                        FROM measurements_cistern
                        WHERE device_id = ?
                          AND timestamp BETWEEN ? AND ?
                        ORDER BY timestamp
                    """

                    cursor.execute(
                        query,
                        (
                            device_id,
                            date_from_str,
                            date_to_str
                        )
                    )

            else:

                query = """
                    SELECT
                        timestamp,
                        paed,
                        temperature,
                        low_status,
                        high_status,
                        valid,
                        temperature_valid
                    FROM measurements_wall
                    WHERE device_id = ?
                      AND timestamp BETWEEN ? AND ?
                    ORDER BY timestamp
                """

                cursor.execute(
                    query,
                    (
                        device_id,
                        date_from_str,
                        date_to_str
                    )
                )

            rows = cursor.fetchall()

        except Exception as e:

            QMessageBox.critical(
                self,
                self.tr("error"),
                #f"Не вдалося прочитати дані ПАЕД:\n{e}"
                f"{self.tr("db_paed_unreadable")}\n{e}"
            )
            return

        # ------------------------------------------------------------
        # 6. ЕСЛИ ДАННЫХ НЕТ
        # ------------------------------------------------------------

        if not rows:

            self.paed_interactor.begin_replot()
            self.ax_paed.clear()

            self.ax_paed.text(
                0.5,
                0.5,
                self.tr("db_no_data"),
                transform=self.ax_paed.transAxes,
                ha="center"
            )
            self.paed_interactor.end_replot()
            self.canvas_paed.draw()

            self.fill_paed_table([])

            return

        # ------------------------------------------------------------
        # 7. ГОТОВИМ ДАННЫЕ ДЛЯ ГРАФИКА
        # ------------------------------------------------------------

        timestamps = []
        paed_values = []

        for row in rows:

            try:

                timestamp = datetime.strptime(
                    row[0],
                    "%Y-%m-%d %H:%M:%S"
                )

                paed = float(row[1])

            except (TypeError, ValueError):
                # Одна повреждённая историческая запись
                # не должна ломать просмотр остальных данных.
                continue

            timestamps.append(timestamp)
            paed_values.append(paed)

        # ------------------------------------------------------------
        # 8. СТРОИМ ГРАФИК
        # ------------------------------------------------------------
        self.paed_interactor.begin_replot()
        self.ax_paed.clear()
        self.ax_paed.set_yscale("log" if self.ui.paed_log_checkbox.isChecked() else "linear")

        if timestamps:

            self.ax_paed.plot(
                timestamps,
                paed_values,
                #linewidth=1.5
                marker='o',
                linewidth=1.5,
                markersize=2,
            )
            self.paed_interactor.add_series(
                timestamps, paed_values,
                lambda i: f"{timestamps[i]:%d.%m.%Y %H:%M}\n{paed_values[i]:.2f} {self.tr('plot_paed_unit')}",
            )

            #self.ax_paed.set_xlabel("Час")

            self.ax_paed.set_ylabel(
                self.tr("db_paed")
            )

            self.ax_paed.set_title(
                f"{self.tr("paed_name")} - {device_sn}"
            )

            self.ax_paed.grid(True)

            self.figure_paed.autofmt_xdate()

        else:

            self.ax_paed.text(
                0.5,
                0.5,
                self.tr("db_no_correct_data"),
                transform=self.ax_paed.transAxes,
                ha="center"
            )
        self.paed_interactor.end_replot()
        self.canvas_paed.draw()

        # ------------------------------------------------------------
        # 9. ЗАПОЛНЯЕМ ТАБЛИЦУ
        # ------------------------------------------------------------

        self.fill_paed_table(rows)



    def fill_paed_table(self, rows):
        """
        Заполняет таблицу ПАЕД.

        Семантика полей БД:
            low_status  = 1 -> отказ;
            high_status = 1 -> отказ;
            valid       = 1 -> результат валиден.
        """

        model = QStandardItemModel()

        model.setHorizontalHeaderLabels(
            [
                self.tr("db_time"),
                self.tr("db_paed"),
                self.tr("db_temp"),
                self.tr("db_device_state")
            ]
        )

        for row_idx, row in enumerate(rows):

            # --------------------------------------------------------
            # ВРЕМЯ
            # --------------------------------------------------------

            try:
                timestamp = datetime.strptime(
                    row[0],
                    "%Y-%m-%d %H:%M:%S"
                ).strftime(
                    "%d.%m.%Y %H:%M:%S"
                )
            except (TypeError, ValueError):
                timestamp = str(row[0] or "—")

            # --------------------------------------------------------
            # ПАЕД
            # --------------------------------------------------------

            try:
                paed = f"{float(row[1]):.2f}"
            except (TypeError, ValueError):
                paed = "—"

            # --------------------------------------------------------
            # ТЕМПЕРАТУРА
            # --------------------------------------------------------

            # try:
            #     temp = f"{float(row[2]):.1f}"
            # except (TypeError, ValueError):
            #     temp = "—"
            if row[6] == 1:
                try:
                    temp = f"{float(row[2]):.1f}"
                except (TypeError, ValueError):
                    temp = "—"
            else:
                temp = "—"

            # --------------------------------------------------------
            # СОСТОЯНИЕ ДЕТЕКТОРОВ
            # --------------------------------------------------------
            #
            # В БД:
            #
            #     0 = отказ;
            #     1 = отказа нет.
            #
            # --------------------------------------------------------

            low_ok = (
                self.tr("db_low_ok")
                if row[3] == 1
                else self.tr("db_low_fail")
            )

            high_ok = (
                self.tr("db_high_ok")
                if row[4] == 1
                else self.tr("db_high_fail")
            )

            status = f"{low_ok}, {high_ok}"

            # Если вся запись отмечена как невалидная,
            # дополнительно показываем это оператору.
            if row[5] != 1:
                status += self.tr("db_invalid")

            model.setItem(
                row_idx,
                0,
                QStandardItem(timestamp)
            )

            model.setItem(
                row_idx,
                1,
                QStandardItem(paed)
            )

            model.setItem(
                row_idx,
                2,
                QStandardItem(temp)
            )

            model.setItem(
                row_idx,
                3,
                QStandardItem(status)
            )

        self.ui.tableView_paed.setModel(model)

        self.ui.tableView_paed.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )



    # def load_activity_data(self):
    #     """
    #     Загружает исторические результаты активности цистерны,
    #     строит график суммарной активности и заполняет таблицу.
    #     """

    #     date_from, date_to = self.get_date_range(
    #         "activity"
    #     )

    #     # ------------------------------------------------------------
    #     # 1. ПРОВЕРЯЕМ ПЕРИОД
    #     # ------------------------------------------------------------

    #     if date_from > date_to:
    #         QMessageBox.warning(
    #             self,
    #             self.tr("warning"),
    #             "Початкова дата не може бути пізніше кінцевої."
    #         )
    #         return

    #     # ------------------------------------------------------------
    #     # 2. ВЫБРАННАЯ ЦИСТЕРНА
    #     # ------------------------------------------------------------

    #     device_sn = (
    #         self.ui.combo_device_activity.currentData()
    #     )

    #     if not device_sn:
    #         QMessageBox.warning(
    #             self,
    #             self.tr("warning"),
    #             "Виберіть цистерну"
    #         )
    #         return

    #     # ------------------------------------------------------------
    #     # 3. ПОЛУЧАЕМ ИСТОРИЧЕСКИЙ DEVICE_ID
    #     # ------------------------------------------------------------

    #     device_id = (
    #         self.db_manager.get_device_id_for_history(
    #             device_sn
    #         )
    #     )

    #     if device_id is None:
    #         QMessageBox.warning(
    #             self,
    #             self.tr("error"),
    #             "Прилад не знайдено в базі даних."
    #         )
    #         return

    #     group_filter = (
    #         self.ui.combo_group_activity.currentText()
    #     )

    #     conn = self.db_manager._get_connection()
    #     cursor = conn.cursor()

    #     date_from_str = date_from.strftime(
    #         "%Y-%m-%d %H:%M:%S"
    #     )

    #     date_to_str = date_to.strftime(
    #         "%Y-%m-%d %H:%M:%S"
    #     )

    #     # ------------------------------------------------------------
    #     # 4. ЧИТАЕМ ДАННЫЕ
    #     # ------------------------------------------------------------

    #     try:

    #         if group_filter != "All":

    #             cursor.execute(
    #                 """
    #                 SELECT
    #                     timestamp,
    #                     paed,
    #                     activity,
    #                     concentration,
    #                     fullness_status
    #                 FROM measurements_cistern
    #                 WHERE device_id = ?
    #                   AND timestamp BETWEEN ? AND ?
    #                   AND "group" = ?
    #                 ORDER BY timestamp
    #                 """,
    #                 (
    #                     device_id,
    #                     date_from_str,
    #                     date_to_str,
    #                     group_filter
    #                 )
    #             )

    #         else:

    #             cursor.execute(
    #                 """
    #                 SELECT
    #                     timestamp,
    #                     paed,
    #                     activity,
    #                     concentration,
    #                     fullness_status
    #                 FROM measurements_cistern
    #                 WHERE device_id = ?
    #                   AND timestamp BETWEEN ? AND ?
    #                 ORDER BY timestamp
    #                 """,
    #                 (
    #                     device_id,
    #                     date_from_str,
    #                     date_to_str
    #                 )
    #             )

    #         rows = cursor.fetchall()

    #     except Exception as e:

    #         QMessageBox.critical(
    #             self,
    #             self.tr("error"),
    #             f"Не вдалося прочитати дані активності:\n{e}"
    #         )
    #         return

    #     # ------------------------------------------------------------
    #     # 5. ЕСЛИ ДАННЫХ НЕТ
    #     # ------------------------------------------------------------

    #     if not rows:

    #         self.ax_activity.clear()

    #         self.ax_activity.text(
    #             0.5,
    #             0.5,
    #             "Немає даних за вибраний період",
    #             transform=self.ax_activity.transAxes,
    #             ha="center"
    #         )

    #         self.canvas_activity.draw()

    #         self.fill_activity_table([])

    #         return

    #     # ------------------------------------------------------------
    #     # 6. ГОТОВИМ ДАННЫЕ ДЛЯ ГРАФИКА
    #     # ------------------------------------------------------------

    #     timestamps = []
    #     total_activities = []

    #     for row in rows:

    #         try:
    #             timestamp = datetime.strptime(
    #                 row[0],
    #                 "%Y-%m-%d %H:%M:%S"
    #             )
    #         except (TypeError, ValueError):
    #             continue

    #         total_activity = 0.0

    #         activity_json = row[2]

    #         if activity_json:

    #             try:

    #                 activity_dict = json.loads(
    #                     activity_json
    #                 )

    #                 if isinstance(activity_dict, dict):

    #                     for value in activity_dict.values():

    #                         try:
    #                             total_activity += float(value)
    #                         except (TypeError, ValueError):
    #                             continue

    #             except (
    #                 TypeError,
    #                 ValueError,
    #                 json.JSONDecodeError
    #             ):
    #                 # Повреждение JSON одной записи не должно
    #                 # ломать весь просмотр истории.
    #                 total_activity = 0.0

    #         timestamps.append(timestamp)
    #         total_activities.append(total_activity)

    #     # ------------------------------------------------------------
    #     # 7. СТРОИМ ГРАФИК
    #     # ------------------------------------------------------------

    #     self.ax_activity.clear()

    #     if timestamps:

    #         self.ax_activity.plot(
    #             timestamps,
    #             total_activities,
    #             linewidth=1.5
    #         )

    #         self.ax_activity.set_xlabel("Час")

    #         self.ax_activity.set_ylabel(
    #             "Активність, Бк"
    #         )

    #         self.ax_activity.set_title(
    #             f"Активність - {device_sn}"
    #         )

    #         self.ax_activity.grid(True)

    #         self.figure_activity.autofmt_xdate()

    #     else:

    #         self.ax_activity.text(
    #             0.5,
    #             0.5,
    #             "Немає коректних даних для графіка",
    #             transform=self.ax_activity.transAxes,
    #             ha="center"
    #         )

    #     self.canvas_activity.draw()

    #     # ------------------------------------------------------------
    #     # 8. ТАБЛИЦА
    #     # ------------------------------------------------------------

    #     self.fill_activity_table(rows)

    # def load_activity_data(self):
    #         """
    #         Загружает исторические результаты активности цистерны,
    #         строит график суммарной активности и заполняет таблицу.
    #         """
    
    #         date_from, date_to = self.get_date_range(
    #             "activity"
    #         )
    
    #         # ------------------------------------------------------------
    #         # 1. ПРОВЕРЯЕМ ПЕРИОД
    #         # ------------------------------------------------------------
    
    #         if date_from > date_to:
    #             QMessageBox.warning(
    #                 self,
    #                 self.tr("warning"),
    #                 self.tr("db_start_date_error")
    #             )
    #             return
    
    #         # ------------------------------------------------------------
    #         # 2. ВЫБРАННАЯ ЦИСТЕРНА
    #         # ------------------------------------------------------------
    
    #         device_sn = (
    #             self.ui.combo_device_activity.currentData()
    #         )
    
    #         if not device_sn:
    #             QMessageBox.warning(
    #                 self,
    #                 self.tr("warning"),
    #                 self.tr("choose_cistern")
    #             )
    #             return
    
    #         # ------------------------------------------------------------
    #         # 3. ПОЛУЧАЕМ ИСТОРИЧЕСКИЙ DEVICE_ID
    #         # ------------------------------------------------------------
    
    #         device_id = (
    #             self.db_manager.get_device_id_for_history(
    #                 device_sn
    #             )
    #         )
    
    #         if device_id is None:
    #             QMessageBox.warning(
    #                 self,
    #                 self.tr("error"),
    #                 self.tr("db_device_not_found")
    #             )
    #             return
    
    #         group_filter = (
    #             self.ui.combo_group_activity.currentData()
    #         )
    
    #         conn = self.db_manager._get_connection()
    #         cursor = conn.cursor()
    
    #         date_from_str = date_from.strftime(
    #             "%Y-%m-%d %H:%M:%S"
    #         )
    
    #         date_to_str = date_to.strftime(
    #             "%Y-%m-%d %H:%M:%S"
    #         )
    
    #         # ------------------------------------------------------------
    #         # 4. ЧИТАЕМ ДАННЫЕ
    #         # ------------------------------------------------------------
    
    #         try:
    
    #             if group_filter != "all":
    
    #                 cursor.execute(
    #                     """
    #                     SELECT
    #                         timestamp,
    #                         paed,
    #                         activity,
    #                         concentration,
    #                         fullness_status,
    #                     FROM measurements_cistern
    #                     WHERE device_id = ?
    #                       AND timestamp BETWEEN ? AND ?
    #                       AND "group" = ?
    #                     ORDER BY timestamp
    #                     """,
    #                     (
    #                         device_id,
    #                         date_from_str,
    #                         date_to_str,
    #                         group_filter
    #                     )
    #                 )
    
    #             else:
    
    #                 cursor.execute(
    #                     """
    #                     SELECT
    #                         timestamp,
    #                         paed,
    #                         activity,
    #                         concentration,
    #                         fullness_status,
    #                     FROM measurements_cistern
    #                     WHERE device_id = ?
    #                       AND timestamp BETWEEN ? AND ?
    #                     ORDER BY timestamp
    #                     """,
    #                     (
    #                         device_id,
    #                         date_from_str,
    #                         date_to_str
    #                     )
    #                 )
    
    #             rows = cursor.fetchall()
    
    #         except Exception as e:
    
    #             QMessageBox.critical(
    #                 self,
    #                 self.tr("error"),
    #                 #f"Не вдалося прочитати дані активності:\n{e}"
    #                 f"{self.tr("db_activity_unreadable")}\n{e}"
    #             )
    #             return
    
    #         # ------------------------------------------------------------
    #         # 5. ЕСЛИ ДАННЫХ НЕТ
    #         # ------------------------------------------------------------
    
    #         if not rows:
    
    #             self.ax_activity.clear()
    
    #             self.ax_activity.text(
    #                 0.5,
    #                 0.5,
    #                 self.tr("db_no_data"),
    #                 transform=self.ax_activity.transAxes,
    #                 ha="center"
    #             )
    
    #             self.canvas_activity.draw()
    
    #             self.fill_activity_table([])
    
    #             return
    
    #         # ------------------------------------------------------------
    #         # 6. ГОТОВИМ ДАННЫЕ ДЛЯ ГРАФИКА
    #         # ------------------------------------------------------------
    
    #         metric = self.ui.combo_activity_metric.currentData()

    #         if metric == "concentration":
    #             json_column = 3
    #             ylabel = self.tr("table_concentration")
    #         else:
    #             json_column = 2
    #             ylabel = self.tr("table_activity")

    #         records = []
    #         isotopes = set()

    #         for row in rows:
    #             try:
    #                 timestamp = datetime.strptime(
    #                     row[0],
    #                     "%Y-%m-%d %H:%M:%S"
    #                 )
    #             except (TypeError, ValueError):
    #                 continue

    #             try:
    #                 isotope_values = (
    #                     json.loads(row[json_column])
    #                     if row[json_column]
    #                     else {}
    #                 )
    #             except (TypeError, ValueError, json.JSONDecodeError):
    #                 isotope_values = {}

    #             if not isinstance(isotope_values, dict):
    #                 isotope_values = {}

    #             values = {}
    #             for isotope, value in isotope_values.items():
    #                 try:
    #                     values[str(isotope)] = float(value)
    #                 except (TypeError, ValueError):
    #                     continue

    #             records.append((timestamp, values))
    #             isotopes.update(values)


    #         self.ax_activity.clear()

    #         self.ax_activity.set_yscale("log" if self.ui.activity_log_checkbox.isChecked() else "linear" )

    #         if records and isotopes:
    #             records.sort(key=lambda record: record[0])
    #             timestamps = [record[0] for record in records]

    #             for isotope in sorted(isotopes):
    #                 values = [
    #                     record[1].get(isotope, float("nan"))
    #                     for record in records
    #                 ]
    #                 if self.ui.activity_log_checkbox.isChecked():
    #                     values = [
    #                         value if value > 0 else float("nan")
    #                         for value in values
    #                     ]
    #                 self.ax_activity.plot(
    #                     timestamps,
    #                     values,
    #                     linewidth=1.5,
    #                     label=isotope
    #                 )

    #             metric_title = (
    #                 self.tr("table_concentration")
    #                 if metric == "concentration"
    #                 else self.tr("table_activity")
    #             )
    #             #self.ax_activity.set_xlabel("Час")
    #             self.ax_activity.set_ylabel(ylabel)
    #             self.ax_activity.set_title(f"{metric_title} - {device_sn}")
    #             self.ax_activity.grid(True)
    #             self.ax_activity.legend()
    #             self.figure_activity.autofmt_xdate()
    #         else:
    #             self.ax_activity.text(
    #                 0.5,
    #                 0.5,
    #                 self.tr("db_no_correct_data"),
    #                 transform=self.ax_activity.transAxes,
    #                 ha="center"
    #             )

    #         self.canvas_activity.draw()
    
    #         # ------------------------------------------------------------
    #         # 8. ТАБЛИЦА
    #         # ------------------------------------------------------------
    
    #         self.fill_activity_table(rows)

    def load_activity_data(self):
        date_from, date_to = self.get_date_range("activity")
        if date_from > date_to:
            QMessageBox.warning(self, self.tr("warning"), self.tr("db_start_date_error"))
            return

        device_sn = self.ui.combo_device_activity.currentData()
        if not device_sn:
            QMessageBox.warning(self, self.tr("warning"), self.tr("choose_cistern"))
            return

        device_id = self.db_manager.get_device_id_for_history(device_sn)
        if device_id is None:
            QMessageBox.warning(self, self.tr("error"), self.tr("db_device_not_found"))
            return

        group_filter = self.ui.combo_group_activity.currentData()
        date_from_str = date_from.strftime("%Y-%m-%d %H:%M:%S")
        date_to_str = date_to.strftime("%Y-%m-%d %H:%M:%S")
        cursor = self.db_manager._get_connection().cursor()

        query = """
            SELECT timestamp, paed, activity, concentration,
                fullness_status, tc_history
            FROM measurements_cistern
            WHERE device_id = ? AND timestamp BETWEEN ? AND ?
        """
        params = [device_id, date_from_str, date_to_str]

        if group_filter != "all":
            query += ' AND "group" = ?'
            params.append(group_filter)

        query += " ORDER BY timestamp"

        try:
            cursor.execute(query, params)
            rows = cursor.fetchall()
        except Exception as error:
            QMessageBox.critical(
                self,
                self.tr("error"),
                f"{self.tr('db_activity_unreadable')}\n{error}",
            )
            return

        if not rows:
            self.activity_interactor.begin_replot()
            self.ax_activity.clear()
            self.ax_activity.text(
                0.5, 0.5, self.tr("db_no_data"),
                transform=self.ax_activity.transAxes, ha="center",
            )
            self.activity_interactor.end_replot()
            self.canvas_activity.draw()
            self.fill_activity_table([])
            return

        metric = self.ui.combo_activity_metric.currentData()
        json_column = 3 if metric == "concentration" else 2
        ylabel = self.tr(
            "table_concentration" if metric == "concentration" else "table_activity"
        )

        records = []
        isotopes = set()

        for row in rows:
            try:
                timestamp = datetime.strptime(str(row[0]), "%Y-%m-%d %H:%M:%S")
            except (TypeError, ValueError):
                continue

            try:
                values = json.loads(row[json_column]) if row[json_column] else {}
            except (TypeError, ValueError, json.JSONDecodeError):
                values = {}

            if not isinstance(values, dict):
                values = {}

            clean_values = {}
            for isotope, value in values.items():
                try:
                    clean_values[str(isotope)] = max(0.0, float(value))
                except (TypeError, ValueError):
                    continue

            records.append((timestamp, clean_values))
            isotopes.update(clean_values)

            try:
                tc_points = json.loads(row[5]) if row[5] else []
            except (TypeError, ValueError, json.JSONDecodeError):
                tc_points = []

            if isinstance(tc_points, list):
                for point in tc_points:
                    if not isinstance(point, dict):
                        continue
                    try:
                        tc_timestamp = datetime.strptime(
                            point["timestamp"], "%Y-%m-%d %H:%M:%S"
                        )
                        tc_value = max(0.0, float(point[metric]))
                    except (KeyError, TypeError, ValueError):
                        continue

                    records.append((tc_timestamp, {"99mTc": tc_value}))
                    isotopes.add("99mTc")
        self.activity_interactor.begin_replot()
        self.ax_activity.clear()
        self.ax_activity.set_yscale(
            "log" if self.ui.activity_log_checkbox.isChecked() else "linear"
        )

        if records and isotopes:
            records.sort(key=lambda item: item[0])
            for isotope in sorted(isotopes):
                series = [
                    (timestamp, values[isotope])
                    for timestamp, values in records
                    if isotope in values
                ]
                if self.ui.activity_log_checkbox.isChecked():
                    series = [(timestamp, value) for timestamp, value in series if value > 0]
                if series:
                    self.ax_activity.plot(
                        [item[0] for item in series],
                        [item[1] for item in series],
                        marker='o',
                        linewidth=1.5,
                        markersize=2,
                        label=isotope,
                    )
                    xs = [item[0] for item in series]
                    ys = [item[1] for item in series]
                    self.activity_interactor.add_series(
                        xs, ys,
                        lambda i, iso=isotope, xs=xs, ys=ys:
                            f"{iso}\n{xs[i]:%d.%m.%Y %H:%M}\n{ys[i]:.4g}",
                    )

            self.ax_activity.set_ylabel(ylabel)
            self.ax_activity.set_title(f"{ylabel} - {device_sn}")
            self.ax_activity.grid(True)
            self.ax_activity.legend(fontsize='small')
            self.figure_activity.autofmt_xdate()
        else:
            self.ax_activity.text(
                0.5, 0.5, self.tr("db_no_correct_data"),
                transform=self.ax_activity.transAxes, ha="center",
            )
        self.activity_interactor.end_replot()
        self.canvas_activity.draw()
        self.fill_activity_table(rows)
    
    # def fill_activity_table(self, rows):
    #     """
    #     Заполняет таблицу результатов спектрального анализа.

    #     Повреждение одной исторической записи не должно приводить
    #     к ошибке всего окна просмотра БД.
    #     """

    #     model = QStandardItemModel()

    #     model.setHorizontalHeaderLabels(
    #         [
    #             self.tr("db_time"),
    #             self.tr("db_paed"),
    #             self.tr("db_composition"),
    #             self.tr("db_fullness")
    #         ]
    #     )

    #     for row_idx, row in enumerate(rows):

    #         # --------------------------------------------------------
    #         # ВРЕМЯ
    #         # --------------------------------------------------------

    #         try:
    #             timestamp = datetime.strptime(
    #                 row[0],
    #                 "%Y-%m-%d %H:%M:%S"
    #             ).strftime(
    #                 "%d.%m.%Y %H:%M:%S"
    #             )
    #         except (TypeError, ValueError):
    #             timestamp = str(row[0] or "—")

    #         # --------------------------------------------------------
    #         # ПАЕД
    #         # --------------------------------------------------------

    #         try:
    #             paed = f"{float(row[1]):.2f}"
    #         except (TypeError, ValueError):
    #             paed = "—"

    #         # --------------------------------------------------------
    #         # СОСТОЯНИЕ ЦИСТЕРНЫ
    #         # --------------------------------------------------------

    #         if row[4] == "full":
    #             fullness = self.tr("barrel_full")

    #         elif row[4] == "empty":
    #             fullness = self.tr("barrel_empty")

    #         else:
    #             fullness = "—"

    #         # --------------------------------------------------------
    #         # ACTIVITY / CONCENTRATION
    #         # --------------------------------------------------------

    #         activity_json = row[2]
    #         concentration_json = row[3]

    #         composition_parts = []

    #         try:

    #             activity_dict = (
    #                 json.loads(activity_json)
    #                 if activity_json
    #                 else {}
    #             )

    #             concentration_dict = (
    #                 json.loads(concentration_json)
    #                 if concentration_json
    #                 else {}
    #             )

    #             if not isinstance(activity_dict, dict):
    #                 raise ValueError(
    #                     "activity не является словарём"
    #                 )

    #             if not isinstance(concentration_dict, dict):
    #                 concentration_dict = {}

    #             if activity_dict:

    #                 for isotope, activity in activity_dict.items():

    #                     concentration = (
    #                         concentration_dict.get(
    #                             isotope
    #                         )
    #                     )

    #                     try:
    #                         activity_text = (
    #                             f"{float(activity):.2f}"
    #                         )
    #                     except (TypeError, ValueError):
    #                         activity_text = "—"

    #                     try:
    #                         concentration_text = (
    #                             f"{float(concentration):.2f}"
    #                         )
    #                     except (TypeError, ValueError):
    #                         concentration_text = "—"

    #                     composition_parts.append(
    #                         (
    #                             f"{isotope}: "
    #                             f"{activity_text} {self.tr("bq")}, "
    #                             f"{concentration_text} {self.tr("bq_l")}"
    #                         )
    #                     )

    #             else:

    #                 composition_parts.append(
    #                     self.tr("no_data")
    #                 )

    #         except (
    #             TypeError,
    #             ValueError,
    #             json.JSONDecodeError
    #         ):

    #             composition_parts.append(
    #                 #"помилка даних"
    #                 self.tr("db_data_error")
    #             )

    #         composition_str = "; ".join(
    #             composition_parts
    #         )

    #         # --------------------------------------------------------
    #         # ЗАПОЛНЯЕМ СТРОКУ
    #         # --------------------------------------------------------

    #         model.setItem(
    #             row_idx,
    #             0,
    #             QStandardItem(timestamp)
    #         )

    #         model.setItem(
    #             row_idx,
    #             1,
    #             QStandardItem(paed)
    #         )

    #         model.setItem(
    #             row_idx,
    #             2,
    #             QStandardItem(composition_str)
    #         )

    #         model.setItem(
    #             row_idx,
    #             3,
    #             QStandardItem(fullness)
    #         )

    #     self.ui.tableView_activity.setModel(model)

    #     self.ui.tableView_activity.horizontalHeader().setSectionResizeMode(
    #         QHeaderView.Stretch
    #     )


    def fill_activity_table(self, rows):
        model = QStandardItemModel()
        model.setHorizontalHeaderLabels([
            self.tr("db_time"),
            self.tr("db_paed"),
            self.tr("db_composition"),
            self.tr("db_fullness"),
        ])

        for row_idx, row in enumerate(rows):
            try:
                timestamp = datetime.strptime(
                    str(row[0]), "%Y-%m-%d %H:%M:%S"
                ).strftime("%d.%m.%Y %H:%M:%S")
            except (TypeError, ValueError):
                timestamp = str(row[0] or "—")

            try:
                paed = f"{float(row[1]):.2f}"
            except (TypeError, ValueError):
                paed = "—"

            fullness = (
                self.tr("barrel_full") if row[4] == "full"
                else self.tr("barrel_empty") if row[4] == "empty"
                else "—"
            )

            composition_parts = []
            try:
                activities = json.loads(row[2]) if row[2] else {}
                concentrations = json.loads(row[3]) if row[3] else {}
                if isinstance(activities, dict):
                    #for isotope, activity in activities.items():
                    ordered = sorted(
                        activities.items(),
                        key=lambda item: item[0] == "99mTc",
                    )
                    for isotope, activity in ordered:
                        concentration = concentrations.get(isotope, "—")
                        composition_parts.append(
                            f"{isotope}: {max(0.0, float(activity)):.2f} {self.tr('bq')}, "
                            f"{max(0.0, float(concentration)):.2f} {self.tr('bq_l')}"
                        )
            except (TypeError, ValueError, json.JSONDecodeError):
                composition_parts.append(self.tr("db_data_error"))

            try:
                tc_points = json.loads(row[5]) if row[5] else []
            except (TypeError, ValueError, json.JSONDecodeError):
                tc_points = []

            if isinstance(tc_points, list):
                for point in tc_points:
                    if not isinstance(point, dict):
                        continue
                    try:
                        tc_time = str(point["timestamp"])
                        activity = max(0.0, float(point["activity"]))
                        concentration = max(0.0, float(point["concentration"]))
                    except (KeyError, TypeError, ValueError):
                        continue
                    composition_parts.append(
                        f"99mTc ({tc_time}): {activity:.2f} {self.tr('bq')}, "
                        f"{concentration:.2f} {self.tr('bq_l')}"
                    )

            model.appendRow([
                QStandardItem(timestamp),
                QStandardItem(paed),
                QStandardItem("; ".join(composition_parts) or self.tr("no_data")),
                QStandardItem(fullness),
            ])

        self.ui.tableView_activity.setModel(model)
        self.ui.tableView_activity.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )


    
    def load_events_data(self):
        """
        Загружает системные события за выбранный период.

        Поддерживает просмотр событий как активных,
        так и ранее заменённых приборов.
        """

        date_from, date_to = self.get_date_range(
            "events"
        )

        # ------------------------------------------------------------
        # 1. ПРОВЕРКА ПЕРИОДА
        # ------------------------------------------------------------

        if date_from > date_to:
            QMessageBox.warning(
                self,
                self.tr("warning"),
                self.tr("db_start_date_error")
            )
            return

        # ------------------------------------------------------------
        # 2. ТИП СОБЫТИЯ
        # ------------------------------------------------------------

        event_type = (
            self.ui.combo_event_type.currentText()
        )

        # if event_type == "All":
        #     event_type = None
        if event_type == self.tr("db_all"):
                event_type = None

        # ------------------------------------------------------------
        # 3. ПРИБОР
        # ------------------------------------------------------------

        device_sn = (
            self.ui.combo_device_events.currentData()
        )

        device_id = None

        if device_sn:

            device_id = (
                self.db_manager.get_device_id_for_history(
                    device_sn
                )
            )

            if device_id is None:
                QMessageBox.warning(
                    self,
                    self.tr("error"),
                    self.tr("db_device_not_found")
                )
                return

        # ------------------------------------------------------------
        # 4. SQL
        # ------------------------------------------------------------
        #
        # Сразу соединяем system_events и devices через LEFT JOIN.
        #
        # Это исключает старую схему, при которой для каждой строки
        # события выполнялся ещё один отдельный SELECT.
        # ------------------------------------------------------------

        query = """
            SELECT
                system_events.timestamp,
                system_events.event_type,
                system_events.description,
                devices.serial_number
            FROM system_events
            LEFT JOIN devices
                ON devices.id = system_events.device_id
            WHERE system_events.timestamp BETWEEN ? AND ?
        """

        params = [
            date_from.strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            date_to.strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        ]

        if event_type:

            query += """
                AND system_events.event_type = ?
            """

            params.append(event_type)

        if device_id is not None:

            query += """
                AND system_events.device_id = ?
            """

            params.append(device_id)

        query += """
            ORDER BY system_events.timestamp DESC
        """

        # ------------------------------------------------------------
        # 5. ЧИТАЕМ СОБЫТИЯ
        # ------------------------------------------------------------

        try:

            conn = self.db_manager._get_connection()
            cursor = conn.cursor()

            cursor.execute(
                query,
                params
            )

            rows = cursor.fetchall()

        except Exception as e:

            QMessageBox.critical(
                self,
                self.tr("error"),
                #f"Не вдалося прочитати системні події:\n{e}"
                f"{self.tr("db_events_unreadable")}\n{e}"
            )
            return

        # ------------------------------------------------------------
        # 6. СОЗДАЕМ МОДЕЛЬ ТАБЛИЦЫ
        # ------------------------------------------------------------

        model = QStandardItemModel()

        model.setHorizontalHeaderLabels(
            [
                self.tr("db_time"),
                self.tr("event_type"),
                self.tr("device_paed"),
                self.tr("db_description")
            ]
        )

        # ------------------------------------------------------------
        # 7. ЗАПОЛНЯЕМ ТАБЛИЦУ
        # ------------------------------------------------------------

        for row_idx, row in enumerate(rows):

            try:
                timestamp = datetime.strptime(
                    row[0],
                    "%Y-%m-%d %H:%M:%S"
                ).strftime(
                    "%d.%m.%Y %H:%M:%S"
                )
            except (TypeError, ValueError):
                timestamp = str(row[0] or "—")

            event_type_text = (
                str(row[1])
                if row[1] is not None
                else "—"
            )

            description = (
                str(row[2])
                if row[2] is not None
                else ""
            )

            device_sn_text = (
                str(row[3])
                if row[3] is not None
                else "—"
            )

            model.setItem(
                row_idx,
                0,
                QStandardItem(timestamp)
            )

            model.setItem(
                row_idx,
                1,
                QStandardItem(event_type_text)
            )

            model.setItem(
                row_idx,
                2,
                QStandardItem(device_sn_text)
            )

            model.setItem(
                row_idx,
                3,
                QStandardItem(description)
            )

        self.ui.tableView_events.setModel(model)

        self.ui.tableView_events.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch
        )



    def reset_filters(self, tab):
        """
        Сбрасывает фильтры только выбранной вкладки.

        ВАЖНО:
        Сброс одной вкладки не должен изменять период
        или фильтры других вкладок.
        """

        # ------------------------------------------------------------
        # ОБЩИЙ ПЕРИОД ПО УМОЛЧАНИЮ
        # ------------------------------------------------------------

        now = QDateTime.currentDateTime()
        week_ago = now.addDays(-7)

        # ------------------------------------------------------------
        # ВКЛАДКА ПАЕД
        # ------------------------------------------------------------

        if tab == "paed":

            # Возвращаем период только этой вкладки
            # к последним 7 дням.
            self.ui.dateFrom_paed.setDateTime(
                week_ago
            )

            self.ui.dateTo_paed.setDateTime(
                now
            )

            # Возвращаем тип расположения к "Всі".
            #
            # Изменение индекса автоматически вызовет
            # on_location_type_changed(), который сформирует
            # правильный список всех приборов.
            self.ui.combo_location_type_paed.setCurrentIndex(0)

            # Группа при режиме "Всі" не используется.
            self.ui.combo_group_paed.setCurrentIndex(0)
            self.ui.combo_group_paed.setEnabled(False)

            # После вызова on_location_type_changed()
            # список приборов уже заполнен.
            # Возвращаем выбор на служебную первую строку.
            self.ui.combo_device_paed.setCurrentIndex(0)

            # В новой логике список приборов при "Всі"
            # должен оставаться доступным.
            self.ui.combo_device_paed.setEnabled(True)

        # ------------------------------------------------------------
        # ВКЛАДКА АКТИВНОСТИ
        # ------------------------------------------------------------

        elif tab == "activity":

            self.ui.dateFrom_activity.setDateTime(
                week_ago
            )

            self.ui.dateTo_activity.setDateTime(
                now
            )

            self.ui.combo_device_activity.setCurrentIndex(0)
            self.ui.combo_group_activity.setCurrentIndex(0)

        # ------------------------------------------------------------
        # ВКЛАДКА СИСТЕМНЫХ СОБЫТИЙ
        # ------------------------------------------------------------

        elif tab == "events":

            self.ui.dateFrom_events.setDateTime(
                week_ago
            )

            self.ui.dateTo_events.setDateTime(
                now
            )

            self.ui.combo_event_type.setCurrentIndex(0)
            self.ui.combo_device_events.setCurrentIndex(0)


    
    def set_all_period(self, tab):
        """
        Устанавливает период просмотра за весь нормативный
        срок хранения данных — последние 5 лет.
        """

        now = QDateTime.currentDateTime()

        # Данные в БД хранятся 5 лет.
        five_years_ago = now.addYears(-5)

        if tab == "paed":

            self.ui.dateFrom_paed.setDateTime(
                five_years_ago
            )

            self.ui.dateTo_paed.setDateTime(
                now
            )

        elif tab == "activity":

            self.ui.dateFrom_activity.setDateTime(
                five_years_ago
            )

            self.ui.dateTo_activity.setDateTime(
                now
            )

        elif tab == "events":

            self.ui.dateFrom_events.setDateTime(
                five_years_ago
            )

            self.ui.dateTo_events.setDateTime(
                now
            )


    
    def set_default_dates(self):
        """Устанавливает даты по умолчанию (последние 7 дней)"""
        now = QDateTime.currentDateTime()
        week_ago = now.addDays(-7)
        
        self.ui.dateFrom_paed.setDateTime(week_ago)
        self.ui.dateTo_paed.setDateTime(now)
        self.ui.dateFrom_activity.setDateTime(week_ago)
        self.ui.dateTo_activity.setDateTime(now)
        self.ui.dateFrom_events.setDateTime(week_ago)
        self.ui.dateTo_events.setDateTime(now)
    
    def export_csv(self, tab):
        """Экспорт таблицы в CSV"""
        file_path, _ = QFileDialog.getSaveFileName(self, self.tr("save_csv"), "", "CSV Files (*.csv)")
        if not file_path:
            return
        
        # Получаем модель таблицы
        if tab == "paed":
            model = self.ui.tableView_paed.model()
        elif tab == "activity":
            model = self.ui.tableView_activity.model()
        else:
            model = self.ui.tableView_events.model()
        
        if not model:
            QMessageBox.warning(self, self.tr("error"), self.tr("db_export_no_data"))
            return

        # decimal_point = QLocale.system().decimalPoint()
        # delimiter = ";" if decimal_point == "," else ","
        decimal_point, delimiter = self._excel_separators()

        def csv_cell(value):
            """Числа — з системним десятковим знаком, решта без змін."""
            if value is None:
                return ""
            text = str(value)
            try:
                float(text)
                return text.replace(".", decimal_point)
            except ValueError:
                return text
        
        try:
            with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f, delimiter=delimiter)
                # Заголовки
                headers = [model.headerData(i, Qt.Horizontal) for i in range(model.columnCount())]
                writer.writerow(headers)
                # Данные
                for row in range(model.rowCount()):
                    row_data = []
                    for col in range(model.columnCount()):
                        idx = model.index(row, col)
                        row_data.append(csv_cell(model.data(idx)))
                    writer.writerow(row_data)
            
            QMessageBox.information(self, self.tr("replace_success_title"), f"{self.tr("db_data_saved")} {file_path}")
        except Exception as e:
            QMessageBox.critical(self, self.tr("error"), f"{self.tr("db_data_not_saved")} {e}")
    
    def export_png(self, tab):
        """Экспорт графика в PNG"""
        file_path, _ = QFileDialog.getSaveFileName(self, self.tr("save_png"), "", "PNG Files (*.png)")
        if not file_path:
            return
        
        try:
            if tab == "paed":
                self.figure_paed.savefig(file_path, dpi=150, bbox_inches='tight')
            else:
                self.figure_activity.savefig(file_path, dpi=150, bbox_inches='tight')
            QMessageBox.information(self, self.tr("replace_success_title"), f"{self.tr("db_graph_saved")} {file_path}")
        except Exception as e:
            QMessageBox.critical(self, self.tr("error"), f"{self.tr("db_graph_not_saved")} {e}")
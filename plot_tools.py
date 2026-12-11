"""
plot_tools.py — zoom та hover для графіків matplotlib у PySide6.

Можливості:
    * колесо миші           — масштаб по осі X навколо курсора;
    * Shift + колесо        — масштаб по осі Y;
    * подвійний клік ЛКМ    — повернути повний вигляд;
    * панель інструментів   — прямокутний zoom, панорама, збереження PNG
                              (стандартна NavigationToolbar, необов'язкова);
    * наведення курсора     — підказка з даними найближчої точки.

Масштаб, вибраний оператором, зберігається при періодичному
перемальовуванні графіка (наприклад, при оновленні спектру),
доки оператор не скине його подвійним кліком.

Використання (схема):

    self.interactor = PlotInteractor(canvas, ax, toolbar=toolbar,
                                     on_reset=self.plot)

    def plot(self):
        self.interactor.begin_replot()
        ax.clear()
        ax.plot(xs, ys)
        self.interactor.add_series(xs, ys, lambda i: f"{xs[i]}: {ys[i]}")
        self.interactor.end_replot()
        canvas.draw()
"""

import datetime
import math

import numpy as np
import matplotlib.dates as mdates

try:
    from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
except ImportError:  # старі версії matplotlib
    from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT


def make_toolbar(canvas, parent, coordinates=False):
    """Стандартна панель matplotlib: Home / Back / Forward / Pan / Zoom / Save."""
    toolbar = NavigationToolbar2QT(canvas, parent, coordinates=coordinates)
    # Прибираємо кнопку налаштування підграфіків — операторові вона не потрібна.
    for action in toolbar.actions():
        if action.text() in ("Subplots", "Customize"):
            toolbar.removeAction(action)
    return toolbar


def _to_numeric_x(xs):
    """Дати -> числа matplotlib; решта -> float."""
    if len(xs) == 0:
        return np.array([], dtype=float)
    first = xs[0]
    if isinstance(first, (datetime.datetime, datetime.date, np.datetime64)):
        return np.asarray(mdates.date2num(list(xs)), dtype=float)
    return np.asarray(xs, dtype=float)


class PlotInteractor:
    ZOOM_STEP = 1.25

    def __init__(self, canvas, ax, toolbar=None, on_reset=None,
                 keep_view_on_replot=True, max_distance_px=12):
        self.canvas = canvas
        self.ax = ax
        self.toolbar = toolbar
        self.on_reset = on_reset
        self.keep_view_on_replot = keep_view_on_replot
        self.max_distance_px = max_distance_px

        self._series = []       # [(x_num, y, text_func), ...]
        self._annot = None
        self._user_view = None  # (xlim, ylim), якщо оператор змінив масштаб

        canvas.mpl_connect("motion_notify_event", self._on_move)
        canvas.mpl_connect("scroll_event", self._on_scroll)
        canvas.mpl_connect("button_press_event", self._on_press)
        canvas.mpl_connect("button_release_event", self._on_release)
        canvas.mpl_connect("axes_leave_event", self._on_leave)

    # ------------------------------------------------------------------
    # Перемальовування
    # ------------------------------------------------------------------
    def begin_replot(self):
        """Викликати ПЕРЕД ax.clear()."""
        self._series = []
        self._annot = None  # ax.clear() видаляє анотацію разом з усім іншим

    def add_series(self, xs, ys, text_func):
        """
        xs, ys     — дані лінії (xs можуть бути datetime);
        text_func  — функція index -> текст підказки.
        """
        x_num = _to_numeric_x(xs)
        y = np.asarray(ys, dtype=float)
        n = min(len(x_num), len(y))
        if n:
            self._series.append((x_num[:n], y[:n], text_func))

    def end_replot(self):
        """Викликати ПІСЛЯ побудови графіка, ПЕРЕД canvas.draw()."""
        if self.keep_view_on_replot and self._user_view is not None:
            xlim, ylim = self._user_view
            self.ax.set_xlim(xlim)
            self.ax.set_ylim(ylim)
        if self.toolbar is not None:
            self.toolbar.update()  # очищає історію Back/Forward старого графіка

    def reset_view(self):
        """Повний вигляд (те саме, що подвійний клік)."""
        self._user_view = None
        if self.on_reset is not None:
            self.on_reset()
        else:
            self.ax.relim()
            self.ax.autoscale()
            self.canvas.draw_idle()

    # ------------------------------------------------------------------
    # Масштаб
    # ------------------------------------------------------------------
    def _remember_view(self):
        self._user_view = (self.ax.get_xlim(), self.ax.get_ylim())

    @staticmethod
    def _zoom_range(lo, hi, center, scale, log):
        if log:
            if lo <= 0 or hi <= 0 or center is None or center <= 0:
                return lo, hi
            lo, hi, center = math.log10(lo), math.log10(hi), math.log10(center)
            lo, hi = center - (center - lo) * scale, center + (hi - center) * scale
            return 10 ** lo, 10 ** hi
        return center - (center - lo) * scale, center + (hi - center) * scale

    def _on_scroll(self, event):
        if event.inaxes is not self.ax or event.xdata is None:
            return
        scale = 1 / self.ZOOM_STEP if event.button == "up" else self.ZOOM_STEP

        if event.key == "shift":
            lo, hi = self.ax.get_ylim()
            self.ax.set_ylim(self._zoom_range(
                lo, hi, event.ydata, scale, self.ax.get_yscale() == "log"))
        else:
            lo, hi = self.ax.get_xlim()
            self.ax.set_xlim(self._zoom_range(
                lo, hi, event.xdata, scale, self.ax.get_xscale() == "log"))

        self._remember_view()
        self.canvas.draw_idle()

    def _on_press(self, event):
        if event.dblclick and event.button == 1 and event.inaxes is self.ax:
            self.reset_view()

    def _on_release(self, event):
        # Після прямокутного zoom або панорами з панелі інструментів
        if self.toolbar is not None and getattr(self.toolbar, "mode", ""):
            self._remember_view()

    # ------------------------------------------------------------------
    # Hover
    # ------------------------------------------------------------------
    def _ensure_annot(self):
        # ax.clear() міг видалити стару анотацію — тоді створюємо нову
        if self._annot is None or self._annot not in self.ax.texts:
            self._annot = self.ax.annotate(
                "", xy=(0, 0), xytext=(12, 12), textcoords="offset points",
                bbox=dict(boxstyle="round,pad=0.3", fc="#fffbe6", ec="#999999", alpha=0.95),
                arrowprops=dict(arrowstyle="->", color="#666666"),
                fontsize=8, zorder=100,
            )
            self._annot.set_visible(False)
        return self._annot

    def _hide(self):
        if self._annot is not None and self._annot.get_visible():
            self._annot.set_visible(False)
            self.canvas.draw_idle()

    def _on_leave(self, _event):
        self._hide()

    def _on_move(self, event):
        if event.inaxes is not self.ax or not self._series:
            self._hide()
            return
        # Під час zoom/pan з панелі підказка заважає
        if self.toolbar is not None and getattr(self.toolbar, "mode", ""):
            self._hide()
            return

        best = None  # (distance, x, y, text_func, index)
        for x, y, text_func in self._series:
            with np.errstate(invalid="ignore", divide="ignore"):
                pix = self.ax.transData.transform(np.column_stack([x, y]))
            dist = np.hypot(pix[:, 0] - event.x, pix[:, 1] - event.y)
            if not np.isfinite(dist).any():
                continue
            i = int(np.nanargmin(dist))
            if best is None or dist[i] < best[0]:
                best = (dist[i], x[i], y[i], text_func, i)

        if best is None or best[0] > self.max_distance_px:
            self._hide()
            return

        _, x, y, text_func, i = best
        try:
            text = text_func(i)
        except Exception:
            text = f"{y:g}"

        annot = self._ensure_annot()
        annot.xy = (x, y)
        annot.set_text(text)

        # Біля правого краю підказку переносимо ліворуч від точки
        right = self.ax.bbox.x1
        annot.set_position((-12, 12) if event.x > right - 120 else (12, 12))
        annot.set_horizontalalignment("right" if event.x > right - 120 else "left")

        annot.set_visible(True)
        self.canvas.draw_idle()
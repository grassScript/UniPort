"""UniPort 2.0 — извлечение ресурсов Unity (GTK3)"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Callable
import json
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Gio", "2.0")

from gi.repository import Gtk, GLib, Gdk, Gio, Pango

from unity_decompile import decompile_unity_file


# =====================================================================
#  Константы и настройки
# =====================================================================

APP_ID = "org.uniport.app"
APP_NAME = "UniPort"
APP_VERSION = "2.0"
CONFIG_DIR = Path.home() / ".config" / "uniport"
CONFIG_FILE = CONFIG_DIR / "config.json"

UNITY_PATTERNS = (
    "*.assets", "*.resS", "*.resource",
    "*.sharedAssets", "*.bundle",
    "*.unity3d", "*.apk", "level*",
)


@dataclass
class Settings:
    last_folder: str = ""
    auto_open: bool = True
    notify: bool = True
    save_log: bool = False

    @classmethod
    def load(cls) -> "Settings":
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            return cls(**{k: v for k, v in data.items()
                          if k in cls.__dataclass_fields__})
        except Exception:
            return cls()

    def save(self) -> None:
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(
                json.dumps(asdict(self), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass


def format_size(n: int) -> str:
    size = float(n)
    for unit in ("Б", "КБ", "МБ", "ГБ", "ТБ"):
        if size < 1024:
            return f"{size:.1f} {unit}" if unit != "Б" else f"{int(size)} {unit}"
        size /= 1024
    return f"{size:.1f} ПБ"


def detect_level(message: str) -> str:
    m = message.lower()
    if any(k in m for k in ("error", "failed", "exception",
                            "ошибка", "не удалось")):
        return "error"
    if any(k in m for k in ("warn", "warning", "предупрежд")):
        return "warn"
    if any(k in m for k in ("ok", "done", "success", "готово",
                            "извлечено", "успешно", "extracted")):
        return "ok"
    return "info"


# =====================================================================
#  CSS
# =====================================================================

CSS = """
window {
    background: #0e1016;
    color: #e8eaf0;
}

headerbar {
    background: linear-gradient(180deg, #1c2030 0%, #171a24 100%);
    color: #ffffff;
    border-bottom: 1px solid #262a37;
    min-height: 56px;
    padding: 0 10px;
}

/* Кнопки управления окном не должны выглядеть как обычные кнопки приложения. */
headerbar button.titlebutton {
    background: transparent;
    color: #aeb6c9;
    border: none;
    box-shadow: none;
    padding: 0;
    min-width: 32px;
    min-height: 32px;
    border-radius: 8px;
}

headerbar button.titlebutton:hover {
    background: #303647;
    color: #ffffff;
    border: none;
    box-shadow: none;
}

headerbar button.titlebutton:active {
    background: #242a38;
}

headerbar button.titlebutton.close:hover {
    background: #542b32;
    color: #ffaaaa;
}

headerbar button.titlebutton image {
    color: inherit;
}

headerbar menubutton > button {
    background: transparent;
    border: none;
    box-shadow: none;
    padding: 4px 8px;
    min-width: 32px;
    min-height: 32px;
}

headerbar menubutton > button:hover {
    background: #303647;
    border: none;
    box-shadow: none;
}

.menu-glyph {
    color: #b9c3d5;
    font-size: 22px;
    font-weight: 700;
}

/* Собственные символы управления окном: не зависят от набора GTK-иконок. */
headerbar box.window-controls {
    background: transparent;
    border: none;
    padding: 0;
}

headerbar button.window-control {
    background: transparent;
    color: #e8eaf0;
    border: none;
    box-shadow: none;
    border-radius: 8px;
    min-width: 34px;
    min-height: 34px;
    padding: 0;
    font-size: 19px;
    font-weight: 400;
}

headerbar button.window-control:hover {
    background: #303647;
    color: #ffffff;
    border: none;
    box-shadow: none;
}

headerbar button.window-control:active {
    background: #242a38;
}

headerbar button.window-control.close:hover {
    background: #542b32;
    color: #ffaaaa;
}

button.remove-file-button {
    background: transparent;
    color: #8b93a7;
    border: none;
    box-shadow: none;
    padding: 0;
    min-width: 30px;
    min-height: 30px;
    border-radius: 7px;
}

button.remove-file-button label {
    color: inherit;
    font-size: 20px;
    font-weight: 600;
}

button.remove-file-button:hover {
    background: #48262d;
    color: #ff9999;
    border: none;
    box-shadow: none;
}

button.remove-file-button:active {
    background: #5a2d35;
}

.title {
    font-size: 19px;
    font-weight: 700;
    color: #ffffff;
}

.subtitle {
    color: #8b93a7;
    font-size: 11px;
    font-weight: 500;
}

.frame {
    background: #161a24;
    border: 1px solid #242938;
    border-radius: 14px;
}

.card-title {
    color: #f5f6fa;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.4px;
}

.description {
    color: #8b93a7;
    font-size: 11px;
}

.dim-label {
    color: #7c8397;
    font-size: 11px;
}

button {
    background: #252a38;
    color: #e8eaf0;
    border: 1px solid #343b4d;
    border-radius: 8px;
    padding: 8px 14px;
    transition: 150ms ease;
}

button:hover {
    background: #2f3646;
    border-color: #424a60;
}

button:active {
    background: #1f2430;
}

button:disabled {
    color: #5a6072;
    background: #1a1d27;
    border-color: #262a37;
}

button.suggested-action {
    background: linear-gradient(180deg, #8a6df5 0%, #6c4eea 100%);
    color: white;
    border: none;
    font-weight: 700;
    padding: 11px 22px;
    box-shadow: 0 3px 12px rgba(118, 87, 237, 0.28);
}

button.suggested-action:hover {
    background: linear-gradient(180deg, #9a80ff 0%, #7c5ef0 100%);
    box-shadow: 0 4px 16px rgba(118, 87, 237, 0.42);
}

button.destructive-action {
    background: #3a1e22;
    border-color: #5a2a30;
    color: #ff8a8a;
}

button.destructive-action:hover {
    background: #4a252a;
    border-color: #7a3640;
}

textview {
    background: #0c0e14;
    color: #b9c3d5;
    font-family: "JetBrains Mono", "Fira Code", Monospace;
    font-size: 10pt;
}

textview text {
    background: #0c0e14;
    color: #b9c3d5;
}

label {
    color: #e8eaf0;
}

progressbar trough {
    background: #1e2230;
    border-radius: 10px;
    min-height: 10px;
}

progressbar progress {
    background: linear-gradient(90deg, #7657ed 0%, #987fff 100%);
    border-radius: 10px;
    min-height: 10px;
}

spinner {
    color: #987fff;
}

expander {
    color: #b9c3d5;
}

list {
    background: #0e1016;
}

list row {
    background: #14171f;
    border-radius: 8px;
    margin-bottom: 4px;
    border: 1px solid #232838;
}

list row:hover {
    background: #1a1e2a;
    border-color: #2e3446;
}

.drop-zone {
    background: #141821;
    border: 2px dashed #2e3547;
    border-radius: 14px;
    transition: 200ms ease;
}

.drop-zone-hover {
    background: #1c2030;
    border-color: #7657ed;
}

.drop-zone-title {
    color: #e8eaf0;
    font-size: 14px;
    font-weight: 600;
}

.drop-zone-hint {
    color: #7c8397;
    font-size: 11px;
    font-family: Monospace;
}

.file-list-title {
    color: #8b93a7;
    font-size: 11px;
    font-weight: 600;
}

.progress-label {
    color: #b9c3d5;
    font-size: 11px;
}

.progress-time {
    color: #7c8397;
    font-size: 11px;
    font-family: Monospace;
}

menubutton button {
    padding: 6px 10px;
}

.section-heading {
    color: #6d7490;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.4px;
}
"""


# =====================================================================
#  DropZone
# =====================================================================

class DropZone(Gtk.EventBox):
    def __init__(self,
                 on_drop: Callable[[list[Path]], None],
                 on_click: Callable[[], None]):
        super().__init__()
        self._on_drop_cb = on_drop
        self._on_click_cb = on_click

        self.set_visible_window(True)
        self.get_style_context().add_class("drop-zone")
        self.set_size_request(-1, 118)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_valign(Gtk.Align.CENTER)
        box.set_halign(Gtk.Align.CENTER)

        icon = Gtk.Image.new_from_icon_name(
            "document-open-symbolic", Gtk.IconSize.DIALOG
        )
        icon.set_pixel_size(46)
        box.pack_start(icon, False, False, 0)

        title = Gtk.Label(label="Перетащите файлы Unity сюда")
        title.get_style_context().add_class("drop-zone-title")
        box.pack_start(title, False, False, 0)

        hint = Gtk.Label(
            label=".assets · .bundle · .unity3d · .apk — или нажмите"
        )
        hint.get_style_context().add_class("drop-zone-hint")
        box.pack_start(hint, False, False, 0)

        self.add(box)

        self.drag_dest_set(
            Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY
        )
        self.drag_dest_add_uri_targets()
        self.connect("drag-data-received", self._on_drop_event)
        # В GTK 3 вход курсора в drop-зону обрабатывается через drag-motion.
        self.connect("drag-motion", self._on_drag_motion)
        self.connect("drag-leave", self._on_drag_leave)

        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._on_click_event)

    def _on_drag_motion(self, _widget, context, _x, _y, timestamp):
        # drag-motion — корректный GTK 3 сигнал вместо несуществующего drag-enter.
        self.get_style_context().add_class("drop-zone-hover")
        Gdk.drag_status(context, Gdk.DragAction.COPY, timestamp)
        return True

    def _on_drag_leave(self, *_):
        self.get_style_context().remove_class("drop-zone-hover")
        return False

    def _on_drop_event(self, _widget, context, _x, _y, data, _info, timestamp):
        self.get_style_context().remove_class("drop-zone-hover")
        paths: list[Path] = []

        for uri in data.get_uris() or []:
            try:
                path = Path(GLib.filename_from_uri(uri)[0])
            except (TypeError, ValueError, GLib.Error):
                continue

            if path.is_file():
                paths.append(path)
            elif path.is_dir():
                for file_path in path.iterdir():
                    if not file_path.is_file():
                        continue
                    if any(
                        file_path.match(pattern) or
                        (pattern.startswith("level") and
                         file_path.name.startswith("level"))
                        for pattern in UNITY_PATTERNS
                    ):
                        paths.append(file_path)

        if paths:
            self._on_drop_cb(paths)

        # Сообщаем GTK, что drop обработан (или отклонён).
        Gtk.drag_finish(context, bool(paths), False, timestamp)
        return True

    def _on_click_event(self, _w, event):
        if event.button == 1:
            self._on_click_cb()
        return True


# =====================================================================
#  Главное окно
# =====================================================================

class UniPortWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app)
        self.set_title(APP_NAME)
        self.set_default_size(820, 720)
        self.set_border_width(0)

        self.settings = Settings.load()
        self.files: list[Path] = []
        self._processing = False
        self._cancel_event = threading.Event()
        self._start_time = 0.0
        self._last_output_dir: Path | None = None

        self._install_css()
        self._build_header()

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(18)
        root.set_margin_bottom(16)
        root.set_margin_start(20)
        root.set_margin_end(20)
        self.add(root)

        self._build_intro(root)
        self._build_drop_zone(root)
        self._build_file_list(root)
        self._build_output_row(root)
        self._build_options(root)
        self._build_progress(root)
        self._build_actions(root)
        self._build_status(root)
        self._build_log(root)

        self._setup_actions()
        self._setup_shortcuts()

        self.append_log(f"{APP_NAME} {APP_VERSION} запущен", "ok")
        self.append_log(
            "Перетащите файлы Unity или нажмите Ctrl+O", "dim"
        )

    # ---------------------------------------------------------------

    def _install_css(self):
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS.encode())
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(),
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    def _build_header(self):
        header = Gtk.HeaderBar()
        # Оставляем родную панель GTK, но заменяем нечитаемые системные
        # символы на простые текстовые знаки, которые одинаково выглядят
        # независимо от темы иконок в Arch/KDE.
        header.set_show_close_button(False)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        title = Gtk.Label()
        title.set_markup(f"<b>{APP_NAME}</b>")
        title.get_style_context().add_class("title")
        subtitle = Gtk.Label(label="Unity Asset Extractor")
        subtitle.get_style_context().add_class("subtitle")
        title_box.pack_start(title, False, False, 0)
        title_box.pack_start(subtitle, False, False, 0)
        header.set_custom_title(title_box)

        menu = Gio.Menu()
        menu.append("Сохранить журнал", "win.save-log")
        menu.append("О программе", "win.about")
        menu.append("Выход", "win.quit")

        # Сначала добавляем блок оконных кнопок: он окажется у правого края.
        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        controls.get_style_context().add_class("window-controls")

        minimize_button = Gtk.Button(label="−")
        minimize_button.get_style_context().add_class("window-control")
        minimize_button.set_tooltip_text("Свернуть")
        minimize_button.set_relief(Gtk.ReliefStyle.NONE)
        minimize_button.connect("clicked", lambda *_: self.iconify())
        controls.pack_start(minimize_button, False, False, 0)

        self.maximize_button = Gtk.Button(label="□")
        self.maximize_button.get_style_context().add_class("window-control")
        self.maximize_button.set_tooltip_text("Развернуть / восстановить")
        self.maximize_button.set_relief(Gtk.ReliefStyle.NONE)
        self.maximize_button.connect("clicked", self._toggle_maximize)
        controls.pack_start(self.maximize_button, False, False, 0)

        close_button = Gtk.Button(label="×")
        close_button.get_style_context().add_class("window-control")
        close_button.get_style_context().add_class("close")
        close_button.set_tooltip_text("Закрыть")
        close_button.set_relief(Gtk.ReliefStyle.NONE)
        close_button.connect("clicked", lambda *_: self.close())
        controls.pack_start(close_button, False, False, 0)

        header.pack_end(controls)

        menu_button = Gtk.MenuButton()
        menu_button.set_menu_model(menu)
        # Текстовый знак вместо зависящей от темы иконки меню.
        menu_icon = Gtk.Label(label="⋮")
        menu_icon.get_style_context().add_class("menu-glyph")
        menu_button.add(menu_icon)
        menu_button.set_tooltip_text("Меню приложения")
        header.pack_end(menu_button)

        self.connect("window-state-event", self._on_window_state_event)
        self.set_titlebar(header)

    def _toggle_maximize(self, *_):
        if self.is_maximized():
            self.unmaximize()
        else:
            self.maximize()

    def _on_window_state_event(self, _window, event):
        maximized = bool(event.new_window_state & Gdk.WindowState.MAXIMIZED)
        self.maximize_button.set_label("❐" if maximized else "□")
        return False

    def _build_intro(self, parent):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)

        title = Gtk.Label(label="Извлечение ресурсов Unity")
        title.set_xalign(0)
        title.get_style_context().add_class("title")
        box.pack_start(title, False, False, 0)

        desc = Gtk.Label(
            label="Извлекайте текстуры, звуки, модели и другие ресурсы "
                  "из пакетов Unity в один клик."
        )
        desc.set_xalign(0)
        desc.set_line_wrap(True)
        desc.get_style_context().add_class("description")
        box.pack_start(desc, False, False, 0)

        parent.pack_start(box, False, False, 0)

    def _build_drop_zone(self, parent):
        self.drop_zone = DropZone(
            on_drop=self._on_files_dropped,
            on_click=self._open_file_dialog,
        )
        parent.pack_start(self.drop_zone, False, False, 0)

    def _build_file_list(self, parent):
        self.file_list_card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=8
        )
        parent.pack_start(self.file_list_card, False, False, 0)

        header_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=10
        )
        self.file_list_card.pack_start(header_row, False, False, 0)

        self.file_list_title = Gtk.Label(label="ФАЙЛЫ  (0)")
        self.file_list_title.set_xalign(0)
        self.file_list_title.get_style_context().add_class("file-list-title")
        header_row.pack_start(self.file_list_title, True, True, 0)

        clear_files = Gtk.Button(label="Убрать все")
        clear_files.connect("clicked", self._clear_files)
        header_row.pack_end(clear_files, False, False, 0)

        self.file_scrolled = Gtk.ScrolledWindow()
        self.file_scrolled.set_policy(
            Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC
        )
        self.file_scrolled.set_min_content_height(90)
        self.file_scrolled.set_max_content_height(180)
        self.file_list_card.pack_start(self.file_scrolled, False, False, 0)

        self.file_list = Gtk.ListBox()
        self.file_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.file_scrolled.add(self.file_list)

        self.file_list_card.set_no_show_all(True)
        self.file_list_card.hide()

    def _build_output_row(self, parent):
        card = self._create_card(parent, "02   Папка сохранения")

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        card.pack_start(row, False, False, 0)

        self.folder_chooser = Gtk.FileChooserButton(
            title="Выберите папку",
            action=Gtk.FileChooserAction.SELECT_FOLDER,
        )
        self.folder_chooser.set_hexpand(True)
        if self.settings.last_folder and Path(self.settings.last_folder).is_dir():
            try:
                self.folder_chooser.set_current_folder(self.settings.last_folder)
            except Exception:
                pass
        row.pack_start(self.folder_chooser, True, True, 0)

        self.open_folder_btn = Gtk.Button(label="Открыть")
        self.open_folder_btn.set_sensitive(False)
        self.open_folder_btn.set_tooltip_text("Открыть папку с результатами")
        self.open_folder_btn.connect(
            "clicked", self._on_open_folder_clicked
        )
        row.pack_start(self.open_folder_btn, False, False, 0)

    def _build_options(self, parent):
        expander = Gtk.Expander(label="Настройки")
        expander.set_expanded(False)
        parent.pack_start(expander, False, False, 0)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_top(10)
        box.set_margin_start(6)
        expander.add(box)

        self.opt_auto_open = Gtk.CheckButton(
            label="Открывать папку после извлечения"
        )
        self.opt_auto_open.set_active(self.settings.auto_open)
        box.pack_start(self.opt_auto_open, False, False, 0)

        self.opt_notify = Gtk.CheckButton(
            label="Показывать уведомление о завершении"
        )
        self.opt_notify.set_active(self.settings.notify)
        box.pack_start(self.opt_notify, False, False, 0)

        self.opt_save_log = Gtk.CheckButton(
            label="Сохранять журнал рядом с результатами"
        )
        self.opt_save_log.set_active(self.settings.save_log)
        box.pack_start(self.opt_save_log, False, False, 0)

    def _build_progress(self, parent):
        self.progress_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=6
        )
        parent.pack_start(self.progress_box, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.progress_box.pack_start(row, False, False, 0)

        self.progress_label = Gtk.Label(label="")
        self.progress_label.set_xalign(0)
        self.progress_label.get_style_context().add_class("progress-label")
        row.pack_start(self.progress_label, True, True, 0)

        self.progress_time = Gtk.Label(label="0:00")
        self.progress_time.get_style_context().add_class("progress-time")
        row.pack_start(self.progress_time, False, False, 0)

        self.cancel_button = Gtk.Button(label="Отменить")
        self.cancel_button.get_style_context().add_class("destructive-action")
        self.cancel_button.connect("clicked", self._on_cancel_clicked)
        row.pack_start(self.cancel_button, False, False, 0)

        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.set_show_text(False)
        self.progress_bar.set_fraction(0)
        self.progress_box.pack_start(self.progress_bar, False, False, 0)

        self.progress_box.set_no_show_all(True)
        self.progress_box.hide()

    def _build_actions(self, parent):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        parent.pack_start(row, False, False, 0)

        self.start_button = Gtk.Button(
            label="▶   Запустить извлечение"
        )
        self.start_button.get_style_context().add_class("suggested-action")
        self.start_button.set_tooltip_text("Ctrl+Enter")
        self.start_button.connect("clicked", self._on_start_clicked)
        row.pack_start(self.start_button, False, False, 0)

        self.add_button = Gtk.Button(label="Добавить файлы")
        self.add_button.set_tooltip_text("Ctrl+O")
        self.add_button.connect("clicked", lambda *_: self._open_file_dialog())
        row.pack_start(self.add_button, False, False, 0)

        self.clear_button = Gtk.Button(label="Очистить журнал")
        self.clear_button.set_tooltip_text("Ctrl+L")
        self.clear_button.connect(
            "clicked", lambda *_: self.log_buffer.set_text("")
        )
        row.pack_start(self.clear_button, False, False, 0)

        self.save_log_btn = Gtk.Button(label="Сохранить журнал")
        self.save_log_btn.set_tooltip_text("Ctrl+S")
        self.save_log_btn.connect("clicked", self._on_save_log_clicked)
        row.pack_end(self.save_log_btn, False, False, 0)

    def _build_status(self, parent):
        self.status_label = Gtk.Label(label="Готов к работе.")
        self.status_label.set_xalign(0)
        self.status_label.set_line_wrap(True)
        self.status_label.get_style_context().add_class("description")
        parent.pack_start(self.status_label, False, False, 0)

    def _build_log(self, parent):
        card = self._create_card(parent, "03   Журнал операций")
        card.set_vexpand(True)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC
        )
        scrolled.set_vexpand(True)
        card.pack_start(scrolled, True, True, 0)

        self.log_view = Gtk.TextView()
        self.log_view.set_editable(False)
        self.log_view.set_cursor_visible(False)
        self.log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.log_view.set_left_margin(8)
        self.log_view.set_right_margin(8)
        self.log_view.set_top_margin(8)
        self.log_view.set_bottom_margin(8)
        # Шрифт задаётся через CSS (textview { font-family / font-size }).
        scrolled.add(self.log_view)

        self.log_buffer = self.log_view.get_buffer()
        self.log_buffer.create_tag(
            "info", foreground="#b9c3d5"
        )
        self.log_buffer.create_tag(
            "ok", foreground="#4ade80", weight=Pango.Weight.BOLD
        )
        self.log_buffer.create_tag(
            "warn", foreground="#ffd166", weight=Pango.Weight.BOLD
        )
        self.log_buffer.create_tag(
            "error", foreground="#ff6b6b", weight=Pango.Weight.BOLD
        )
        self.log_buffer.create_tag(
            "dim", foreground="#6b7385", style=Pango.Style.ITALIC
        )
        self.log_buffer.create_tag(
            "time", foreground="#4d5466"
        )

    # ---------------------------------------------------------------

    def _create_card(self, parent, heading: str) -> Gtk.Box:
        frame = Gtk.Frame()
        frame.get_style_context().add_class("frame")
        parent.pack_start(frame, False, False, 0)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(16)
        box.set_margin_end(16)
        frame.add(box)

        label = Gtk.Label(label=heading)
        label.set_xalign(0)
        label.get_style_context().add_class("card-title")
        box.pack_start(label, False, False, 0)
        return box

    def _setup_actions(self):
        for name, cb in (
            ("about", lambda *_: self._show_about()),
            ("save-log", lambda *_: self._on_save_log_clicked(None)),
            ("quit", lambda *_: self.get_application().quit()),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", cb)
            self.add_action(action)

    def _setup_shortcuts(self):
        app = self.get_application()
        app.set_accels_for_action("win.about", ["F1"])
        app.set_accels_for_action("win.save-log", ["<Primary>s"])
        app.set_accels_for_action("win.quit", ["<Primary>q"])
        self.connect("key-press-event", self._on_key_press)

    def _on_key_press(self, _w, event):
        state = event.state & Gtk.accelerator_get_default_mod_mask()
        if state == Gdk.ModifierType.CONTROL_MASK:
            if event.keyval == Gdk.KEY_Return:
                self._on_start_clicked(None)
                return True
            if event.keyval == Gdk.KEY_o:
                self._open_file_dialog()
                return True
            if event.keyval == Gdk.KEY_l:
                self.log_buffer.set_text("")
                return True
        return False

    # ---------------------------------------------------------------

    def _open_file_dialog(self):
        if self._processing:
            return
        dialog = Gtk.FileChooserDialog(
            title="Выберите файлы Unity",
            transient_for=self,
            action=Gtk.FileChooserAction.OPEN,
        )
        dialog.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            "Добавить", Gtk.ResponseType.OK,
        )
        dialog.set_select_multiple(True)

        unity_filter = Gtk.FileFilter()
        unity_filter.set_name("Файлы Unity")
        for p in UNITY_PATTERNS:
            unity_filter.add_pattern(p)
        dialog.add_filter(unity_filter)

        all_filter = Gtk.FileFilter()
        all_filter.set_name("Все файлы")
        all_filter.add_pattern("*")
        dialog.add_filter(all_filter)
        dialog.set_filter(unity_filter)

        if dialog.run() == Gtk.ResponseType.OK:
            self._add_files([Path(p) for p in dialog.get_filenames()])
        dialog.destroy()

    def _on_files_dropped(self, paths: list[Path]):
        if self._processing:
            return
        self._add_files(paths)

    def _add_files(self, paths: list[Path]):
        added = 0
        for path in paths:
            if path in self.files or not path.is_file():
                continue
            self.files.append(path)
            self._append_file_row(path)
            added += 1

        if added:
            self.append_log(
                f"Добавлено файлов: {added} (всего: {len(self.files)})"
            )
            self.set_status(
                f"Готов к извлечению {len(self.files)} файл(ов)."
            )
            self._update_file_ui()

    def _append_file_row(self, path: Path):
        row = Gtk.ListBoxRow()
        row.set_selectable(False)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.set_margin_top(6)
        box.set_margin_bottom(6)
        box.set_margin_start(10)
        box.set_margin_end(10)
        row.add(box)

        icon = Gtk.Image.new_from_icon_name(
            "text-x-generic-symbolic", Gtk.IconSize.BUTTON
        )
        box.pack_start(icon, False, False, 0)

        name = Gtk.Label(label=path.name)
        name.set_xalign(0)
        name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        name.set_tooltip_text(str(path))
        box.pack_start(name, True, True, 0)

        try:
            size = format_size(path.stat().st_size)
        except OSError:
            size = "?"
        size_label = Gtk.Label(label=size)
        size_label.get_style_context().add_class("dim-label")
        box.pack_start(size_label, False, False, 0)

        # Символ × отображается независимо от установленной темы иконок GTK.
        remove = Gtk.Button(label="×")
        remove.get_style_context().add_class("remove-file-button")
        remove.set_relief(Gtk.ReliefStyle.NONE)
        remove.set_tooltip_text("Убрать файл из списка")
        remove.connect(
            "clicked", lambda *_: self._remove_file(path, row)
        )
        box.pack_start(remove, False, False, 0)

        self.file_list.add(row)
        row.show_all()

    def _remove_file(self, path: Path, row: Gtk.ListBoxRow):
        if path in self.files:
            self.files.remove(path)
        self.file_list.remove(row)
        self._update_file_ui()

    def _clear_files(self, *_):
        for child in self.file_list.get_children():
            self.file_list.remove(child)
        self.files.clear()
        self._update_file_ui()

    def _update_file_ui(self):
        count = len(self.files)
        self.file_list_title.set_text(f"ФАЙЛЫ  ({count})")
        if count:
            self.file_list_card.show_all()
        else:
            self.file_list_card.hide()

    # ---------------------------------------------------------------

    def append_log(self, message: str, level: str | None = None):
        if level is None:
            level = detect_level(message)
        timestamp = time.strftime("%H:%M:%S")
        end = self.log_buffer.get_end_iter()
        self.log_buffer.insert_with_tags_by_name(end, f"{timestamp}  ", "time")
        end = self.log_buffer.get_end_iter()
        self.log_buffer.insert_with_tags_by_name(
            end, message + "\n", level
        )
        mark = self.log_buffer.create_mark(
            None, self.log_buffer.get_end_iter(), False
        )
        self.log_view.scroll_to_mark(mark, 0, True, 0, 1)
        return False

    def set_status(self, message: str):
        self.status_label.set_text(message)
        return False

    def _set_busy(self, busy: bool):
        self._processing = busy
        for w in (self.start_button, self.add_button, self.folder_chooser):
            w.set_sensitive(not busy)
        self.drop_zone.set_sensitive(not busy)

    # ---------------------------------------------------------------

    def _on_start_clicked(self, *_):
        if self._processing:
            return

        if not self.files:
            self.set_status("Сначала добавьте хотя бы один файл.")
            self.append_log("Нет входных файлов.", "warn")
            return

        folder = self.folder_chooser.get_filename()
        output_root = Path(folder) if folder else None
        if output_root:
            self.settings.last_folder = str(output_root)
            self.settings.save()

        self._cancel_event.clear()
        self._set_busy(True)
        self._start_time = time.time()
        self._show_progress(True)
        self.progress_bar.set_fraction(0)
        self.progress_label.set_text("Подготовка...")
        self.progress_time.set_text("0:00")

        self.append_log(
            f"--- Начало обработки {len(self.files)} файл(ов) ---", "info"
        )

        threading.Thread(
            target=self._run_extraction,
            args=(list(self.files), output_root),
            daemon=True,
        ).start()

        GLib.timeout_add(200, self._tick_progress)

    def _show_progress(self, show: bool):
        if show:
            self.progress_box.show_all()
        else:
            self.progress_box.hide()

    def _tick_progress(self):
        if not self._processing:
            return False
        elapsed = int(time.time() - self._start_time)
        self.progress_time.set_text(
            f"{elapsed // 60}:{elapsed % 60:02d}"
        )
        return True

    def _on_cancel_clicked(self, *_):
        if not self._processing:
            return
        self._cancel_event.set()
        self.cancel_button.set_sensitive(False)
        self.append_log("Запрошена отмена...", "warn")
        self.set_status("Отмена после текущего файла...")

    # ---------------------------------------------------------------

    def _run_extraction(self, files: list[Path], output_root: Path | None):
        total = 0
        results = []
        try:
            for idx, path in enumerate(files):
                if self._cancel_event.is_set():
                    GLib.idle_add(
                        self._on_finished,
                        total, results, True,
                    )
                    return

                if output_root and len(files) > 1:
                    out_dir = output_root / path.stem
                elif output_root:
                    out_dir = output_root
                else:
                    out_dir = path.parent / f"{path.stem}_extracted"

                try:
                    out_dir.mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    results.append((path, out_dir, 0, str(exc)))
                    GLib.idle_add(
                        self.append_log,
                        f"[ERROR] {path.name}: {exc}", "error",
                    )
                    continue

                GLib.idle_add(
                    self._on_file_start, idx, len(files), path
                )

                try:
                    count = decompile_unity_file(
                        path, out_dir,
                        on_log=lambda msg: GLib.idle_add(
                            self.append_log, str(msg), None
                        ),
                    )
                    total += count
                    results.append((path, out_dir, count, None))
                    GLib.idle_add(
                        self.append_log,
                        f"[OK] {path.name}: извлечено {count}",
                        "ok",
                    )
                except Exception as exc:
                    results.append((path, out_dir, 0, str(exc)))
                    GLib.idle_add(
                        self.append_log,
                        f"[ERROR] {path.name}: {exc}", "error",
                    )

                GLib.idle_add(
                    self._on_file_done, idx + 1, len(files)
                )

            GLib.idle_add(
                self._on_finished, total, results, False,
            )
        except Exception as exc:
            GLib.idle_add(
                self.append_log,
                f"[FATAL] {exc}", "error",
            )
            GLib.idle_add(
                self._on_finished, total, results, False,
            )

    def _on_file_start(self, idx, total, path):
        self.progress_bar.set_fraction(idx / total)
        self.progress_label.set_text(
            f"Обработка: {path.name}  ({idx + 1}/{total})"
        )
        return False

    def _on_file_done(self, done, total):
        self.progress_bar.set_fraction(done / total)
        return False

    def _on_finished(self, total, results, cancelled):
        self._set_busy(False)
        self._show_progress(False)

        elapsed = int(time.time() - self._start_time)
        time_str = f"{elapsed // 60}:{elapsed % 60:02d}"

        success = sum(1 for r in results if r[3] is None)
        failed = len(results) - success

        if cancelled:
            msg = (f"Отменено. Успешно: {success}, "
                   f"ошибок: {failed}, объектов: {total}")
            self.set_status(msg)
            self.append_log(msg, "warn")
        elif failed == 0:
            msg = (f"Готово за {time_str}. Файлов: {success}, "
                   f"извлечено объектов: {total}")
            self.set_status(msg)
            self.append_log(msg, "ok")
        else:
            msg = (f"Завершено с ошибками за {time_str}. "
                   f"Успешно: {success}, ошибок: {failed}, "
                   f"объектов: {total}")
            self.set_status(msg)
            self.append_log(msg, "warn")

        # последняя выходная папка
        if results:
            self._last_output_dir = results[-1][1]
            self.open_folder_btn.set_sensitive(
                self._last_output_dir.exists()
            )

        # сохранить лог?
        if self.settings.save_log and results:
            self._auto_save_log(results[-1][1])

        # уведомление
        if self.settings.notify and not cancelled and success:
            self._send_notification(total, failed)

        # автооткрытие
        if (self.settings.auto_open and not cancelled
                and self._last_output_dir):
            self._open_folder(self._last_output_dir)

        return False

    def _send_notification(self, total, failed):
        try:
            notif = Gio.Notification.new(
                "UniPort — извлечение завершено"
            )
            body = f"Извлечено объектов: {total}"
            if failed:
                body += f" (с ошибками: {failed})"
            notif.set_body(body)
            notif.set_icon(
                Gio.ThemedIcon.new("applications-utilities")
            )
            self.get_application().send_notification(None, notif)
        except Exception:
            pass

    def _auto_save_log(self, output_dir: Path):
        try:
            log_file = output_dir / "uniport.log"
            start = self.log_buffer.get_start_iter()
            end = self.log_buffer.get_end_iter()
            text = self.log_buffer.get_text(start, end, True)
            log_file.write_text(text, encoding="utf-8")
            self.append_log(f"Журнал сохранён: {log_file}", "ok")
        except Exception as exc:
            self.append_log(f"Не удалось сохранить журнал: {exc}", "error")

    # ---------------------------------------------------------------

    def _on_open_folder_clicked(self, *_):
        if self._last_output_dir:
            self._open_folder(self._last_output_dir)

    def _open_folder(self, path: Path):
        if not path.exists():
            return
        try:
            subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            self.append_log(f"Не удалось открыть папку: {exc}", "error")

    def _on_save_log_clicked(self, *_):
        dialog = Gtk.FileChooserDialog(
            title="Сохранить журнал",
            transient_for=self,
            action=Gtk.FileChooserAction.SAVE,
        )
        dialog.add_buttons(
            Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
            Gtk.STOCK_SAVE, Gtk.ResponseType.OK,
        )
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name("uniport.log")

        if dialog.run() == Gtk.ResponseType.OK:
            try:
                start = self.log_buffer.get_start_iter()
                end = self.log_buffer.get_end_iter()
                text = self.log_buffer.get_text(start, end, True)
                Path(dialog.get_filename()).write_text(
                    text, encoding="utf-8"
                )
                self.append_log(
                    f"Журнал сохранён: {dialog.get_filename()}", "ok"
                )
            except Exception as exc:
                self.append_log(
                    f"Ошибка сохранения: {exc}", "error"
                )
        dialog.destroy()

    def _show_about(self):
        about = Gtk.AboutDialog(transient_for=self, modal=True)
        about.set_program_name(APP_NAME)
        about.set_version(APP_VERSION)
        about.set_comments(
            "Извлечение и обработка ресурсов Unity"
        )
        about.set_license_type(Gtk.License.MIT_X11)
        about.set_logo_icon_name("applications-utilities")
        about.run()
        about.destroy()


# =====================================================================
#  Приложение
# =====================================================================

class UniPortApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.window: UniPortWindow | None = None

    def do_activate(self):
        if self.window is None:
            self.window = UniPortWindow(self)
        self.window.show_all()
        self.window.present()


def main() -> int:
    app = UniPortApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
    
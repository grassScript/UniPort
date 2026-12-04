import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
from pathlib import Path
from unity_decompile import decompile_unity_file

class UniPortWindow(Gtk.Window):
    def __init__(self):
        super().__init__(title="UniPort")
        self.set_default_size(500, 200)
        self.set_border_width(15)

        # Вертикальный контейнер для элементов
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.add(box)

        # Надпись и кнопка выбора папки с игрой
        label = Gtk.Label(label="Выбери папку с игрой на Unity:")
        label.set_xalign(0)
        box.pack_start(label, False, False, 0)

        self.folder_chooser = Gtk.FileChooserButton(
            title="Выбрать папку с игрой",
            action=Gtk.FileChooserAction.SELECT_FOLDER
        )
        box.pack_start(self.folder_chooser, False, False, 0)

        # Кнопка запуска
        self.start_btn = Gtk.Button(label="Начать декомпиляцию")
        self.start_btn.connect("clicked", self.on_start_clicked)
        box.pack_start(self.start_btn, False, False, 0)

        # Статус внизу
        self.status_label = Gtk.Label(label="Ожидание выбора папки...")
        box.pack_start(self.status_label, False, False, 0)

    def on_start_clicked(self, widget):
        folder = self.folder_chooser.get_filename()
        if not folder:
            self.status_label.set_text("Сначала выбери папку с игрой!")
            return

        apk_files = list(Path(folder).glob("*.apk"))
        if len(apk_files) == 0:
            self.status_label.set_text("Ошибка: .apk файл не найден в папке")
            return
        if len(apk_files) > 1:
            self.status_label.set_text(f"Ошибка: найдено {len(apk_files)} .apk файлов, ожидался ровно один")
            return

        self.status_label.set_text("Декомпиляция...")
        output = Path(folder) / "_decompiled"
        count = decompile_unity_file(apk_files[0], output)
        self.status_label.set_text(f"Готово. Извлечено объектов: {count} -> {output}")

win = UniPortWindow()
win.connect("destroy", Gtk.main_quit)
win.show_all()
Gtk.main()
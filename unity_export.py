"""Экспорт и экспериментальная конвертация Unity-сборок.

Экспортёр копирует уже готовые Windows-сборки Unity (.exe + *_Data).
Также есть экспериментальная функция apk_to_windows, которая пытается
пересобрать Android APK в Windows-серверную заготовку из того, что есть
внутри APK (ресурсы assets/bin/Data, манифест, иконка). Это прототип:
полноценная рабочая игра под Windows получить так нельзя — для этого
нужен исходный проект и перекомпиляция в Unity Editor. Результат — только
заготовка с извлечёнными ресурсами.
"""

from __future__ import annotations

import shutil
import zipfile
import re
from pathlib import Path


class ExportError(RuntimeError):
    """Ошибка, при которой экспорт нельзя безопасно завершить."""


# ---------------------------------------------------------------- Windows export

def _find_executables(path: Path) -> list[Path]:
    if path.is_file():
        return [path] if path.suffix.lower() == ".exe" else []
    return sorted(p for p in path.glob("*.exe") if p.is_file())


def export_unity_game(input_path: Path, output_dir: Path) -> Path:
    """Копирует полноценную Unity Windows-сборку в output_dir.

    Принимает .exe или папку с ровно одним .exe. Возвращает путь к
    экспортированному .exe. Исходник не изменяется.
    """
    input_path = Path(input_path).resolve()
    output_dir = Path(output_dir).resolve()

    if not input_path.exists():
        raise ExportError(f"Файл или папка не найдены: {input_path}")
    if input_path.suffix.lower() == ".apk":
        raise ExportError(
            "APK нельзя экспортировать в Windows .exe напрямую: это Android-"
            "сборка с .so runtime. Используйте apk_to_windows для экспериментальной "
            "конвертации или укажите исходную Windows-сборку (.exe + *_Data)."
        )

    executables = _find_executables(input_path)
    if len(executables) != 1:
        raise ExportError(
            f"Ожидался ровно один .exe, найдено: {len(executables)}"
        )

    exe = executables[0]
    build_dir = exe.parent
    data_dir = build_dir / f"{exe.stem}_Data"
    if not data_dir.is_dir():
        raise ExportError(
            f"Не найдена папка {data_dir.name}. Это не полноценная Unity Windows-сборка."
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / build_dir.name
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(build_dir, destination)

    exported_exe = destination / exe.name
    if not exported_exe.is_file():
        raise ExportError("Не удалось скопировать .exe сборку")
    return exported_exe


# --------------------------------------------------------------- APK -> Windows (experimental)

def _utf16_strings(data: bytes) -> list[str]:
    """Вытащить читаемые UTF-16-LE строки из бинарного AndroidManifest."""
    results: list[str] = []
    for chunk in re.findall(rb"(?:[\x20-\x7e]\x00){3,}", data):
        try:
            s = chunk.decode("utf-16-le")
        except UnicodeDecodeError:
            continue
        if any(c.isalnum() for c in s):
            results.append(s)
    return results


def apk_to_windows(apk_path: Path, output_dir: Path) -> Path:
    """Экспериментальная конвертация Unity APK в Windows-заготовку.

    Извлекает из APK:
    * ресурсы Unity (assets/bin/Data) — копируются как *_Data папка,
    * название пакета и главную активность из AndroidManifest,
    * иконку (если есть).

    Создаёт заглушку .exe (batch-скрипт с иконкой не требуется), которая
    сообщает, что полноценная конвертация невозможна без Unity Editor.

    shortcut: не генерирует настоящий UnityPlayer.dll / .exe — это требует
    исходников и компиляции. Результат — экспериментальная заготовка.
    """
    apk_path = Path(apk_path).resolve()
    output_dir = Path(output_dir).resolve()

    if not apk_path.is_file() or apk_path.suffix.lower() != ".apk":
        raise ExportError(f"Необходим .apk файл: {apk_path}")

    output_dir.mkdir(parents=True, exist_ok=True)

    package_name = "UnknownGame"
    main_activity = ""
    with zipfile.ZipFile(apk_path) as zf:
        names = zf.namelist()

        # --- Читаем манифест (package + main activity)
        manifest_bytes = zf.read("AndroidManifest.xml")
        strings = _utf16_strings(manifest_bytes)
        for s in strings:
            if re.fullmatch(r"[a-zA-Z0-9_.]+", s) and s.count(".") >= 2:
                package_name = s
                break
        for s in strings:
            if "UnityPlayer" in s or "UnityActivity" in s:
                main_activity = s
                break

        # --- Папка с ресурсами Unity внутри APK
        data_dir_in_apk = "assets/bin/Data"
        data_files = [n for n in names if n.startswith(data_dir_in_apk + "/")]
        if not data_files:
            raise ExportError(
                f"В .apk нет Unity ресурсов ({data_dir_in_apk}/): не Unity игра."
            )

        # Имя игры на основе пакета
        game_name = package_name.split(".")[-1] or "UnityGame"
        safe_name = re.sub(r"[^A-Za-z0-9_]", "_", game_name)

        # Выходная папка Windows-сборки
        win_dir = output_dir / f"{safe_name}_Data"
        if win_dir.exists():
            shutil.rmtree(win_dir)
        win_dir.mkdir(parents=True, exist_ok=True)

        # Копируем ресурсы Unity (без managed dll — это Android/.NET, не Windows)
        copied = 0
        for n in data_files:
            rel_path = n[len(data_dir_in_apk) + 1:]
            dst = win_dir / rel_path
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(zf.read(n))
            copied += 1

        # Иконка из res (ищем png)
        icon_src = None
        for n in names:
            if n.startswith("res/") and n.lower().endswith(".png"):
                icon_src = n
                break
        if icon_src:
            (win_dir / "icon.png").write_bytes(zf.read(icon_src))

        # Инфо-файл о конвертации
        info = win_dir / "_APK_TO_WINDOWS_INFO.txt"
        info.write_text(
            f"Экспериментальная конвертация APK -> Windows\n"
            f"Исходный APK: {apk_path.name}\n"
            f"Пакет: {package_name}\n"
            f"Главная активность: {main_activity or '(не найдена)'}\n"
            f"Извлечено ресурсов Unity: {copied}\n"
            f"\nВНИМАНИЕ: это не полноценная Windows-игра.\n"
            f"APK содержит Android runtime (.so), а Windows Unity requires UnityPlayer.dll.\n"
            f"Чтобы получить рабочую .exe, нужно открыть проект в Unity Editor и "
            f"собрать под Windows.\n",
            encoding="utf-8",
        )

    # Заглушка .exe (Windows batch-скрипт) — запускает info-файл
    exe_stub = output_dir / f"{safe_name}.exe"
    if exe_stub.exists():
        exe_stub.unlink()
    exe_stub.write_text(
        f"@echo off\n"
        f"echo Запуск Unity игры из APK (экспериментальная заготовка)\n"
        f"echo Полноценная конвертация APK -> Windows.exe невозможна без Unity Editor.\n"
        f"Ресурсы извлечены в: {win_dir}\n"
        f"pause\n",
        encoding="utf-8",
    )

    return exe_stub


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("Использование: python unity_export.py <build.exe|папка|.apk> <папка_вывода>")
        return 1
    input_path = Path(argv[1])
    output_dir = Path(argv[2])
    try:
        if input_path.suffix.lower() == ".apk":
            exported = apk_to_windows(input_path, output_dir)
        else:
            exported = export_unity_game(input_path, output_dir)
    except ExportError as exc:
        print(f"Ошибка экспорта: {exc}")
        return 1
    print(f"Готово. Экспортировано: {exported}")
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv))

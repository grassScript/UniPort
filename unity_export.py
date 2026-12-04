"""Экспорт готовой Unity Windows-сборки.

Экспортёр не превращает Android APK в Windows игру: APK содержит Android
runtime (.so), а Windows Unity-сборке нужны UnityPlayer.dll и *_Data.
"""

from __future__ import annotations

import shutil
from pathlib import Path


class ExportError(RuntimeError):
    """Ошибка, при которой экспорт нельзя безопасно завершить."""


def _find_executables(path: Path) -> list[Path]:
    if path.is_file():
        return [path] if path.suffix.lower() == ".exe" else []
    return sorted(p for p in path.glob("*.exe") if p.is_file())


def export_unity_game(input_path: Path, output_dir: Path) -> Path:
    """Копирует полноценную Unity Windows-сборку в output_dir.

    Принимает .exe или папку, содержащую ровно один .exe. Возвращает путь к
    экспортированному exe. Исходные файлы не изменяются.
    """
    input_path = Path(input_path).resolve()
    output_dir = Path(output_dir).resolve()

    if not input_path.exists():
        raise ExportError(f"Файл или папка не найдены: {input_path}")
    if input_path.suffix.lower() == ".apk":
        raise ExportError(
            "APK нельзя экспортировать в Windows .exe: это Android-сборка с "
            ".so runtime. Нужен исходный Windows Unity build с UnityPlayer.dll."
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


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("Использование: python unity_export.py <build.exe|папка> <папка_вывода>")
        return 1
    try:
        exported = export_unity_game(Path(argv[1]), Path(argv[2]))
    except ExportError as exc:
        print(f"Ошибка экспорта: {exc}")
        return 1
    print(f"Готово. Windows Unity-сборка экспортирована: {exported}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv))

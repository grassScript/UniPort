"""Простой прототипный движок для декомпиляции Unity файлов на ПК.

Использует UnityPy — читает .assets / .resS / level файлы Unity и вытаскивает
текстуры, аудио, шрифты, скрипты (TextAsset) и другие объекты в отдельную папку.

shortcut: не восстанавливает исходный C# код (il2cpp/IL2CPP дамп не входит в
прототип), только извлекает встроенные ассеты. Для получения кода нужен отдельный
инструмент вроде Il2CppDumper/dnSpy.
"""

import sys
from pathlib import Path

try:
    import UnityPy
except ImportError as exc:
    raise SystemExit(
        "UnityPy не установлен. Установите: pip install UnityPy"
    ) from exc


def decompile_unity_file(input_path: Path, output_dir: Path) -> int:
    """Разбирает один Unity файл и сохраняет извлечённые ассеты в output_dir.

    Возвращает количество извлечённых объектов.
    """
    env = UnityPy.load(str(input_path))
    output_dir.mkdir(parents=True, exist_ok=True)

    extracted = 0
    for path, obj in env.container.items():
        if obj.type.name in {"Texture2D", "Sprite", "AudioClip", "Font", "TextAsset", "MovieTexture"}:
            data = obj.read()
            # Имя файла: путь внутри ассета + расширение по типу объекта
            out_name = data.name or f"{obj.path_id}"
            out_path = output_dir / f"{out_name}.bin"

            if obj.type.name == "Texture2D":
                out_path = output_dir / f"{out_name}.png"
                data.image.save(out_path)
            elif obj.type.name == "Sprite":
                out_path = output_dir / f"{out_name}.png"
                data.image.save(out_path)
            elif obj.type.name == "AudioClip":
                out_path = output_dir / f"{out_name}.wav"
                # AudioClip.sample_data — сырые сэмплы; сохраняем как есть для прототипа
                out_path.write_bytes(data.sample_data.tobytes() if hasattr(data.sample_data, "tobytes") else bytes(data.sample_data))
            elif obj.type.name == "Font":
                out_path = output_dir / f"{out_name}.ttf"
                out_path.write_bytes(data.font_data)
            elif obj.type.name == "TextAsset":
                out_path = output_dir / f"{out_name}.bytes"
                out_path.write_bytes(data.script.encode("utf-8") if isinstance(data.script, str) else data.script)
            else:
                out_path.write_bytes(getattr(data, "m_Script", b"") or b"")

            extracted += 1

    return extracted


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("Использование: python unity_decompile.py <входной_файл> <папка_вывода>")
        return 1

    input_path = Path(argv[1])
    output_dir = Path(argv[2])

    if not input_path.is_file():
        print(f"Файл не найден: {input_path}")
        return 1

    count = decompile_unity_file(input_path, output_dir)
    print(f"Готово. Извлечено объектов: {count} -> {output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

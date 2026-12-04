"""Простой прототипный движок для декомпиляции Unity файлов на ПК.

Использует UnityPy — читает .assets / .resS / level файлы Unity и вытаскивает
текстуры, аудио, шрифты, скрипты (TextAsset) и другие объекты в отдельную папку.

Также поддерживает .apk: распаковывает архив, склеивает разделённые
sharedassets*.assets.splitN части в целые файлы и декомпилирует каждый Unity
ресурс из assets/bin/Data.

shortcut: не восстанавливает исходный C# код (il2cpp/IL2CPP дамп не входит в
прототип), только извлекает встроенные ассеты. Для получения кода нужен отдельный
инструмент вроде Il2CppDumper/dnSpy.
"""

import sys
import zipfile
import tempfile
from pathlib import Path

try:
    import UnityPy
except ImportError as exc:
    raise SystemExit(
        "UnityPy не установлен. Установите: pip install UnityPy"
    ) from exc


def _extract_object(obj, data, output_dir: Path) -> int:
    """Сохраняет один прочитанный объект в output_dir. Возвращает 1 если сохранён."""
    out_name = getattr(data, "name", None) or f"{obj.path_id}"
    obj_type = type(data).__name__

    if obj_type in {"Texture2D", "Sprite"}:
        out_path = output_dir / f"{out_name}.png"
        data.image.save(out_path)
    elif obj_type == "AudioClip":
        out_path = output_dir / f"{out_name}.wav"
        audio = getattr(data, "m_AudioData", None)
        if audio is None:
            return 0
        out_path.write_bytes(audio.tobytes() if hasattr(audio, "tobytes") else bytes(audio))
    elif obj_type == "Font":
        out_path = output_dir / f"{out_name}.ttf"
        out_path.write_bytes(data.font_data)
    elif obj_type == "TextAsset":
        out_path = output_dir / f"{out_name}.bytes"
        script = data.script
        out_path.write_bytes(script.encode("utf-8") if isinstance(script, str) else script)
    else:
        return 0

    return 1


def _decompile_env(env, output_dir: Path) -> int:
    output_dir.mkdir(parents=True, exist_ok=True)
    extracted = 0
    for file_obj in env.files.values():
        if not hasattr(file_obj, "objects"):
            continue
        for obj in file_obj.objects.values():
            if obj.type.name not in {"Texture2D", "Sprite", "AudioClip", "Font", "TextAsset", "MovieTexture"}:
                continue
            try:
                data = obj.read()
                extracted += _extract_object(obj, data, output_dir)
            except Exception:
                continue
    return extracted


def decompile_unity_file(input_path: Path, output_dir: Path) -> int:
    """Разбирает один Unity файл (или .apk) и сохраняет извлечённые ассеты.

    Возвращает количество извлечённых объектов.
    """
    input_path = Path(input_path)
    output_dir = Path(output_dir)

    if input_path.suffix.lower() == ".apk":
        return _decompile_apk(input_path, output_dir)

    env = UnityPy.load(str(input_path))
    return _decompile_env(env, output_dir)


def _decompile_apk(apk_path: Path, output_dir: Path) -> int:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if not apk_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {apk_path}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        with zipfile.ZipFile(apk_path) as zf:
            zf.extractall(tmp_path)

        data_dir = tmp_path / "assets" / "bin" / "Data"
        if not data_dir.is_dir():
            raise FileNotFoundError(
                f"В .apk нет папки assets/bin/Data (не Unity игра): {apk_path}"
            )

        total = 0

        # Собираем разделённые sharedassets*.assets.splitN части в целые файлы
        split_groups = {}
        for split_file in sorted(data_dir.glob("*.assets.split*")):
            # sharedassets0.assets.split0 -> base sharedassets0.assets, part 0
            base_name = split_file.name.rsplit(".split", 1)[0]
            part = int(split_file.name.rsplit(".split", 1)[1])
            split_groups.setdefault(base_name, []).append((part, split_file))

        for base_name, parts in split_groups.items():
            parts.sort(key=lambda p: p[0])
            merged = data_dir / base_name
            with merged.open("wb") as out:
                for _, part_file in parts:
                    out.write(part_file.read_bytes())
            env = UnityPy.load(str(merged))
            total += _decompile_env(env, output_dir)

        # Обычные Unity файлы (mainData, unity default resources и т.п.)
        for unity_file in sorted(data_dir.iterdir()):
            if unity_file.name.endswith(".assets") or unity_file.name == "mainData" or "resources" in unity_file.name.lower():
                if unity_file.name.endswith(".assets") and any(
                    unity_file.name == base for base in split_groups
                ):
                    continue  # уже обработаны выше из split-частей
                try:
                    env = UnityPy.load(str(unity_file))
                    total += _decompile_env(env, output_dir)
                except Exception:
                    continue

    return total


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

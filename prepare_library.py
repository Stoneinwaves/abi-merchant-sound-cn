"""Build a local reference library from user-provided files, or generate a demo."""

import argparse
import ctypes
import json
import math
import shutil
import struct
import wave
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEST = ROOT / "音效库"


def write_library(groups, names, sources):
    if not groups:
        raise SystemExit("没有找到可用的参考样本。")
    if DEST.exists():
        raise SystemExit(f"请先备份并移走现有音效库：{DEST}")
    samples = DEST / "samples"
    samples.mkdir(parents=True)
    for filename, source in sources.items():
        target = samples / filename
        if isinstance(source, Path):
            shutil.copyfile(source, target)
        else:
            target.write_bytes(source)
    (DEST / "catalog.json").write_text(json.dumps(groups, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"{key}\t{name}\n" for key, name in sorted(names.items())]
    (DEST / "中文参考名.tsv").write_text("".join(lines), encoding="utf-8")
    print(f"{DEST} · {len(groups)} 组，{len(sources)} 个样本，{len(names)} 个中文参考名")


def simplified(name):
    buffer = ctypes.create_unicode_buffer(2 * len(name) + 1)
    convert = ctypes.windll.kernel32.LCMapStringEx
    if not convert("zh-TW", 0x02000000, name, -1, buffer, len(buffer), None, None, 0):
        raise OSError("Windows 无法完成简繁转换。")
    return buffer.value


def import_sources(builder, helper, localization):
    library = helper / "library"
    source_groups = json.loads((library / "groups.json").read_text(encoding="utf-8"))["groups"]
    items = json.loads((library / "merchant.json").read_text(encoding="utf-8"))["items"]
    translations = json.loads(localization.read_text(encoding="utf-8"))["UACommonItemTable"]["Name"]
    ogg = {path.stem.casefold(): path for path in (builder / "public" / "sounds").glob("*.ogg")}
    sound_groups = {}
    for item in items:
        sound_groups.setdefault(item["sound"].casefold(), []).append(item)
    event_keys = [(event.casefold(), group) for group in source_groups
                  for event in group["events"] if event.casefold().endswith("_up")]
    groups, names, sources = [], {}, {}
    for group_id, (event, group) in enumerate(event_keys, 1):
        rows = sound_groups.get(event, [])
        if not rows:
            continue
        samples = []
        for stem, path in (("pickup", ogg.get(event)), ("drop", ogg.get(event[:-3] + "_down"))):
            if path:
                filename = f"{group_id:02}_{stem}.ogg"
                sources[filename] = path
                samples.append({"file": filename, "phase": stem})
        for sample in group["sounds"]:
            kind = sample["kind"]
            path = library / sample["file"]
            if kind not in ("up", "down") or sample.get("disabled") or not path.is_file():
                continue
            stem = "pickup" if kind == "up" else "drop"
            filename = f"{group_id:02}_{stem}_helper_{len(samples)}.wav"
            sources[filename] = path
            samples.append({"file": filename, "phase": stem})
        if not samples:
            continue
        candidates = []
        for item in rows:
            key = item["id"]
            candidates.append({"id": key, "name": item["en"], "rarity": item["rarity"], "size": item["size"]})
            if name := translations.get(str(key)):
                names[key] = simplified(name)
        groups.append({"id": group_id, "items": candidates, "samples": samples})
    write_library(groups, names, sources)


def demo():
    from io import BytesIO

    sources = {}
    samples = []
    for phase, start, sweep in (("pickup", 480, 2600), ("drop", 1700, -3100)):
        filename = f"demo_{phase}.wav"
        samples.append({"file": filename, "phase": phase})
        data = BytesIO()
        with wave.open(data, "wb") as sound:
            sound.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            frames = bytearray()
            for index in range(4000):
                t = index / 16000
                envelope = math.sin(math.pi * index / 4000) ** 2
                value = 18000 * envelope * math.sin(2 * math.pi * (start * t + sweep * t * t / 2))
                frames.extend(struct.pack("<h", round(value)))
            sound.writeframes(frames)
        sources[filename] = data.getvalue()
    items = [{"id": 1, "name": "Demo Prism", "rarity": 6, "size": "1x1"},
             {"id": 2, "name": "Demo Sample", "rarity": 5, "size": "2x1"}]
    write_library([{"id": 1, "items": items, "samples": samples}], {1: "演示棱镜", 2: "演示样本"}, sources)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="Generate synthetic reference sounds")
    import_parser = commands.add_parser("import", help="Import local reference files")
    import_parser.add_argument("abi_merchant", type=Path)
    import_parser.add_argument("merchant_helper", type=Path)
    import_parser.add_argument("localization", type=Path)
    args = parser.parse_args()
    if args.command == "demo":
        demo()
    else:
        import_sources(args.abi_merchant, args.merchant_helper, args.localization)


if __name__ == "__main__":
    main()

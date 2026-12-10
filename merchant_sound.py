import io
import json
import math
import os
import queue
import sys
import threading
import tkinter as tk
import traceback
import winsound
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog

import numpy as np
import pyaudiowpatch as audio
import pystray
import soundfile as sf
from PIL import Image, ImageDraw
from scipy.fft import irfft, next_fast_len, rfft
from scipy.signal import resample_poly

from merchant_overlay import GOLD, GREEN, GRID_COLUMNS, MUTED, RED, MerchantOverlay


APP_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
VERSION = "2.2.1"
DATA_DIR = Path(getattr(sys, "_MEIPASS", APP_DIR)) / "音效库"
RATE = 16000
HOP = RATE // 10
CORE = RATE
LOOKAHEAD = RATE
LIVE_BLOCK = HOP * 3
MIN_SCORE = 0.57
MIN_MARGIN = 0.075
PHASES = {"pickup": "拿起", "drop": "放下", "custom": "自定义"}


@dataclass(frozen=True)
class Hit:
    group: str
    phase: str
    score: float
    offset: int


@dataclass(frozen=True)
class Event:
    hits: tuple[Hit, ...]
    paired: bool = False

    @property
    def best(self):
        return self.hits[0]

    @property
    def clear(self):
        return len(self.hits) == 1 or self.best.score - self.hits[1].score >= MIN_MARGIN


def prepare(rate, samples):
    samples = np.asarray(samples, dtype=np.float32)
    if samples.ndim == 2:
        samples = samples.mean(axis=1)
    samples = np.nan_to_num(samples, nan=0.0, posinf=0.0, neginf=0.0)
    if rate != RATE:
        divisor = math.gcd(rate, RATE)
        samples = resample_poly(samples, RATE // divisor, rate // divisor)
    return samples - 0.85 * np.concatenate((np.zeros(1, dtype=np.float32), samples[:-1])) if samples.size else samples


class Library:
    def __init__(self):
        self.catalog = json.loads((DATA_DIR / "catalog.json").read_text(encoding="utf8"))
        self.names = {}
        for line in (DATA_DIR / "中文参考名.tsv").read_text(encoding="utf8").splitlines():
            if line and not line.startswith("#"):
                item_id, name = line.split("\t", maxsplit=1)
                self.names[int(item_id)] = name
        self.groups = {str(group["id"]): group["items"] for group in self.catalog}
        self.samples = {}
        self.patterns = []
        self.rejected = []
        for group in self.catalog:
            for sample in group["samples"]:
                key = (str(group["id"]), sample["phase"])
                path = DATA_DIR / "samples" / sample["file"]
                self.add_pattern(path, key)
                self.samples.setdefault(key, path)
        for path in sorted((APP_DIR / "自定义音效").glob("*.wav")):
            group = "自定义 · " + path.stem
            try:
                self.add_pattern(path, (group, "custom"))
            except (OSError, ValueError, RuntimeError):
                self.rejected.append(path.name)
                continue
            self.groups[group] = []
            self.samples[(group, "custom")] = path
        self.max_size = max(len(pattern) for _, pattern in self.patterns)
        self.spectra = {}

    def add_pattern(self, path, key):
        data, rate = sf.read(path, dtype="float32", always_2d=True)
        waveform = prepare(rate, data)
        if not waveform.size:
            raise ValueError(f"音频为空：{path.name}")
        strength = np.abs(waveform)
        active = np.flatnonzero(strength > strength.max() * 0.05)
        if not active.size:
            raise ValueError(f"没有有效音频：{path.name}")
        start = max(0, active[0] - RATE // 100)
        end = min(active[-1] + 1 + RATE // 100, start + RATE)
        pattern = waveform[start:end]
        if len(pattern) < RATE // 40:
            pattern = np.pad(pattern, (0, RATE // 40 - len(pattern)))
        self.patterns.append((key, pattern / np.linalg.norm(pattern)))

    def scan(self, waveform, anchor, count):
        if count <= 0 or np.max(np.abs(waveform), initial=0) < 0.0008:
            return []
        # Compare the same time window against every template with one FFT of the input.
        bins = (count + HOP - 1) // HOP
        choices = [{} for _ in range(bins)]
        binsize = bins * HOP
        fft_len = next_fast_len(len(waveform) + self.max_size - 1, real=True)
        if fft_len not in self.spectra:
            if len(self.spectra) >= 6:
                self.spectra.clear()
            self.spectra[fft_len] = [
                rfft(pattern[::-1], fft_len) for _, pattern in self.patterns
            ]
        signal_fft = rfft(waveform, fft_len)
        energy = np.concatenate(([0.0], np.cumsum(waveform ** 2, dtype=np.float64)))
        norms = {}
        for (key, pattern), spectrum in zip(self.patterns, self.spectra[fft_len]):
            size = len(pattern)
            valid = min(count, len(waveform) - size + 1)
            if valid <= 0:
                continue
            correlation = irfft(signal_fft * spectrum, fft_len)[size - 1:size - 1 + valid]
            if size not in norms:
                sum_squares = energy[size:size + valid] - energy[:valid]
                norms[size] = np.sqrt(np.maximum(sum_squares, size * 4e-9))
            scores = np.full(binsize, -1.0, dtype=np.float32)
            scores[:valid] = correlation / norms[size]
            grid = scores.reshape(bins, HOP)
            peaks = np.argmax(grid, axis=1)
            for index, peak in enumerate(peaks):
                score = min(1.0, float(grid[index, peak]))
                if score < MIN_SCORE - MIN_MARGIN:
                    continue
                old = choices[index].get(key)
                if old is None or score > old.score:
                    choices[index][key] = Hit(*key, score, anchor + index * HOP + int(peak))
        events = []
        for cell in choices:
            hits = sorted(cell.values(), key=lambda hit: hit.score, reverse=True)
            if hits and hits[0].score >= MIN_SCORE:
                events.append(Event(tuple(hits[:4])))
        return events

def event_groups(event):
    if event.clear or event.paired:
        return [event.best.group]
    return list(dict.fromkeys(
        hit.group for hit in event.hits if event.best.score - hit.score < MIN_MARGIN
    ))


def grid_candidates(library, groups, clear):
    items = {item["id"]: item for key in groups for item in library.groups[key]}
    standard_sizes = {key for key, _, _ in GRID_COLUMNS}

    def display_name(item):
        return library.names.get(item["id"], item["name"])

    columns = []
    for size, _, _ in GRID_COLUMNS:
        pool = sorted((item for item in items.values() if item["size"] == size),
                      key=lambda item: (-item["rarity"], display_name(item)))
        reds = [item for item in pool if item["rarity"] == 6]
        gold = [item for item in pool if item["rarity"] == 5]
        other_count = len(pool) - len(reds) - len(gold)
        shade = GREEN if clear and reds and len(reds) == len(pool) else RED
        lines = [(display_name(item), shade) for item in reds]
        lines.extend((display_name(item), GOLD) for item in gold)
        if other_count:
            lines.append((f"另有 {other_count} 件其他", MUTED))
        columns.append(tuple(lines))
    extra = [(f"{item['size'].replace('x', '×')} {display_name(item)}", RED if item["rarity"] == 6 else GOLD)
             for item in sorted(items.values(), key=lambda item: (-item["rarity"], display_name(item)))
             if item["rarity"] >= 5 and item["size"] not in standard_sizes]
    return columns, extra


class Sequence:
    def __init__(self):
        self.pending = None
        self.pickup = None

    def push(self, events, until):
        for event in events:
            if self.pending and event.best.offset - self.pending.best.offset < HOP * 1.2:
                if event.best.score > self.pending.best.score:
                    self.pending = event
                continue
            if self.pending:
                yield self.finish()
            self.pending = event
        if self.pending and until - self.pending.best.offset >= HOP * 1.2:
            yield self.finish()

    def finish(self):
        current = self.pending
        self.pending = None
        hit = current.best
        previous = self.pickup
        self.pickup = hit if hit.phase == "pickup" else None
        paired = (
            previous and hit.phase == "drop" and hit.group == previous.group
            and HOP * 1.2 <= hit.offset - previous.offset <= 3 * RATE
        )
        return Event(current.hits, bool(paired))


def inspect_recording(path, library):
    info = sf.info(path)
    if info.duration > 120:
        raise ValueError("请选择不超过 2 分钟的录音")
    waveform = prepare(info.samplerate, sf.read(path, dtype="float32", always_2d=True)[0])
    sequence = Sequence()
    good = []
    for start in range(0, len(waveform), CORE):
        count = min(CORE, len(waveform) - start)
        clip = waveform[start:start + count + LOOKAHEAD]
        good.extend(sequence.push(library.scan(clip, start, count), start + count))
    good.extend(sequence.push([], math.inf))
    return good


def observe(stop, messages, library):
    try:
        with audio.PyAudio() as port:
            device = port.get_default_wasapi_loopback()
            rate = int(device["defaultSampleRate"])
            channels = device["maxInputChannels"]
            incoming = queue.Queue(maxsize=24)

            def enqueue(data, frames, timing, flags):
                if stop.is_set():
                    return None, audio.paComplete
                try:
                    incoming.put_nowait(data)
                except queue.Full:
                    pass
                return None, audio.paContinue

            with port.open(format=audio.paFloat32, channels=channels, rate=rate, input=True,
                           input_device_index=device["index"], frames_per_buffer=rate // 10,
                           stream_callback=enqueue) as stream:
                messages.put(("status", "正在监听 · " + device["name"]))
                samples = np.empty((0, channels), dtype=np.float32)
                live_core = round(rate * LIVE_BLOCK / RATE)
                required = round(rate * (LIVE_BLOCK + LOOKAHEAD) / RATE)
                anchor = 0
                sequence = Sequence()
                while not stop.is_set():
                    try:
                        data = incoming.get(timeout=0.2)
                    except queue.Empty:
                        if not stream.is_active() and not stop.is_set():
                            raise OSError("播放设备已断开，请重新开始监听")
                        continue
                    block = np.frombuffer(data, dtype=np.float32).reshape(-1, channels)
                    samples = np.concatenate((samples, block))
                    while len(samples) >= required:
                        clip = prepare(rate, samples[:required])
                        hits = library.scan(clip, anchor, LIVE_BLOCK)
                        anchor += LIVE_BLOCK
                        for event in sequence.push(hits, anchor):
                            messages.put(("event", event))
                        samples = samples[live_core:]
    except (OSError, LookupError, RuntimeError, ValueError) as error:
        messages.put(("status", f"音频回环失败 · {error}"))
    finally:
        messages.put(("done", None))


def playback(path):
    data, rate = sf.read(path, dtype="float32")
    buffer = io.BytesIO()
    sf.write(buffer, data, rate, format="WAV", subtype="PCM_16")
    winsound.PlaySound(buffer.getvalue(), winsound.SND_MEMORY)


def setup_tray(messages):
    image = Image.new("RGBA", (64, 64))
    painter = ImageDraw.Draw(image)
    painter.rounded_rectangle((2, 2, 61, 61), radius=14, fill="#142227", outline="#a9edaa", width=3)
    painter.line([(12, 34), (20, 34), (27, 21), (35, 45), (43, 29), (52, 29)],
                 fill="#a9edaa", width=4, joint="curve")

    def command(label, key):
        return pystray.MenuItem(label, lambda icon, item: messages.put(("command", key)))

    tray = pystray.Icon("MerchantSound", image, "行商听声", pystray.Menu(
        command("开始或停止监听", "listen"),
        command("导入录音", "file"),
        command("上一条结果或图鉴组", "previous"),
        command("下一条结果或图鉴组", "next"),
        command("试听拿起声", "pickup"),
        command("试听放下声", "drop"),
        pystray.Menu.SEPARATOR,
        command("退出", "exit"),
    ))
    tray.run_detached()
    return tray


def run_gui():
    root = tk.Tk()
    root.withdraw()
    root.report_callback_exception = report_error
    messages = queue.SimpleQueue()
    stop = threading.Event()
    library = Library()
    mode = None
    restart = False
    listener = None
    notice = f"v{VERSION} · 等待声音"
    gallery = [str(group["id"]) for group in library.catalog]
    gallery_index = None
    history = []
    cursor = 0

    def selected_event():
        return history[cursor] if history else None

    def selected_group():
        event = selected_event()
        return event.best.group if event else gallery[gallery_index] if gallery_index is not None else None

    def render():
        event = selected_event()
        group = selected_group()
        groups = event_groups(event) if event else [group] if group else []
        heading = {"live": "正在监听", "stopping": "正在停止监听", "file": "正在分析录音"}.get(mode, "行商听声")
        if event:
            tags = " / ".join(f"{int(key):02}" if key.isdecimal() else "自定义" for key in groups)
            phase = "拿起＋放下" if event.paired else PHASES[event.best.phase] if event.clear else "相近音效"
            prefix = "监听中" if mode == "live" else "上次匹配"
            heading = f"{prefix} · {tags} · {phase} · {event.best.score:.2f}"
            if len(history) > 1:
                heading += f"  {cursor + 1}/{len(history)}"
        elif group:
            heading = f"试听第 {int(group):02} 组"
        if groups and all(key.isdecimal() for key in groups):
            columns, extra = grid_candidates(library, groups, not event or event.clear or event.paired)
        else:
            columns, extra = (), ()
            if group:
                heading = group
        overlay.update(heading, columns, mode, notice, extra)

    def navigate(direction):
        nonlocal cursor, gallery_index
        if history:
            cursor = min(max(cursor + direction, 0), len(history) - 1)
        elif gallery_index is None:
            gallery_index = 0 if direction > 0 else len(gallery) - 1
        else:
            gallery_index = (gallery_index + direction) % len(gallery)
        render()

    def previous():
        navigate(-1)

    def following():
        navigate(1)

    def audition(phase):
        if mode is None:
            sample = library.samples.get((selected_group(), phase))
            if sample:
                threading.Thread(target=playback, args=(sample,), daemon=True).start()

    def preview_pickup():
        audition("pickup")

    def preview_drop():
        audition("drop")

    def close():
        stop.set()
        if listener is not None:
            listener.join(timeout=1)
        tray.stop()
        root.destroy()

    def start(value):
        nonlocal mode, gallery_index, cursor
        winsound.PlaySound(None, 0)
        history.clear()
        cursor = 0
        gallery_index = None
        mode = value

    def listening():
        nonlocal mode, notice, restart, listener
        if mode == "live":
            stop.set()
            mode = "stopping"
            notice = "正在释放音频设备"
            render()
        elif mode == "stopping":
            restart = not restart
        elif mode is None:
            start("live")
            stop.clear()
            notice = "正在连接默认播放设备"
            render()
            listener = threading.Thread(target=observe, args=(stop, messages, library), daemon=True)
            listener.start()

    def pick_file():
        nonlocal mode, notice
        if mode is not None:
            return
        mode = "choosing"
        render()
        try:
            path = filedialog.askopenfilename(parent=overlay.window, filetypes=[
                ("音频", "*.wav *.ogg *.flac *.mp3"), ("所有文件", "*.*"),
            ])
        finally:
            mode = None
            render()
        if not path:
            return
        start("file")
        notice = f"正在分析 · {Path(path).name}"
        render()

        def run():
            try:
                messages.put(("file", inspect_recording(path, library)))
            except (OSError, RuntimeError, ValueError) as error:
                messages.put(("status", f"无法分析录音 · {error}"))
            finally:
                messages.put(("done", None))

        threading.Thread(target=run, daemon=True).start()

    def poll():
        nonlocal mode, notice, cursor, restart
        dirty = False
        while not messages.empty():
            kind, value = messages.get()
            if kind == "command":
                if value == "exit":
                    close()
                    return
                commands[value]()
                continue
            if kind == "event" and mode == "live":
                following_latest = cursor == len(history) - 1 or not history
                history.append(value)
                dropped = max(0, len(history) - 100)
                del history[:-100]
                cursor = len(history) - 1 if following_latest else max(0, cursor - dropped)
            elif kind == "file":
                history[:] = value[-100:]
                cursor = 0
                if not value:
                    notice = "未匹配到参考音效"
            elif kind == "status":
                notice = value
            elif kind == "done":
                if mode == "stopping":
                    notice = "监听已停止"
                mode = None
                if restart:
                    restart = False
                    listening()
            dirty = True
        if dirty:
            render()
        root.after(100, poll)

    commands = {
        "listen": listening, "file": pick_file, "previous": previous, "next": following,
        "pickup": preview_pickup, "drop": preview_drop,
    }
    overlay = MerchantOverlay(root)
    tray = setup_tray(messages)
    overlay.window.protocol("WM_DELETE_WINDOW", close)
    render()
    root.after(100, overlay.show)
    root.after(100, poll)
    root.after(150, listening)
    root.mainloop()


def report_error(kind, error, frames):
    folder = Path(os.environ.get("LOCALAPPDATA", APP_DIR)) / "MerchantSound"
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "error.log").open("a", encoding="utf8") as log:
        log.write(f"MerchantSound v{VERSION}\n")
        traceback.print_exception(kind, error, frames, file=log)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--verify":
        lib = Library()
        events = inspect_recording(sys.argv[2], lib)
        result = [{"group": event.best.group, "phase": event.best.phase, "paired": event.paired} for event in events]
        Path(sys.argv[3]).write_text(json.dumps(result), encoding="utf8")
    else:
        try:
            run_gui()
        except Exception:
            report_error(*sys.exc_info())
            raise

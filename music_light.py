import os
import time
import threading
import queue
import numpy as np
import soundcard as sc
import requests
from dotenv import load_dotenv

# =========================
# НАСТРОЙКИ
# =========================

load_dotenv()

TOKEN = os.getenv("YANDEX_TOKEN")
DEVICE_ID = "YOUR_DEVICE_ID"
API_URL = "https://api.iot.yandex.net/v1.0/devices/actions"

SAMPLE_RATE = 44100
BLOCK_SIZE = 1024          # меньше блок = чаще анализ = быстрее реакция
UPDATE_INTERVAL = 0.08     # шлём лампе чаще (было 0.12)

headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "application/json"
}

# =========================
# ОЧЕРЕДЬ + ПОТОК ДЛЯ ЛАМПЫ (не блокирует захват звука)
# =========================

lamp_queue = queue.Queue(maxsize=1)


def set_lamp(h, s, v):
    h = int(max(0, min(360, h)))
    s = int(max(0, min(100, s)))
    v = int(max(1, min(100, v)))

    data = {
        "devices": [{
            "id": DEVICE_ID,
            "actions": [{
                "type": "devices.capabilities.color_setting",
                "state": {
                    "instance": "hsv",
                    "value": {"h": h, "s": s, "v": v}
                }
            }]
        }]
    }

    try:
        response = requests.post(API_URL, headers=headers, json=data, timeout=3)
        if response.status_code != 200:
            print("\nYandex API:", response.status_code, response.text)
    except Exception as e:
        print("\nОшибка API:", e)


def lamp_worker():
    while True:
        h, s, v = lamp_queue.get()
        set_lamp(h, s, v)


threading.Thread(target=lamp_worker, daemon=True).start()


def push_lamp_update(h, s, v):
    # если очередь занята — выкидываем старое значение и кладём свежее
    if lamp_queue.full():
        try:
            lamp_queue.get_nowait()
        except queue.Empty:
            pass
    try:
        lamp_queue.put_nowait((h, s, v))
    except queue.Full:
        pass


# =========================
# АУДИО
# =========================

def get_audio_device():
    speaker = sc.default_speaker()
    print("🎧 Устройство:", speaker.name)
    return sc.get_microphone(id=str(speaker.name), include_loopback=True)


# =========================
# МНОГОПОЛОСНЫЙ АНАЛИЗ
# =========================

def analyze_audio(audio):
    if audio.ndim > 1:
        audio = np.mean(audio, axis=1)

    volume = np.sqrt(np.mean(audio ** 2))

    fft = np.abs(np.fft.rfft(audio))
    freqs = np.fft.rfftfreq(len(audio), 1 / SAMPLE_RATE)

    def band(lo, hi):
        mask = (freqs >= lo) & (freqs <= hi)
        return np.mean(fft[mask]) if mask.any() else 0.0

    bass = band(40, 160)
    mid = band(160, 2000)
    treble = band(2000, 8000)

    return volume, bass, mid, treble


def band_to_hue(bass, mid, treble):
    """
    Переводит баланс частот в цвет по принципу RGB-разложения спектра:
      бас   -> красный/тёплый   (hue = 0)
      середина -> зелёный        (hue = 120)
      верха -> синий/холодный   (hue = 240)
    Итоговый hue — взвешенное среднее по тому, каких частот сейчас больше.
    """
    total = bass + mid + treble + 1e-6
    w_bass = bass / total
    w_mid = mid / total
    w_treble = treble / total

    return (w_bass * 0 + w_mid * 120 + w_treble * 240) % 360


def hue_lerp(current, target, alpha):
    """Плавный переход между оттенками по кратчайшей дуге (учитывает 360->0 переход)."""
    diff = ((target - current + 180) % 360) - 180
    return (current + diff * alpha) % 360


class BeatDetector:
    """Адаптивная реакция на удары: быстрый attack, медленный release."""

    def __init__(self, attack=0.6, release=0.08):
        self.level = 0.0
        self.attack = attack
        self.release = release
        self.avg = 0.0

    def update(self, value):
        # скользящее среднее для базового уровня (адаптация к громкости трека)
        self.avg = self.avg * 0.97 + value * 0.03

        if value > self.level:
            self.level = self.level * (1 - self.attack) + value * self.attack
        else:
            self.level = self.level * (1 - self.release) + value * self.release

        # "удар" = насколько текущее значение выше среднего фона
        hit = max(0.0, value - self.avg * 1.3)
        return self.level, hit


class TempoTracker:
    """
    Определяет темп не по громкости, а по ЧАСТОТЕ бас-ударов во времени.
    Это как измерять пульс — важны интервалы между ударами, а не их сила.
    """

    def __init__(self, hit_threshold=0.12, history=6):
        self.hit_threshold = hit_threshold
        self.history = history
        self.last_hit_time = None
        self.intervals = []          # последние интервалы между ударами (сек)
        self.smoothed_interval = 0.5  # стартовое значение ~120 BPM
        self.was_above = False

    def update(self, bass_hit, now):
        # ловим момент ПЕРЕСЕЧЕНИЯ порога вверх (а не каждый кадр где hit большой)
        is_above = bass_hit > self.hit_threshold

        if is_above and not self.was_above:
            if self.last_hit_time is not None:
                interval = now - self.last_hit_time
                # отсекаем мусор: слишком частые "дребезги" (>4 уд/сек)
                # и слишком редкие (<0.4 уд/сек) — это не бит, а случайность
                if 0.25 <= interval <= 1.5:
                    self.intervals.append(interval)
                    if len(self.intervals) > self.history:
                        self.intervals.pop(0)
            self.last_hit_time = now

        self.was_above = is_above

        if self.intervals:
            target = float(np.median(self.intervals))
            # плавно подтягиваем оценку темпа к новому значению,
            # чтобы смена темпа (например, дроп) не дёргала свет резко
            self.smoothed_interval += (target - self.smoothed_interval) * 0.15

        return self.smoothed_interval

    @property
    def bpm(self):
        return 60.0 / self.smoothed_interval if self.smoothed_interval > 0 else 0


# =========================
# ЗАПУСК
# =========================

def main():
    print()
    print("===================================")
    print("       🎵 MUSIC LIGHT v2")
    print("===================================")
    print()
    print("Лампочка:", DEVICE_ID)
    print("Включи музыку в YouTube / Spotify.")
    print("Для выхода нажми CTRL+C")
    print()

    audio_device = get_audio_device()

    bass_det = BeatDetector(attack=0.7, release=0.05)
    mid_det = BeatDetector(attack=0.5, release=0.1)
    tempo = TempoTracker(hit_threshold=0.12)

    hue = 0.0
    last_update = 0
    strobe_until = 0
    last_frame_time = time.time()

    with audio_device.recorder(samplerate=SAMPLE_RATE, channels=2) as recorder:
        while True:
            audio = recorder.record(numframes=BLOCK_SIZE)

            volume, bass, mid, treble = analyze_audio(audio)

            volume_level = min(volume * 14, 1.0)
            bass_level, bass_hit = bass_det.update(min(bass / 60, 1.0))
            mid_level, mid_hit = mid_det.update(min(mid / 40, 1.0))

            now = time.time()
            dt = now - last_frame_time
            last_frame_time = now

            # --- ТЕМП: интервал между бас-ударами -> скорость РЕАКЦИИ цвета ---
            smoothed_interval = tempo.update(bass_hit, now)
            # чем короче интервал между ударами (быстрый трек), тем быстрее
            # цвет "догоняет" новое значение; на медленном треке — плавно ползёт
            hue_alpha = np.interp(
                smoothed_interval,
                [0.25, 1.2],      # интервал между ударами, сек
                [0.35, 0.04]      # доля пути к целевому hue за один кадр
            )

            # --- ЦВЕТ: осмысленный, из баланса частот, а не случайное вращение ---
            target_hue = band_to_hue(bass, mid, treble)
            hue = hue_lerp(hue, target_hue, hue_alpha)

            # --- ЯРКОСТЬ: сильно завязана на бас, в спокойных местах — тускло ---
            # bass_level уже сглажен (attack/release), поэтому сам по себе
            # хорошо разделяет "тихо сейчас" и "бас идёт стеной"
            calm_floor = 4  # минимальная яркость в тишине/спокойных местах
            brightness = (
                calm_floor
                + volume_level * 15          # общая громкость — небольшой вклад
                + bass_level * 55            # ГЛАВНЫЙ фактор — плотность баса
                + bass_hit * 70              # резкий скачок именно в момент удара
            )
            brightness = min(100, brightness)

            # сатурация чуть проседает на треблях — делает свет "воздушнее" на высоких
            saturation = max(60, 100 - treble * 0.5)

            # короткая вспышка (strobe) при очень сильном ударе
            if bass_hit > 0.35 and now > strobe_until:
                brightness = 100
                strobe_until = now + 0.05

            if now - last_update >= UPDATE_INTERVAL:
                push_lamp_update(hue, saturation, brightness)
                last_update = now

            print(
                f"\r🔊 {volume_level:4.2f} "
                f"🥁 B:{bass_level:4.2f}/{bass_hit:4.2f} "
                f"🎶 M:{mid_level:4.2f} "
                f"💡 {brightness:5.1f}% "
                f"🎨 H:{hue:3.0f} "
                f"⏱ {tempo.bpm:5.1f} BPM   ",
                end=""
            )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n🛑 Светомузыка остановлена.")
    except Exception as e:
        print("\n❌ Ошибка:", e)
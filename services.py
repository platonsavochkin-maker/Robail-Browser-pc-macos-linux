"""Public services requested explicitly by the user."""
import json
import urllib.request
import urllib.error
import hashlib
from urllib.parse import quote, urlencode
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject, Signal, QRunnable

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "RobailPython/1.0"})
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.load(response)

def weather(city):
    data = fetch_json("https://wttr.in/" + quote(city, safe="") + "?format=j1")
    current = data["current_condition"][0]
    area = data["nearest_area"][0]["areaName"][0]["value"]
    return (f"{area}\nТемпература: {current['temp_C']} °C\n"
            f"Ощущается как: {current['FeelsLikeC']} °C\n"
            f"Погода: {current['weatherDesc'][0]['value']}\n"
            f"Влажность: {current['humidity']}%\nВетер: {current['windspeedKmph']} км/ч")

def news():
    base = "https://hacker-news.firebaseio.com/v0/"
    ids = fetch_json(base + "topstories.json")[:15]
    with ThreadPoolExecutor(max_workers=5) as pool:
        items = list(pool.map(lambda i: fetch_json(base + f"item/{i}.json"), ids))
    return [x for x in items if x and x.get("title")]

def sponsor_segments(video_id):
    prefix = hashlib.sha256(video_id.encode()).hexdigest()[:4]
    query = urlencode({"categories": json.dumps(["sponsor"])})
    try:
        rows = fetch_json(f"https://sponsor.ajay.app/api/skipSegments/{prefix}?{query}")
    except urllib.error.HTTPError as exc:
        if exc.code == 404: return []
        raise
    for row in rows:
        if row.get("videoID") == video_id:
            return [s["segment"] for s in row.get("segments", [])
                    if len(s.get("segment", [])) == 2 and
                    all(isinstance(v, (int, float)) for v in s["segment"]) and
                    0 <= s["segment"][0] < s["segment"][1]]
    return []

class Signals(QObject):
    done = Signal(object, bool)

class Job(QRunnable):
    def __init__(self, func, *args):
        super().__init__()
        self.func, self.args = func, args
        self.signals = Signals()

    def run(self):
        try:
            self.signals.done.emit(self.func(*self.args), True)
        except Exception as exc:
            self.signals.done.emit(str(exc), False)

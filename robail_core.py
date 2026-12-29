"""Local state and navigation rules for Robail Python."""
import json
import re
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit, quote_plus

SEARCH = {
    "DuckDuckGo": "https://duckduckgo.com/?q={}",
    "Google": "https://www.google.com/search?q={}",
    "Bing": "https://www.bing.com/search?q={}",
    "Wikipedia": "https://ru.wikipedia.org/w/index.php?search={}",
}
TRACKERS = {"gclid", "gclsrc", "dclid", "_ga", "_gl", "fbclid", "yclid", "ymclid",
            "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"}
DEFAULTS = {
    "settings": {"engine": "DuckDuckGo", "theme": "dark", "bookmarks_bar": True,
                 "anti_tracking": True, "block_ads": True, "block_ru": False,
                 "https_only": False, "anti_phishing": True, "whitelist": [],
                 "sponsorblock": False, "gx": False, "accent": "#ff003c",
                 "restore_session": True},
    "bookmarks": [], "history": [], "downloads": [], "notes": [],
    "quarantine": [], "session": [],
    "dial": [{"title": "YouTube", "url": "https://www.youtube.com"},
             {"title": "Wikipedia", "url": "https://ru.wikipedia.org"},
             {"title": "GitHub", "url": "https://github.com"}],
}

def uid():
    return uuid.uuid4().hex

def now():
    return int(time.time() * 1000)

def normalize(value, engine="DuckDuckGo", tracking=True):
    value = value.strip()
    if not value:
        return "robail://start"
    if value == "robail://start":
        return value
    if re.match(r"^https?://", value, re.I):
        url = value
    elif re.match(r"^(localhost|[\w-]+(?:\.[\w-]+)+)(?::\d+)?(?:[/?#]|$)", value, re.I) and not re.search(r"\s", value):
        url = "https://" + value
    else:
        return SEARCH.get(engine, SEARCH["DuckDuckGo"]).format(quote_plus(value))
    try:
        parts = urlsplit(url)
        if not parts.hostname or parts.username or parts.password:
            raise ValueError("Invalid address")
        if tracking:
            pairs = parse_qsl(parts.query, keep_blank_values=True)
            filtered = [(k, v) for k, v in pairs if k.lower() not in TRACKERS]
            if len(filtered) != len(pairs):
                url = urlunsplit(parts._replace(query=urlencode(filtered)))
        return url
    except ValueError:
        return SEARCH.get(engine, SEARCH["DuckDuckGo"]).format(quote_plus(value))

def is_ru(host):
    host = host.lower().strip(".")
    return host.endswith((".ru", ".su", ".рф", ".xn--p1ai", ".ru.com", ".ru.net")) or host == "ru"

def threat(url, settings, quarantine=()):
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return "Некорректный адрес"
    if not host or parts.scheme not in ("http", "https"):
        return "Недопустимый протокол"
    whitelist = [str(x).lower().strip(".") for x in settings.get("whitelist", []) if x]
    if any(host == x or host.endswith("." + x) for x in whitelist):
        return None
    if host in quarantine:
        return "Домен в карантине"
    if settings.get("block_ru") and is_ru(host):
        return "Домен заблокирован настройками"
    if settings.get("https_only") and parts.scheme != "https":
        return "Разрешён только HTTPS"
    if settings.get("anti_phishing") and re.search(r"(?:phishing|stealer|ransomware|malware)", host):
        return "Подозрительное имя домена"
    return None

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.data = json.loads(json.dumps(DEFAULTS))
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                for key in self.data:
                    if key == "settings" and isinstance(saved.get(key), dict):
                        self.data[key].update(saved[key])
                    elif isinstance(saved.get(key), list):
                        self.data[key] = saved[key]
        except (OSError, ValueError):
            pass

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def visit(self, title, url):
        if url.startswith(("http://", "https://")):
            self.data["history"].insert(0, {"title": title or url, "url": url, "time": now()})
            del self.data["history"][2000:]
            self.save()

    def bookmark(self, title, url):
        if not any(x.get("url") == url for x in self.data["bookmarks"]):
            self.data["bookmarks"].append({"title": title or url, "url": url})
            self.save()

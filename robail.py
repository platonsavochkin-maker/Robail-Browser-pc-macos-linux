"""Robail Python — desktop browser using Qt WebEngine."""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import Qt, QUrl, QStandardPaths, QObject, Signal, QRunnable, QThreadPool, QStringListModel
from PySide6.QtGui import QAction, QKeySequence, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QLineEdit, QPushButton, QLabel, QStackedWidget, QScrollArea, QGridLayout,
    QDialog, QDialogButtonBox, QListWidget, QListWidgetItem, QMessageBox, QMenu,
    QFileDialog, QCheckBox, QComboBox, QPlainTextEdit, QInputDialog, QSplitter, QCompleter)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile,
    QWebEngineUrlRequestInterceptor, QWebEngineSettings)
from robail_core import Store, SEARCH, normalize, threat, now, uid

STYLE = """
QWidget { background: #171923; color: #e6e8f0; font-size: 13px; }
QLineEdit, QPlainTextEdit, QListWidget, QComboBox { background: #222534; border: 1px solid #373b50; border-radius: 6px; padding: 6px; }
QPushButton, QToolButton { background: #292d40; border: 1px solid #3b4056; border-radius: 7px; padding: 7px 12px; }
QPushButton:hover { background: #383d55; }
QTabBar::tab { background: #222534; padding: 9px 16px; }
QTabBar::tab:selected { background: #39344e; color: #d3baff; }
QTabWidget::pane { border: 0; }
QMenu { background: #25283a; padding: 5px; }
QMenu::item:selected { background: #494064; }
"""

def resource(name):
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / name

class Filter(QWebEngineUrlRequestInterceptor):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store

    def interceptRequest(self, info):
        settings = self.store.data["settings"]
        host = info.requestUrl().host().lower()
        if settings.get("block_ads"):
            blocked = ("doubleclick.net", "googlesyndication.com", "adservice.google.com",
                       "adnxs.com", "adsrvr.org", "taboola.com", "outbrain.com")
            if any(host == d or host.endswith("." + d) for d in blocked):
                info.block(True)
                return
        if settings.get("anti_tracking"):
            info.setHttpHeader(b"DNT", b"1")
            info.setHttpHeader(b"Sec-GPC", b"1")

class Page(QWebEnginePage):
    def __init__(self, browser, profile, parent):
        super().__init__(profile, parent)
        self.browser = browser
        self.permissionRequested.connect(self.permission)

    def permission(self, permission):
        origin = permission.origin().toString()
        kind = str(permission.permissionType()).split(".")[-1]
        answer = QMessageBox.question(self.browser, "Разрешение сайта",
            f"{origin}\nЗапрашивает разрешение {kind}. Разрешить?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            permission.grant()
        else:
            permission.deny()

    def acceptNavigationRequest(self, url, kind, is_main):
        if not is_main:
            return True
        if url.scheme() in ("about", "data", "blob"):
            return True
        reason = threat(url.toString(), self.browser.store.data["settings"],
                        self.browser.store.data["quarantine"])
        if reason:
            self.browser.statusBar().showMessage(reason, 6000)
            return False
        return True

    def createWindow(self, kind):
        tab = self.browser.add_tab()
        tab.stack.setCurrentWidget(tab.view)
        return tab.page()

    def javaScriptConsoleMessage(self, level, message, line, source):
        self.browser.console.append(f"{source}:{line} {message}")
        if len(self.browser.console) > 500:
            del self.browser.console[:100]

class BrowserTab(QWidget):
    def __init__(self, browser):
        super().__init__()
        self.browser = browser
        self.stack = QStackedWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        self.home = QWidget()
        self.home_layout = QVBoxLayout(self.home)
        self.home_layout.setAlignment(Qt.AlignCenter)
        self.stack.addWidget(self.home)
        self.view = QWebEngineView()
        self.view.setPage(Page(browser, browser.profile, self.view))
        self.stack.addWidget(self.view)
        self.view.urlChanged.connect(self.url_changed)
        self.view.titleChanged.connect(self.title_changed)
        self.view.loadFinished.connect(self.loaded)
        self.render_home()

    def render_home(self):
        while self.home_layout.count():
            item = self.home_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        picture = QPixmap(str(resource("robail_logo.png")))
        if not picture.isNull():
            icon = QLabel()
            icon.setPixmap(picture.scaled(90, 90, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            icon.setAlignment(Qt.AlignCenter)
            self.home_layout.addWidget(icon)
        logo = QLabel("ROBAIL  /  26.0")
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet("font-size: 34px; font-weight: bold; color: #bda0ff; padding: 18px;")
        self.home_layout.addWidget(logo)
        caption = QLabel("Новая вкладка")
        caption.setAlignment(Qt.AlignCenter)
        self.home_layout.addWidget(caption)
        search = QLineEdit()
        search.setPlaceholderText("Поиск или адрес")
        search.setMaximumWidth(560)
        search.returnPressed.connect(lambda: self.browser.navigate(search.text()))
        self.home_layout.addWidget(search, alignment=Qt.AlignCenter)
        row = QHBoxLayout()
        for item in self.browser.store.data["dial"]:
            button = QPushButton(item["title"])
            button.clicked.connect(lambda checked=False, u=item["url"]: self.browser.navigate(u))
            row.addWidget(button)
        add = QPushButton("+")
        add.clicked.connect(self.browser.add_dial)
        row.addWidget(add)
        self.home_layout.addLayout(row)

    def page(self):
        return self.view.page()

    def is_home(self):
        return self.stack.currentWidget() == self.home

    def go_home(self):
        self.stack.setCurrentWidget(self.home)
        self.view.stop()
        self.browser.set_tab_title(self, "Новая вкладка")
        self.browser.update_bar()

    def load(self, url):
        if url == "robail://start":
            self.go_home()
            return
        self.stack.setCurrentWidget(self.view)
        self.view.setUrl(QUrl(url))

    def title_changed(self, title):
        if not self.is_home():
            self.browser.set_tab_title(self, title or "Загрузка")

    def url_changed(self, url):
        self.browser.update_bar()
        self.sponsor_update()

    def sponsor_update(self, loaded=False):
        from urllib.parse import urlsplit, parse_qs
        url = urlsplit(self.view.url().toString())
        video = (parse_qs(url.query).get("v") or [""])[0]
        enabled = self.browser.store.data["settings"].get("sponsorblock")
        if not enabled or url.hostname not in ("youtube.com", "www.youtube.com", "m.youtube.com") or not video:
            if getattr(self, "sponsor_id", None):
                self.sponsor_id = None
                self.page().runJavaScript("window.__robailSponsor = null")
            return
        if not all(c.isalnum() or c in "_-" for c in video): return
        if getattr(self, "sponsor_id", None) == video:
            if loaded and getattr(self, "segments", None) is not None:
                self.install_segments(video, self.segments)
            return
        self.sponsor_id = video
        self.segments = None
        from services import Job, sponsor_segments
        from shiboken6 import isValid
        job = Job(sponsor_segments, video)
        def received(value, ok):
            if not isValid(self) or self.sponsor_id != video: return
            if ok:
                self.segments = value
                self.install_segments(video, value)
        job.signals.done.connect(received)
        self.browser.pending_jobs.append(job)
        def release(*_):
            if job in self.browser.pending_jobs: self.browser.pending_jobs.remove(job)
        job.signals.done.connect(release)
        QThreadPool.globalInstance().start(job)

    def install_segments(self, video, segments):
        payload = json.dumps({"id": video, "segments": segments})
        script = """(() => {
          window.__robailSponsor = PAYLOAD;
          if (window.__robailSponsorListener) return;
          window.__robailSponsorListener = true;
          document.addEventListener('timeupdate', e => {
            const s = window.__robailSponsor, v = e.target;
            if (!s || !(v instanceof HTMLVideoElement) ||
                new URL(location.href).searchParams.get('v') !== s.id) return;
            for (const [a,b] of s.segments) {
              if (v.currentTime >= a && v.currentTime < b) { v.currentTime = b; break; }
            }
          }, true);
        })()""".replace("PAYLOAD", payload)
        self.page().runJavaScript(script)

    def loaded(self, ok):
        if ok and not self.is_home():
            self.browser.store.visit(self.view.title(), self.view.url().toString())
            self.browser.refresh_completion()
            self.sponsor_update(loaded=True)
        self.browser.update_bar()

class JobSignals(QObject):
    done = Signal(str, bool)

class AIJob(QRunnable):
    def __init__(self, key, messages):
        super().__init__()
        self.key, self.messages = key, messages
        self.signals = JobSignals()

    def run(self):
        try:
            model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
            if not model.replace("-", "").replace(".", "").isalnum():
                raise ValueError("Некорректное имя модели")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            body = json.dumps({"contents": self.messages,
                "systemInstruction": {"parts": [{"text": "Ты — Астра, помощник браузера. Отвечай на языке пользователя."}]}},
                ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={
                "Content-Type": "application/json", "x-goog-api-key": self.key})
            with urllib.request.urlopen(req, timeout=60) as response:
                data = json.load(response)
            result = "\n".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
            self.signals.done.emit(result or "Пустой ответ", True)
        except Exception as exc:
            self.signals.done.emit(f"Ошибка Gemini: {exc}", False)

class Browser(QMainWindow):
    def __init__(self):
        super().__init__()
        data_dir = Path(os.environ.get("ROBAIL_DATA_DIR") or
                        QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
        data_dir.mkdir(parents=True, exist_ok=True)
        self.store = Store(data_dir / "state.json")
        self.console = []
        self.chat_history = []
        self.pending_jobs = []
        self.profile = QWebEngineProfile("Robail", self)
        self.profile.setPersistentStoragePath(str(data_dir / "web"))
        self.profile.setCachePath(str(data_dir / "cache"))
        self.filter = Filter(self.store, self)
        self.profile.setUrlRequestInterceptor(self.filter)
        self.profile.downloadRequested.connect(self.download)
        self.setWindowTitle("Robail 26.0 — Python")
        self.resize(1250, 800)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(lambda _: self.update_bar())
        layout.addWidget(self.tabs)
        self.toolbar = QWidget()
        bar = QHBoxLayout(self.toolbar)
        bar.setContentsMargins(0, 0, 0, 0)
        for label, fn in [("←", self.back), ("→", self.forward), ("↻", self.reload), ("⌂", self.home)]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            bar.addWidget(b)
        self.address = QLineEdit()
        self.address.setPlaceholderText("Введите адрес или поисковый запрос")
        self.completion_model = QStringListModel(self)
        self.completer = QCompleter(self.completion_model, self)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.setFilterMode(Qt.MatchContains)
        self.address.setCompleter(self.completer)
        self.refresh_completion()
        self.address.returnPressed.connect(lambda: self.navigate(self.address.text()))
        bar.addWidget(self.address, 1)
        for label, fn in [("☆", self.bookmark), ("Астра", self.assistant), ("☰", self.menu_popup)]:
            b = QPushButton(label)
            b.clicked.connect(fn)
            bar.addWidget(b)
        layout.addWidget(self.toolbar)
        # Move the tab strip above the address bar while keeping the page below it.
        layout.removeWidget(self.toolbar)
        layout.insertWidget(0, self.toolbar)
        self.bookbar = QWidget()
        self.booklayout = QHBoxLayout(self.bookbar)
        self.booklayout.setContentsMargins(0, 0, 0, 0)
        layout.insertWidget(1, self.bookbar)
        self.refresh_bookmarks()
        self.add_tab()
        if self.store.data["settings"].get("restore_session", True):
            saved = self.store.data.get("session", [])
            if saved:
                self.close_tab(0)
                for url in saved[:50]:
                    if isinstance(url, str) and url.startswith(("https://", "http://")):
                        self.add_tab(url)
                if self.tabs.count() > 1 and self.tabs.widget(0).is_home():
                    self.close_tab(0)
        for key, fn in [("Ctrl+T", self.new_tab), ("Ctrl+W", lambda: self.close_tab(self.tabs.currentIndex())),
                        ("Ctrl+L", self.focus_address), ("Alt+Left", self.back),
                        ("Alt+Right", self.forward), ("Ctrl+R", self.reload),
                        ("Ctrl+D", self.bookmark), ("Ctrl+H", self.history),
                        ("Ctrl+Shift+T", self.restore_tab)]:
            action = QAction(self)
            action.setShortcut(QKeySequence(key))
            action.triggered.connect(fn)
            self.addAction(action)
        self.closed = []

    def current(self):
        return self.tabs.currentWidget()

    def add_tab(self, url="robail://start"):
        tab = BrowserTab(self)
        index = self.tabs.addTab(tab, "Новая вкладка")
        self.tabs.setCurrentIndex(index)
        if url != "robail://start":
            tab.load(url)
        return tab

    def new_tab(self):
        self.add_tab()
        self.focus_address()

    def set_tab_title(self, tab, title):
        index = self.tabs.indexOf(tab)
        if index >= 0:
            self.tabs.setTabText(index, title[:32] + ("…" if len(title) > 32 else ""))
            self.tabs.setTabToolTip(index, title)

    def close_tab(self, index):
        if index < 0:
            return
        tab = self.tabs.widget(index)
        if not tab.is_home():
            self.closed.append(tab.view.url().toString())
        self.tabs.removeTab(index)
        tab.deleteLater()
        if self.tabs.count() == 0:
            self.add_tab()

    def restore_tab(self):
        if self.closed:
            self.add_tab(self.closed.pop())

    def closeEvent(self, event):
        if self.store.data["settings"].get("restore_session", True):
            urls = []
            for i in range(self.tabs.count()):
                tab = self.tabs.widget(i)
                url = tab.view.url().toString()
                if not tab.is_home() and url.startswith(("https://", "http://")):
                    urls.append(url)
            self.store.data["session"] = urls
        else:
            self.store.data["session"] = []
        self.store.save()
        super().closeEvent(event)

    def focus_address(self):
        self.address.setFocus()
        self.address.selectAll()

    def update_bar(self):
        if not hasattr(self, "address"):
            return
        tab = self.current()
        if tab:
            self.address.setText("" if tab.is_home() else tab.view.url().toString())

    def refresh_completion(self):
        if not hasattr(self, "completion_model"): return
        urls = [x.get("url", "") for key in ("bookmarks", "history")
                for x in self.store.data[key] if isinstance(x, dict)]
        self.completion_model.setStringList(list(dict.fromkeys(u for u in urls if u))[:500])

    def navigate(self, value):
        settings = self.store.data["settings"]
        url = normalize(value, settings["engine"], settings["anti_tracking"])
        reason = None if url == "robail://start" else threat(url, settings, self.store.data["quarantine"])
        if reason:
            QMessageBox.warning(self, "Защита Robail", reason)
            return
        if self.current():
            self.current().load(url)

    def home(self):
        if self.current(): self.current().go_home()

    def back(self):
        if self.current() and not self.current().is_home():
            if self.current().view.history().canGoBack():
                self.current().view.back()
            else:
                self.home()

    def forward(self):
        if self.current() and not self.current().is_home(): self.current().view.forward()

    def reload(self):
        if self.current() and not self.current().is_home(): self.current().view.reload()

    def bookmark(self):
        tab = self.current()
        if not tab or tab.is_home():
            return
        url = tab.view.url().toString()
        if not url.startswith(("http://", "https://")):
            return
        self.store.bookmark(tab.view.title(), url)
        self.refresh_bookmarks()
        self.refresh_completion()
        self.statusBar().showMessage("Закладка сохранена", 3000)

    def refresh_bookmarks(self):
        while self.booklayout.count():
            item = self.booklayout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        visible = self.store.data["settings"].get("bookmarks_bar", True)
        self.bookbar.setVisible(visible)
        for item in self.store.data["bookmarks"][:15]:
            button = QPushButton(item["title"][:24])
            button.setToolTip(item["url"])
            button.clicked.connect(lambda checked=False, u=item["url"]: self.navigate(u))
            self.booklayout.addWidget(button)
        self.booklayout.addStretch()

    def add_dial(self):
        title, ok = QInputDialog.getText(self, "Быстрый доступ", "Название")
        if not ok or not title.strip(): return
        value, ok = QInputDialog.getText(self, "Быстрый доступ", "Адрес сайта")
        if not ok: return
        url = normalize(value)
        if not value.strip() or not url.startswith(("https://", "http://")):
            return
        self.store.data["dial"].append({"title": title.strip(), "url": url})
        self.store.save()
        for i in range(self.tabs.count()): self.tabs.widget(i).render_home()

    def menu_popup(self):
        menu = QMenu(self)
        for title, fn in [
            ("Новая вкладка", self.new_tab), ("История", self.history),
            ("Закладки", self.bookmarks), ("Загрузки", self.downloads),
            ("Заметки", self.notes), ("Режим чтения", self.reader),
            ("Аркада", self.arcade),
            ("Погода", self.weather), ("Hacker News", self.news),
            ("Магазин Rabadail", self.store_dialog),
            ("Инструменты разработчика", self.devtools),
            ("Поместить сайт в карантин", self.quarantine_current),
            ("Карантин", self.quarantine), ("Настройки", self.settings)]:
            menu.addAction(title, fn)
        menu.exec(self.cursor().pos())

    def list_dialog(self, key, title, removable=True):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(640, 430)
        layout = QVBoxLayout(dialog)
        listing = QListWidget()
        layout.addWidget(listing)
        def populate():
            listing.clear()
            for entry in self.store.data[key]:
                if isinstance(entry, dict):
                    label = entry.get("title") or entry.get("filename") or entry.get("url", "")
                    if entry.get("url"): label += "\n" + entry["url"]
                else: label = str(entry)
                listing.addItem(label)
        populate()
        row = QHBoxLayout()
        layout.addLayout(row)
        def open_item():
            index = listing.currentRow()
            if index < 0: return
            entry = self.store.data[key][index]
            if isinstance(entry, dict) and entry.get("url"):
                self.add_tab(entry["url"])
                dialog.accept()
        if key in ("history", "bookmarks", "downloads"):
            b = QPushButton("Открыть в новой вкладке")
            b.clicked.connect(open_item)
            row.addWidget(b)
            listing.itemDoubleClicked.connect(lambda _: open_item())
        if removable:
            b = QPushButton("Удалить выбранное")
            def remove():
                index = listing.currentRow()
                if index >= 0:
                    del self.store.data[key][index]
                    self.store.save()
                    populate()
                    if key == "bookmarks": self.refresh_bookmarks()
                    self.refresh_completion()
            b.clicked.connect(remove)
            row.addWidget(b)
        b = QPushButton("Закрыть")
        b.clicked.connect(dialog.accept)
        row.addWidget(b)
        dialog.exec()

    def history(self): self.list_dialog("history", "История")
    def bookmarks(self): self.list_dialog("bookmarks", "Закладки")
    def downloads(self): self.list_dialog("downloads", "Загрузки")
    def quarantine(self): self.list_dialog("quarantine", "Карантин доменов")

    def download(self, item):
        suggested = str(Path.home() / "Downloads" / item.downloadFileName())
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить файл", suggested)
        if not path:
            item.cancel()
            return
        p = Path(path)
        item.setDownloadDirectory(str(p.parent))
        item.setDownloadFileName(p.name)
        record = {"filename": p.name, "url": item.url().toString(), "path": str(p),
                  "time": now(), "status": "downloading"}
        self.store.data["downloads"].insert(0, record)
        def finished():
            if item.isFinished():
                record["status"] = "completed" if item.receivedBytes() == item.totalBytes() or item.totalBytes() < 0 else "failed"
                self.store.save()
                self.statusBar().showMessage("Загрузка завершена", 4000)
        item.isFinishedChanged.connect(finished)
        item.accept()
        self.store.save()

    def settings(self):
        settings = self.store.data["settings"]
        dialog = QDialog(self)
        dialog.setWindowTitle("Настройки Robail")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Поисковая система"))
        engine = QComboBox()
        engine.addItems(list(SEARCH))
        engine.setCurrentText(settings.get("engine", "DuckDuckGo"))
        layout.addWidget(engine)
        layout.addWidget(QLabel("Тема"))
        theme = QComboBox()
        theme.addItems(["dark", "light"])
        theme.setCurrentText(settings.get("theme", "dark"))
        layout.addWidget(theme)
        checks = {}
        for key, label in [
            ("bookmarks_bar", "Панель закладок"), ("anti_tracking", "Удалять метки отслеживания и отправлять DNT/GPC"),
            ("block_ads", "Блокировать запросы к известным рекламным доменам"),
            ("block_ru", "Блокировать домены .ru, .su и .рф"),
            ("https_only", "Разрешать только HTTPS"),
            ("restore_session", "Восстанавливать вкладки при запуске"),
            ("anti_phishing", "Предупреждать о подозрительных именах доменов")]:
            cb = QCheckBox(label)
            cb.setChecked(bool(settings.get(key)))
            checks[key] = cb
            layout.addWidget(cb)
        layout.addWidget(QLabel("Разрешённые домены через запятую"))
        allow = QLineEdit(", ".join(settings.get("whitelist", [])))
        layout.addWidget(allow)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.Accepted:
            settings.update({key: cb.isChecked() for key, cb in checks.items()})
            settings.update(engine=engine.currentText(), theme=theme.currentText(),
                            whitelist=[x.strip().lower() for x in allow.text().split(",") if x.strip()])
            self.store.save()
            self.refresh_bookmarks()
            apply_theme(settings["theme"], settings)

    def notes(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Заметки Robail")
        dialog.resize(800, 500)
        layout = QVBoxLayout(dialog)
        split = QSplitter()
        listing = QListWidget()
        editor = QPlainTextEdit()
        split.addWidget(listing)
        split.addWidget(editor)
        split.setStretchFactor(1, 3)
        layout.addWidget(split)
        records = self.store.data["notes"]
        def fill():
            listing.blockSignals(True)
            listing.clear()
            for n in records: listing.addItem(n.get("title", "Заметка"))
            listing.blockSignals(False)
        def select(index):
            editor.blockSignals(True)
            editor.setPlainText(records[index]["content"] if 0 <= index < len(records) else "")
            editor.blockSignals(False)
        def changed():
            index = listing.currentRow()
            if 0 <= index < len(records):
                content = editor.toPlainText()
                title = (content.splitlines() or [""])[0].lstrip("# ").strip()[:50] or "Заметка"
                records[index].update(title=title, content=content, time=now())
                listing.item(index).setText(title)
                self.store.save()
        listing.currentRowChanged.connect(select)
        editor.textChanged.connect(changed)
        row = QHBoxLayout()
        layout.addLayout(row)
        def new():
            records.insert(0, {"id": uid(), "title": "Заметка", "content": "", "time": now()})
            self.store.save()
            fill()
            listing.setCurrentRow(0)
            select(0)
        def delete():
            i = listing.currentRow()
            if i >= 0:
                del records[i]
                self.store.save()
                fill()
                listing.setCurrentRow(0 if records else -1)
                select(listing.currentRow())
        def export():
            i = listing.currentRow()
            if i < 0: return
            path, _ = QFileDialog.getSaveFileName(dialog, "Экспорт", "note.txt", "Text (*.txt);;Markdown (*.md)")
            if path:
                try: Path(path).write_text(records[i]["content"], encoding="utf-8")
                except OSError as exc: QMessageBox.warning(dialog, "Ошибка", str(exc))
        for title, fn in [("Новая", new), ("Удалить", delete), ("Экспорт", export), ("Закрыть", dialog.accept)]:
            b = QPushButton(title)
            b.clicked.connect(fn)
            row.addWidget(b)
        fill()
        if records:
            listing.setCurrentRow(0)
            select(0)
        dialog.exec()

    def reader(self):
        tab = self.current()
        if not tab or tab.is_home(): return
        script = """(() => { const root = document.querySelector('article, main, [role=main]') || document.body;
        if (!root) return ''; const copy = root.cloneNode(true);
        copy.querySelectorAll('script,style,nav,footer,aside,header').forEach(e => e.remove());
        return copy.textContent.replace(/\\s+/g,' ').trim(); })()"""
        title = tab.view.title()
        def display(content):
            dialog = QDialog(self)
            dialog.setWindowTitle("Режим чтения")
            dialog.resize(740, 600)
            layout = QVBoxLayout(dialog)
            heading = QLabel(title)
            heading.setWordWrap(True)
            heading.setStyleSheet("font-size: 22px; font-weight: bold;")
            layout.addWidget(heading)
            body = QPlainTextEdit()
            body.setReadOnly(True)
            body.setPlainText(content or "Текст страницы недоступен.")
            layout.addWidget(body)
            dialog.exec()
        tab.page().runJavaScript(script, display)

    def devtools(self):
        tab = self.current()
        if not tab or tab.is_home(): return
        if getattr(self, "tools_window", None):
            self.tools_window.show()
            self.tools_window.raise_()
            return
        self.tools_window = QWebEngineView()
        self.tools_window.setWindowTitle("Robail DevTools")
        self.tools_window.resize(900, 600)
        self.tools_window.page().setInspectedPage(tab.page())
        self.tools_window.show()

    def quarantine_current(self):
        tab = self.current()
        if not tab or tab.is_home(): return
        host = tab.view.url().host().lower()
        if host and host not in self.store.data["quarantine"]:
            self.store.data["quarantine"].append(host)
            self.store.save()
            self.home()

    def assistant(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Астра")
        dialog.resize(620, 540)
        layout = QVBoxLayout(dialog)
        chat = QPlainTextEdit()
        chat.setReadOnly(True)
        layout.addWidget(chat)
        context = QCheckBox("Передать адрес и заголовок текущей страницы в Gemini")
        layout.addWidget(context)
        speech = QCheckBox("Озвучивать ответы")
        layout.addWidget(speech)
        entry = QLineEdit()
        entry.setPlaceholderText("Сообщение для Астры")
        layout.addWidget(entry)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        send = QPushButton("Отправить")
        mic = QPushButton("Голосовой ввод")
        controls.addWidget(mic)
        controls.addWidget(send)
        messages = self.chat_history
        jobs = []
        speaker = []
        for message in messages:
            chat.appendPlainText(("Вы: " if message["role"] == "user" else "Астра: ") +
                                 message["parts"][0].get("text", ""))
        def finish(result, ok):
            from shiboken6 import isValid
            if not isValid(chat) or not isValid(send): return
            send.setEnabled(True)
            chat.appendPlainText("Астра: " + result)
            if ok:
                messages.append({"role": "model", "parts": [{"text": result}]})
                if speech.isChecked():
                    try:
                        from PySide6.QtTextToSpeech import QTextToSpeech
                        if not speaker: speaker.append(QTextToSpeech(dialog))
                        speaker[0].say(result)
                    except Exception as exc:
                        chat.appendPlainText("Ошибка озвучивания: " + str(exc))
            elif messages and messages[-1]["role"] == "user":
                messages.pop()
        def ask():
            prompt = entry.text().strip()
            if not prompt: return
            key = os.environ.get("GEMINI_API_KEY", "").strip()
            if not key:
                chat.appendPlainText("Для подключения задайте переменную окружения GEMINI_API_KEY и перезапустите программу.")
                return
            entry.clear()
            chat.appendPlainText("Вы: " + prompt)
            tab = self.current()
            if context.isChecked() and tab and not tab.is_home():
                prompt += "\nСтраница: " + tab.view.title() + " " + tab.view.url().toString()
            messages.append({"role": "user", "parts": [{"text": prompt}]})
            job = AIJob(key, list(messages[-20:]))
            jobs.append(job)
            job.signals.done.connect(finish)
            send.setEnabled(False)
            QThreadPool.globalInstance().start(job)
        send.clicked.connect(ask)
        entry.returnPressed.connect(ask)
        def voice_input():
            key = os.environ.get("GEMINI_API_KEY", "").strip()
            if not key:
                chat.appendPlainText("Для голосового ввода нужен GEMINI_API_KEY.")
                return
            try:
                from voice import Recorder
                recorder = Recorder(dialog, key)
                if recorder.exec() == QDialog.Accepted:
                    entry.setText(recorder.result_text)
                recorder.cleanup()
            except Exception as exc:
                chat.appendPlainText("Ошибка голосового ввода: " + str(exc))
        mic.clicked.connect(voice_input)
        dialog.exec()

    def arcade(self):
        from arcade import ArcadeDialog
        dialog = ArcadeDialog(self)
        dialog.exec()

    def store_dialog(self):
        settings = self.store.data["settings"]
        dialog = QDialog(self)
        dialog.setWindowTitle("Магазин Rabadail")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Встроенные модули Robail"))
        shield = QCheckBox("Robail Shield — блокировка известных рекламных доменов")
        shield.setChecked(settings.get("block_ads", True))
        layout.addWidget(shield)
        sponsor = QCheckBox("SponsorBlock — пропуск рекламных вставок YouTube")
        sponsor.setChecked(settings.get("sponsorblock", False))
        layout.addWidget(sponsor)
        layout.addWidget(QLabel("Для SponsorBlock передаётся префикс хеша ID видео сервису sponsor.ajay.app."))
        gx = QCheckBox("RBL GX — цветное оформление")
        gx.setChecked(settings.get("gx", False))
        layout.addWidget(gx)
        accent = QComboBox()
        colors = {"Cyber Red": "#ff003c", "Neon Purple": "#a855f7", "Cyber Cyan": "#00f0ff"}
        accent.addItems(list(colors))
        accent.setCurrentText(next((name for name, value in colors.items()
                                    if value == settings.get("accent")), "Cyber Red"))
        layout.addWidget(accent)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.Accepted:
            settings.update(block_ads=shield.isChecked(), sponsorblock=sponsor.isChecked(),
                            gx=gx.isChecked(), accent=colors[accent.currentText()])
            self.store.save()
            apply_theme(settings["theme"], settings)
            for i in range(self.tabs.count()): self.tabs.widget(i).sponsor_update(loaded=True)

    def weather(self):
        from services import Job, weather
        city, ok = QInputDialog.getText(self, "Погода", "Город")
        if not ok or not city.strip(): return
        dialog = QDialog(self)
        dialog.setWindowTitle("Погода")
        layout = QVBoxLayout(dialog)
        label = QLabel("Загрузка…")
        label.setWordWrap(True)
        layout.addWidget(label)
        job = Job(weather, city.strip())
        job.signals.done.connect(lambda value, ok: label.setText(str(value) if ok else "Ошибка: " + str(value)))
        QThreadPool.globalInstance().start(job)
        dialog.exec()

    def news(self):
        from services import Job, news
        dialog = QDialog(self)
        dialog.setWindowTitle("Hacker News")
        dialog.resize(700, 500)
        layout = QVBoxLayout(dialog)
        status = QLabel("Загрузка…")
        listing = QListWidget()
        layout.addWidget(status)
        layout.addWidget(listing)
        stories = []
        def loaded(value, ok):
            if not ok:
                status.setText("Ошибка: " + str(value))
                return
            stories.extend(value)
            for story in stories: listing.addItem(story["title"])
            status.setText("Двойной щелчок открывает новость")
        def open_story():
            index = listing.currentRow()
            if index < 0: return
            story = stories[index]
            url = story.get("url") or f"https://news.ycombinator.com/item?id={story['id']}"
            if urlsplit(url).scheme in ("http", "https"):
                self.add_tab(url)
                dialog.accept()
        listing.itemDoubleClicked.connect(lambda _: open_story())
        button = QPushButton("Открыть")
        button.clicked.connect(open_story)
        layout.addWidget(button)
        job = Job(news)
        job.signals.done.connect(loaded)
        QThreadPool.globalInstance().start(job)
        dialog.exec()

def apply_theme(theme, settings=None):
    app = QApplication.instance()
    if theme == "light":
        app.setStyleSheet("""
        QWidget { background: #f0eff7; color: #242339; font-size: 13px; }
        QLineEdit, QPlainTextEdit, QListWidget, QComboBox { background: white; border: 1px solid #c1bbd4; border-radius: 6px; padding: 6px; }
        QPushButton, QToolButton { background: #e0d9f3; border: 1px solid #bcb2d4; border-radius: 7px; padding: 7px 12px; }
        QTabBar::tab { background: #e0d9f3; padding: 9px 16px; }
        QTabBar::tab:selected { background: #cbb9ef; }
        """)
    else:
        app.setStyleSheet(STYLE)
    if settings and settings.get("gx"):
        accent = settings.get("accent", "#ff003c")
        if accent not in ("#ff003c", "#a855f7", "#00f0ff"): accent = "#ff003c"
        app.setStyleSheet(app.styleSheet() + f"""
        QTabBar::tab:selected {{ border-bottom: 3px solid {accent}; }}
        QPushButton:hover {{ border: 1px solid {accent}; }}
        QLineEdit:focus {{ border: 1px solid {accent}; }}
        """)

def main():
    QApplication.setOrganizationName("Robail")
    QApplication.setApplicationName("RobailPython")
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(resource("robail_logo.png"))))
    window = Browser()
    apply_theme(window.store.data["settings"].get("theme", "dark"), window.store.data["settings"])
    window.show()
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())

"""Optional microphone recording and Gemini transcription."""
import base64
import json
import os
import tempfile
import urllib.request
from pathlib import Path
from PySide6.QtCore import QUrl, QThreadPool
from PySide6.QtMultimedia import (QAudioInput, QMediaCaptureSession, QMediaRecorder,
                                   QMediaFormat, QMediaDevices)
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton
from services import Job

def transcribe(key, audio):
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    if not model.replace("-", "").replace(".", "").isalnum():
        raise ValueError("Некорректное имя модели")
    body = {"contents": [{"role": "user", "parts": [
        {"text": "Расшифруй речь дословно. Верни только текст речи."},
        {"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(audio).decode("ascii")}}
    ]}]}
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=60) as response:
        data = json.load(response)
    return "\n".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])

class Recorder(QDialog):
    def __init__(self, parent, key):
        super().__init__(parent)
        self.key = key
        self.result_text = ""
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "recording.wav"
        self.setWindowTitle("Голосовой ввод")
        layout = QVBoxLayout(self)
        self.status = QLabel("Запись начнётся после нажатия кнопки.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.record = QPushButton("Начать запись")
        self.stop = QPushButton("Остановить")
        self.send = QPushButton("Отправить запись в Gemini")
        for button in (self.record, self.stop, self.send): layout.addWidget(button)
        self.stop.setEnabled(False)
        self.send.setEnabled(False)
        self.capture = QMediaCaptureSession(self)
        self.audio = QAudioInput(QMediaDevices.defaultAudioInput(), self)
        self.recorder = QMediaRecorder(self)
        fmt = QMediaFormat(QMediaFormat.Wave)
        self.recorder.setMediaFormat(fmt)
        self.capture.setAudioInput(self.audio)
        self.capture.setRecorder(self.recorder)
        self.recorder.setOutputLocation(QUrl.fromLocalFile(str(self.path)))
        self.record.clicked.connect(self.start_recording)
        self.stop.clicked.connect(self.recorder.stop)
        self.send.clicked.connect(self.send_recording)
        self.recorder.recorderStateChanged.connect(self.state_changed)
        self.recorder.errorOccurred.connect(self.error)

    def start_recording(self):
        if QMediaDevices.defaultAudioInput().isNull():
            self.status.setText("Микрофон не найден.")
            return
        self.recorder.record()

    def state_changed(self, state):
        active = state == QMediaRecorder.RecordingState
        self.record.setEnabled(not active)
        self.stop.setEnabled(active)
        self.send.setEnabled(not active and self.path.exists())
        self.status.setText("Идёт запись…" if active else "Запись остановлена.")

    def error(self, code, message):
        self.status.setText("Ошибка записи: " + message)

    def send_recording(self):
        try:
            if self.path.stat().st_size > 20 * 1024 * 1024:
                raise ValueError("Запись слишком большая")
            audio = self.path.read_bytes()
        except (OSError, ValueError) as exc:
            self.status.setText(str(exc))
            return
        job = Job(transcribe, self.key, audio)
        job.signals.done.connect(self.transcribed)
        self.send.setEnabled(False)
        self.record.setEnabled(False)
        self.status.setText("Расшифровка…")
        QThreadPool.globalInstance().start(job)

    def transcribed(self, value, ok):
        if ok:
            self.result_text = str(value)
            self.accept()
        else:
            self.status.setText("Ошибка: " + str(value))
            self.send.setEnabled(True)
            self.record.setEnabled(True)

    def done(self, result):
        self.recorder.stop()
        super().done(result)

    def cleanup(self):
        try:
            self.temp.cleanup()
        except OSError:
            pass

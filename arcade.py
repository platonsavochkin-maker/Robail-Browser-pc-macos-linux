"""Qt implementations of Neon Snake, Cyber Runner and Clan Wars."""
import random
from PySide6.QtCore import Qt, QTimer, QRectF
from PySide6.QtGui import QPainter, QColor, QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QDialog, QTabWidget, QPlainTextEdit)

class Canvas(QWidget):
    def __init__(self, mode):
        super().__init__()
        self.mode = mode
        self.setMinimumSize(400, 400)
        self.setFocusPolicy(Qt.StrongFocus)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.reset()

    def reset(self):
        self.timer.stop()
        self.snake = [(10, 10)]
        self.direction = self.pending = (0, 1)
        self.food = (5, 5)
        self.score = 0
        self.dead = False
        self.running = self.mode == "snake"
        self.obstacle = 400
        self.jump_time = 0
        if self.running: self.timer.start(110)
        self.setFocus()
        self.update()

    def jump(self):
        if not self.running:
            self.reset()
            self.running = True
            self.timer.start(20)
        elif not self.jump_time:
            self.jump_time = 25

    def tick(self):
        if self.mode == "snake":
            self.direction = self.pending
            head = tuple(a + b for a, b in zip(self.snake[0], self.direction))
            eating = head == self.food
            body = self.snake if eating else self.snake[:-1]
            if not all(0 <= v < 20 for v in head) or head in body:
                self.end()
                return
            self.snake.insert(0, head)
            if eating:
                self.score += 1
                free = [(r, c) for r in range(20) for c in range(20) if (r, c) not in self.snake]
                if not free:
                    self.end()
                    return
                self.food = random.choice(free)
            else:
                self.snake.pop()
        else:
            self.obstacle -= 8
            if self.jump_time: self.jump_time -= 1
            if 30 < self.obstacle < 65 and not self.jump_time:
                self.end()
                return
            if self.obstacle <= 0:
                self.obstacle = 400
                self.score += 10
        self.update()

    def end(self):
        self.dead = True
        self.running = False
        self.timer.stop()
        self.update()

    def keyPressEvent(self, event):
        if self.mode == "runner" and event.key() in (Qt.Key_Space, Qt.Key_Up):
            self.jump()
            return
        directions = {Qt.Key_Up: (-1, 0), Qt.Key_Down: (1, 0),
                      Qt.Key_Left: (0, -1), Qt.Key_Right: (0, 1)}
        d = directions.get(event.key())
        if self.mode == "snake" and d and d != tuple(-v for v in self.direction):
            self.pending = d
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if self.mode == "runner": self.jump()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#202435"))
        p.scale(self.width() / 400, self.height() / 400)
        def box(x, y, w, h, color):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(x, y, w, h), 4, 4)
        if self.mode == "snake":
            for i, (r, c) in enumerate(self.snake):
                box(c*20+1, r*20+1, 18, 18, "#44e6ad" if i == 0 else "#23a87e")
            r, c = self.food
            box(c*20+3, r*20+3, 14, 14, "#f04d83")
        else:
            box(0, 340, 400, 2, "#626780")
            height = 0 if not self.jump_time else 70 * (1 - abs(self.jump_time - 12) / 13)
            box(32, 308-height, 32, 32, "#5dcaff")
            box(self.obstacle, 308, 20, 32, "#f04d83")
        p.setPen(QColor("#ffffff"))
        p.setFont(QFont("Segoe UI", 13))
        p.drawText(12, 24, f"Счёт: {self.score}")
        if self.dead or not self.running:
            p.drawText(QRectF(0, 160, 400, 60), Qt.AlignCenter,
                       "Игра окончена" if self.dead else "Пробел или щелчок для старта")
        p.end()

class Clan(QWidget):
    sectors = ["Цитадель Нео-Сити", "Энерго-Вышка", "Кибер-Рудник",
               "Защитный Бастион", "Ядро Матрицы Астра"]
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.map = QLabel()
        self.map.setWordWrap(True)
        layout.addWidget(self.map)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.actions = []
        for label, action in [("Штурм", "attack"), ("Щит", "shield"), ("Захват", "capture"),
                              ("Призыв", "recruit"), ("Залп", "ultimate")]:
            b = QPushButton(label)
            b.clicked.connect(lambda checked=False, a=action: self.turn(a))
            row.addWidget(b)
            self.actions.append(b)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log)
        b = QPushButton("Новая битва")
        b.clicked.connect(self.reset)
        layout.addWidget(b)
        self.reset()

    def reset(self):
        self.hp, self.enemy = 100, 100
        self.army, self.enemy_army = 60, 60
        self.gold, self.charge, self.round = 120, 30, 1
        self.shield = self.enemy_shield = False
        self.owners = ["Вы", "Нейтральный", "Нейтральный", "Нейтральный", "Астра"]
        self.log.setPlainText("Битва кланов началась.")
        self.render()

    def render(self):
        self.status.setText(f"Ход {self.round}  |  Цитадель {self.hp}/100  |  Астра {self.enemy}/100\n"
            f"Армия {self.army}  |  Золото {self.gold}  |  Заряд {self.charge}%")
        self.map.setText("\n".join(f"{name} — {owner}" for name, owner in zip(self.sectors, self.owners)))
        for b in self.actions: b.setEnabled(self.hp > 0 and self.enemy > 0)

    def turn(self, action):
        if self.hp <= 0 or self.enemy <= 0: return
        if action == "attack":
            damage = int(16 + self.army / 8 + random.random()*12)
            if self.enemy_shield: damage = int(damage*.3)
            self.enemy_shield = False
            self.enemy = max(0, self.enemy-damage)
            self.log.appendPlainText(f"Штурм: {damage} урона.")
        elif action == "shield":
            self.shield = True
            self.hp = min(100, self.hp+10)
            self.log.appendPlainText("Щит активирован, +10 HP.")
        elif action == "capture":
            if "Нейтральный" in self.owners or "Астра" in self.owners:
                i = next(i for i, x in enumerate(self.owners) if x != "Вы")
                self.owners[i] = "Вы"
                self.army += 15
                self.log.appendPlainText(f"Захвачен сектор {self.sectors[i]}.")
            else: return
        elif action == "recruit":
            if self.gold < 50:
                self.log.appendPlainText("Нужно 50 золота.")
                return
            self.gold -= 50
            self.army += 30
            self.log.appendPlainText("Призвано 30 воинов.")
        elif action == "ultimate":
            if self.charge < 100:
                self.log.appendPlainText("Заряд ещё не накоплен.")
                return
            self.charge = 0
            self.enemy = max(0, self.enemy-45)
            self.log.appendPlainText("Залп: 45 урона.")
        if self.enemy > 0:
            self.gold += 20 + self.owners.count("Вы") * 10
            self.charge = min(100, self.charge+15)
            roll = random.random()
            if self.enemy < 35 and not self.enemy_shield and roll > .3:
                self.enemy_shield = True
                self.log.appendPlainText("Астра активировала щит.")
            elif roll > .65 and any(x != "Астра" for x in self.owners):
                i = random.choice([i for i, x in enumerate(self.owners) if x != "Астра"])
                self.owners[i] = "Астра"
                self.enemy_army += 15
                self.log.appendPlainText(f"Астра захватила {self.sectors[i]}.")
            elif roll > .35:
                self.enemy_army += 25
                self.log.appendPlainText("Астра призвала воинов.")
            else:
                damage = int(15 + self.enemy_army/10 + random.random()*10)
                if self.shield: damage = int(damage*.3)
                self.shield = False
                self.hp = max(0, self.hp-damage)
                self.log.appendPlainText(f"Атака Астры: {damage} урона.")
            self.round += 1
        if self.enemy <= 0: self.log.appendPlainText("Победа!")
        if self.hp <= 0: self.log.appendPlainText("Поражение.")
        self.render()

class ArcadeDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Аркада Robail")
        self.resize(620, 560)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        tabs.addTab(Clan(), "Война кланов")
        for mode, title, hint in [("snake", "Neon Snake", "Управление стрелками"),
                                 ("runner", "Cyber Runner", "Пробел или щелчок для прыжка")]:
            panel = QWidget()
            col = QVBoxLayout(panel)
            canvas = Canvas(mode)
            col.addWidget(canvas)
            col.addWidget(QLabel(hint))
            button = QPushButton("Начать заново")
            button.setFocusPolicy(Qt.NoFocus)
            button.clicked.connect(canvas.reset)
            col.addWidget(button)
            tabs.addTab(panel, title)
            if mode == "snake": snake = canvas
            else: runner = canvas
        from game2048 import Game
        tabs.addTab(Game(), "2048")
        def switched(index):
            if index != 1: snake.timer.stop()
            elif not snake.dead: snake.timer.start(110)
            if index != 2: runner.timer.stop()
            elif runner.running: runner.timer.start(20)
            if index == 1: snake.setFocus()
            if index == 2: runner.setFocus()
            if index == 3: tabs.widget(3).setFocus()
        tabs.currentChanged.connect(switched)
        snake.timer.stop()
        self.board = tabs

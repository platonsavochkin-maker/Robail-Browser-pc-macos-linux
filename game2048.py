"""Robail 2048 board and Qt interface."""
import random

def merge(line):
    values = [v for v in line if v]
    out = []
    score = 0
    i = 0
    while i < len(values):
        if i + 1 < len(values) and values[i] == values[i + 1]:
            value = values[i] * 2
            out.append(value)
            score += value
            i += 2
        else:
            out.append(values[i])
            i += 1
    return out + [0] * (len(line) - len(out)), score

def move(board, direction):
    result = [row[:] for row in board]
    score = 0
    for i in range(4):
        coords = [(i, j) if direction in ("left", "right") else (j, i) for j in range(4)]
        if direction in ("right", "down"): coords.reverse()
        line, gained = merge([board[r][c] for r, c in coords])
        score += gained
        for (r, c), v in zip(coords, line): result[r][c] = v
    return result, score

def spawn(board):
    empty = [(r, c) for r in range(4) for c in range(4) if not board[r][c]]
    if empty:
        r, c = random.choice(empty)
        board[r][c] = 4 if random.random() < 0.1 else 2

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QGridLayout, QLabel, QPushButton

class Game(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        self.score_label = QLabel()
        self.score_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.score_label)
        grid = QGridLayout()
        layout.addLayout(grid, 1)
        self.cells = []
        for r in range(4):
            row = []
            for c in range(4):
                cell = QLabel()
                cell.setAlignment(Qt.AlignCenter)
                cell.setMinimumSize(50, 50)
                grid.addWidget(cell, r, c)
                row.append(cell)
            self.cells.append(row)
        self.hint = QLabel("Используйте стрелки на клавиатуре")
        self.hint.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.hint)
        reset = QPushButton("Начать заново")
        reset.clicked.connect(self.reset)
        reset.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(reset)
        self.setFocusPolicy(Qt.StrongFocus)
        self.reset()
        self.setFocus()

    def reset(self):
        self.hint.setText("Используйте стрелки на клавиатуре")
        self.board = [[0] * 4 for _ in range(4)]
        self.score = 0
        spawn(self.board)
        spawn(self.board)
        self.render()
        self.setFocus()

    def render(self):
        colors = {0: "#303448", 2: "#504365", 4: "#65527e", 8: "#7855ad",
                  16: "#8b4bbb", 32: "#a341ac", 64: "#bc397f"}
        for r in range(4):
            for c in range(4):
                value = self.board[r][c]
                cell = self.cells[r][c]
                cell.setText(str(value) if value else "")
                cell.setStyleSheet(f"background: {colors.get(value, '#c34b62')}; color: white; border-radius: 8px; font-size: 24px; font-weight: bold;")
        self.score_label.setText(f"Robail 2048   ·   Счёт: {self.score}")

    def keyPressEvent(self, event):
        keys = {Qt.Key_Left: "left", Qt.Key_Right: "right", Qt.Key_Up: "up", Qt.Key_Down: "down"}
        if event.key() not in keys:
            return super().keyPressEvent(event)
        board, gained = move(self.board, keys[event.key()])
        if board != self.board:
            self.board = board
            self.score += gained
            spawn(self.board)
            self.render()
        if all(move(self.board, d)[0] == self.board for d in keys.values()):
            self.hint.setText("Ходов больше нет")

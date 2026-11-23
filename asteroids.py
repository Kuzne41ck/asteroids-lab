"""Запуск игры «Астероиды». Интерфейс использует стандартный Tkinter."""

from math import cos, sin, tau
from pathlib import Path
from time import perf_counter
import tkinter as tk

import settings as cfg
from model import Game


ASSETS = Path(__file__).resolve().parent / "assets"
CX, CY = cfg.WIDTH // 2, cfg.HEIGHT // 2
BANNER = (CX - cfg.BANNER_W // 2, CY - cfg.BANNER_H // 2,
          CX + cfg.BANNER_W // 2, CY + cfg.BANNER_H // 2)


def load_tiles(name, count):
    """Разрезать горизонтальный PNG-атлас на отдельные изображения Tk."""
    sheet = tk.PhotoImage(file=str(ASSETS / name))
    frames = []
    for index in range(count):
        frame = tk.PhotoImage(width=cfg.TILE, height=cfg.TILE)
        left = index * cfg.TILE
        frame.tk.call(frame, "copy", sheet, "-from", left, 0,
                      left + cfg.TILE, cfg.TILE)
        frames.append(frame)
    return frames


def copies(x, y, radius):
    """Выдать видимые копии объекта у краёв и в углах тора."""
    xs, ys = [x], [y]
    if x < radius:
        xs.append(x + cfg.WIDTH)
    if x > cfg.WIDTH - radius:
        xs.append(x - cfg.WIDTH)
    if y < radius:
        ys.append(y + cfg.HEIGHT)
    if y > cfg.HEIGHT - radius:
        ys.append(y - cfg.HEIGHT)
    return ((px, py) for px in xs for py in ys)


class Window:
    """Окно Tk, обработчики ввода и отрисовка состояния игры."""

    def __init__(self, root):
        """Загрузить изображения, связать события и запустить таймер."""
        self.root = root
        root.title("Астероиды")
        root.resizable(False, False)
        self.canvas = tk.Canvas(root, width=cfg.WIDTH, height=cfg.HEIGHT,
                                highlightthickness=0, bg="#071120")
        self.canvas.pack()
        self.space = tk.PhotoImage(file=str(ASSETS / "orbit.png"))
        self.dust = tk.PhotoImage(file=str(ASSETS / "dust.png"))
        self.rocks = [load_tiles(name, cfg.ROCK_FRAMES)
                      for name in ("rock.png", "rock1.png", "rock2.png")]
        self.blasts = load_tiles("blast.png", cfg.BLAST_FRAMES)
        self.game = Game()
        self.keys = set()
        self.pending_fire = False
        self.finished = False
        self.offset = 0
        self.last = perf_counter()
        self.canvas.create_image(0, 0, anchor="nw", image=self.space)
        self.layers = [self.canvas.create_image(x, 0, anchor="nw",
                                                image=self.dust)
                       for x in (0, cfg.WIDTH)]
        root.bind("<KeyPress>", self.press)
        root.bind("<KeyRelease>", self.release)
        root.bind("<FocusOut>", self.clear_keys)
        self.canvas.bind("<Button-1>", self.click)
        self.tick()

    def clear_keys(self, event):
        """Снять управление при потере фокуса окна."""
        self.keys.clear()
        self.pending_fire = False

    def press(self, event):
        """Запомнить нажатие и сохранить короткий импульс выстрела."""
        if self.game.active:
            if event.keysym == "space" and "space" not in self.keys:
                self.pending_fire = True
            self.keys.add(event.keysym)

    def release(self, event):
        """Снять признак нажатой клавиши."""
        self.keys.discard(event.keysym)

    def click(self, event):
        """Начать партию только по щелчку внутри прямоугольника заставки."""
        left, top, right, bottom = BANNER
        if (not self.game.active and left <= event.x <= right
                and top <= event.y <= bottom):
            self.clear_keys(event)
            self.canvas.focus_set()
            self.game.start()
            self.last = perf_counter()

    def tick(self):
        """Продвинуть физику малыми шагами и отрисовать очередной кадр."""
        now = perf_counter()
        dt = min(now - self.last, 0.1)
        self.last = now
        self.offset = (self.offset + dt * cfg.DUST_SPEED) % cfg.WIDTH
        remaining = dt
        while self.game.active and remaining > 0:
            step = min(remaining, cfg.MAX_STEP)
            turn = int("Right" in self.keys) - int("Left" in self.keys)
            self.game.step(step, turn, "Up" in self.keys,
                           "space" in self.keys or self.pending_fire)
            self.pending_fire = False
            remaining -= step
            if not self.game.active:
                self.finished = True
        self.draw()
        self.root.after(round(1000 / cfg.FPS), self.tick)

    def label(self, x, y, text, size, color, **options):
        """Разместить текст текущего кадра."""
        self.canvas.create_text(x, y, text=text, fill=color,
                                font=("Segoe UI", size), tags="frame",
                                **options)

    def ship(self, x, y):
        """Нарисовать повёрнутый корпус, кабину и пламя работающего мотора."""
        angle = self.game.ship.angle
        dx, dy = cos(angle), sin(angle)

        def polygon(vertices, color, outline):
            """Перевести вершины из системы корабля в координаты экрана."""
            points = []
            for u, v in vertices:
                points.extend((x + u * dx - v * dy, y + u * dy + v * dx))
            self.canvas.create_polygon(points, fill=color, outline=outline,
                                       tags="frame")

        throttle = self.game.ship.throttle
        if throttle:
            tip = -15 - throttle * (16 + 3 * sin(self.last * 83))
            polygon([(-12, -4), (tip, 0), (-12, 4)], "#468dec", "")
            polygon([(-12, -2), ((tip-12)/2, 0), (-12, 2)], "#dcfaff", "")
        for side in (-1, 1):
            # Освещённость борта зависит от ориентации относительно солнца.
            lit = side * (dy - dx) > 0
            hull = "#afbac2" if lit else "#636f80"
            polygon([(9, side*3), (-10, side*15), (-15, side*14),
                     (-10, side*4)], hull, "#435063")
            polygon([(-5, side*9), (-11, side*13), (-10, side*10)],
                    "#d98649", "")
            polygon([(-4, side*6), (-14, side*7), (-16, side*4),
                     (-5, side*3)], "#424d59", "#8292a0")
        polygon([(cfg.NOSE, 0), (4, -5), (-13, -4), (-12, 4), (4, 5)],
                "#a9b4bc", "#424e5b")
        polygon([(cfg.NOSE, 0), (-10, 0), (-12, 4), (4, 5)],
                "#707e90", "")
        polygon([(11, 0), (3, -3), (-3, -2), (-3, 2), (3, 3)],
                "#194055", "#82a4b7")
        polygon([(8, 0), (2, -2), (-2, -1)], "#bcecf4", "")
        if self.game.ship.grace > 0:
            self.canvas.create_oval(x - 25, y - 25, x + 25, y + 25,
                                    outline="#5fb9dc", tags="frame")

    def sprite(self, obj, image):
        """Нарисовать тайл и его видимые копии у границы."""
        for x, y in copies(obj.x, obj.y, cfg.TILE / 2):
            self.canvas.create_image(x, y, image=image, tags="frame")

    def draw(self):
        """Нарисовать фон, объекты партии либо заставку и индикаторы."""
        cv, game = self.canvas, self.game
        cv.delete("frame")
        for index, layer in enumerate(self.layers):
            cv.coords(layer, index * cfg.WIDTH - int(self.offset), 0)
        if game.active:
            for rock in game.rocks:
                index = int(rock.angle / tau * cfg.ROCK_FRAMES)
                self.sprite(rock, self.rocks[rock.kind][index % cfg.ROCK_FRAMES])
            for p in game.particles:
                palette = (("#524f52", "#867976", "#d19566", "#ffe5af")
                           if p.debris else
                           ("#324267", "#5076b3", "#80c4ec", "#d7f4ff"))
                color = palette[min(3, int(4 * p.life / p.duration))]
                for x, y in copies(p.x, p.y, 5):
                    cv.create_line(x, y, x - p.vx * .011, y - p.vy * .011,
                                   fill=color, width=2, tags="frame")
            for blast in game.blasts:
                self.sprite(blast, self.blasts[blast.frame])
            for shot in game.shots:
                r = cfg.SHOT_RADIUS
                for x, y in copies(shot.x, shot.y, 16):
                    cv.create_line(x-shot.vx*.032, y-shot.vy*.032, x, y,
                                   width=2, fill="#ffad60", tags="frame")
                    cv.create_oval(x-r, y-r, x+r, y+r, fill="#fff2a4",
                                   outline="#ffac50", tags="frame")
            for x, y in copies(game.ship.x, game.ship.y, 36):
                self.ship(x, y)
        else:
            cv.create_rectangle(*BANNER, fill="#101d32", outline="#648aa6",
                                width=2, tags="frame")
            self.label(CX, CY - 62,
                       "ИГРА ОКОНЧЕНА" if self.finished else "КОСМИЧЕСКАЯ АРКАДА",
                       11, "#80dcef")
            self.label(CX, CY - 17, "Астероиды", 34, "#f0f6fc")
            self.label(CX, CY + 34, "Щёлкните здесь, чтобы начать", 14,
                       "#c5e4f1")
            self.label(CX, CY + 76, "← →  поворот     ↑  тяга     Пробел  огонь",
                       10, "#9cb4c9")
        self.label(22, 18, f"Жизни   {game.lives}", 15, "#e6f7ff", anchor="nw")
        self.label(cfg.WIDTH - 22, 18, f"Очки   {game.score}", 15, "#e6f7ff",
                   anchor="ne")


if __name__ == "__main__":
    window = tk.Tk()
    Window(window)
    window.mainloop()

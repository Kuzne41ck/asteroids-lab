"""Модель игры: движение на торе, управление, столкновения и счёт."""

from dataclasses import dataclass
from math import cos, hypot, pi, sin, tau
from random import randrange, uniform

import settings as cfg


def distance(a, b):
    """Вернуть кратчайшее расстояние между центрами объектов на торе."""
    dx = (a.x - b.x + cfg.WIDTH / 2) % cfg.WIDTH - cfg.WIDTH / 2
    dy = (a.y - b.y + cfg.HEIGHT / 2) % cfg.HEIGHT - cfg.HEIGHT / 2
    return hypot(dx, dy)


@dataclass
class Body:
    """Движущийся объект с координатами и линейной скоростью."""

    x: float
    y: float
    vx: float = 0
    vy: float = 0

    def move(self, dt):
        """Переместить центр и перенести его через границы поля."""
        self.x = (self.x + self.vx * dt) % cfg.WIDTH
        self.y = (self.y + self.vy * dt) % cfg.HEIGHT


@dataclass
class Ship(Body):
    """Корабль игрока и оставшееся время защиты."""

    angle: float = -pi / 2
    grace: float = 0
    angular_speed: float = 0
    throttle: float = 0

    def steer(self, dt, turn, thrust):
        """Повернуть корабль и применить тягу либо торможение среды."""
        change = cfg.TURN_ACCEL * dt
        self.angular_speed += max(-change, min(change, turn * cfg.TURN
                                               - self.angular_speed))
        self.angle = (self.angle + self.angular_speed * dt) % tau
        self.throttle = max(0, min(1, self.throttle
                                   + (1 if thrust else -2) * dt / cfg.SPOOL_TIME))
        if thrust:
            self.vx += cos(self.angle) * cfg.THRUST * self.throttle * dt
            self.vy += sin(self.angle) * cfg.THRUST * self.throttle * dt
        speed = hypot(self.vx, self.vy)
        if speed:
            target = min(speed, cfg.MAX_SPEED)
            if not thrust:
                target = max(0, target - cfg.DRAG * dt)
            self.vx *= target / speed
            self.vy *= target / speed
        self.grace = max(0, self.grace - dt)
        self.move(dt)

    def fire(self):
        """Создать ракету у носа с постоянной скоростью вдоль оси корабля."""
        dx, dy = cos(self.angle), sin(self.angle)
        return Shot((self.x + cfg.NOSE * dx) % cfg.WIDTH,
                    (self.y + cfg.NOSE * dy) % cfg.HEIGHT,
                    cfg.SHOT_SPEED * dx, cfg.SHOT_SPEED * dy)


@dataclass
class Shot(Body):
    """Ракета с ограниченным временем полёта."""

    life: float = cfg.SHOT_LIFE


@dataclass
class Rock(Body):
    """Астероид с независимыми линейной и угловой скоростями."""

    angle: float = 0
    spin: float = 0
    kind: int = 0

    @classmethod
    def spawn(cls, ship):
        """Выбрать случайную позицию вне защищённой зоны вокруг корабля."""
        while True:
            rock = cls(uniform(0, cfg.WIDTH), uniform(0, cfg.HEIGHT))
            if distance(rock, ship) >= cfg.SPAWN_CLEARANCE:
                break
        heading = uniform(0, tau)
        rock.kind = randrange(len(cfg.ROCK_RADII))
        speed = uniform(*cfg.ROCK_SPEED)
        rock.vx, rock.vy = speed * cos(heading), speed * sin(heading)
        rock.angle = uniform(0, tau)
        rock.spin = uniform(*cfg.ROCK_SPIN) * (-1 if uniform(0, 1) < .5 else 1)
        return rock


@dataclass
class Blast:
    """Неподвижный взрыв, кадр которого определяется возрастом."""

    x: float
    y: float
    age: float = 0

    @property
    def frame(self):
        """Вернуть номер текущего тайла взрыва."""
        return int(self.age * cfg.BLAST_FPS)


@dataclass
class Particle(Body):
    """Осколок или частица выхлопа, сохраняющая скорость источника."""

    life: float = 0
    duration: float = 0
    debris: bool = False

    @classmethod
    def emit(cls, source, direction, speed, duration, offset=0, debris=False):
        """Добавить импульс выброса к скорости движущегося источника."""
        dx, dy = cos(direction), sin(direction)
        return cls(source.x + offset * dx, source.y + offset * dy,
                   source.vx + speed * dx, source.vy + speed * dy,
                   duration, duration, debris)


class Game:
    """Состояние одной партии, независимое от графического интерфейса."""

    def __init__(self):
        """Подготовить начальный счёт и пустое поле для заставки."""
        self.start()
        self.active = False

    def start(self):
        """Сбросить счёт, объекты и таймеры для новой партии."""
        self.ship = Ship(cfg.WIDTH / 2, cfg.HEIGHT / 2)
        self.score, self.lives = 0, cfg.LIVES
        self.rocks, self.shots, self.blasts = [], [], []
        self.particles = []
        self.exhaust_credit = 0
        self.cooldown = self.spawn_in = 0
        self.active = True

    def destroy(self, rock):
        """Удалить астероид и запустить анимацию на его месте."""
        self.rocks.remove(rock)
        self.blasts.append(Blast(rock.x, rock.y))
        for _ in range(cfg.FRAGMENTS):
            self.particles.append(Particle.emit(
                rock, uniform(0, tau), uniform(32, 140),
                uniform(.35, 1.15), debris=True))

    def step(self, dt, turn=0, thrust=False, fire=False):
        """Обновить объекты и разрешить попадания ракет до удара по кораблю."""
        if not self.active:
            return
        self.ship.steer(dt, turn, thrust)
        self.exhaust_credit += cfg.EXHAUST_RATE * self.ship.throttle * dt
        while self.exhaust_credit >= 1:
            self.exhaust_credit -= 1
            self.particles.append(Particle.emit(
                self.ship, self.ship.angle + pi + uniform(-.11, .11),
                uniform(65, 125), uniform(.14, .32), offset=14))
        for particle in self.particles:
            particle.move(dt)
            particle.life -= dt
        self.particles = [p for p in self.particles if p.life > 0]
        self.cooldown -= dt
        if fire and self.cooldown <= 0:
            self.shots.append(self.ship.fire())
            self.cooldown = cfg.SHOT_DELAY
        self.spawn_in -= dt
        if self.spawn_in <= 0:
            self.rocks.append(Rock.spawn(self.ship))
            self.spawn_in += cfg.SPAWN_DELAY
        for blast in self.blasts:
            blast.age += dt
        self.blasts = [b for b in self.blasts if b.frame < cfg.BLAST_FRAMES]
        for rock in self.rocks:
            rock.move(dt)
            rock.angle = (rock.angle + rock.spin * dt) % tau
        for shot in self.shots.copy():
            shot.life -= dt
            if shot.life <= 0:
                self.shots.remove(shot)
                continue
            shot.move(dt)
            for rock in self.rocks:
                if distance(shot, rock) <= cfg.SHOT_RADIUS + cfg.ROCK_RADII[rock.kind]:
                    self.destroy(rock)
                    self.shots.remove(shot)
                    self.score += 1
                    break
        if self.ship.grace > 0:
            return
        for rock in self.rocks:
            if distance(self.ship, rock) <= cfg.SHIP_RADIUS + cfg.ROCK_RADII[rock.kind]:
                self.destroy(rock)
                if self.lives == 0:
                    self.active = False
                    self.rocks.clear()
                    self.shots.clear()
                    self.blasts.clear()
                    self.particles.clear()
                else:
                    self.lives -= 1
                    self.ship = Ship(cfg.WIDTH / 2, cfg.HEIGHT / 2,
                                     grace=cfg.RESPAWN_GRACE)
                break

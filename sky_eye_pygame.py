# sky_eye_pygame.py — ASCII "sky eye: blindfold" на pygame-ce
# ЛКМ вне глаза — моргание (1 с);
# зажать ЛКМ на глазу:
#   0–15 с  — ANGER: зрачок сужается и дёргается
#   15–25 с — EVIL: зрачок сужен, взгляд злобный
#   25 с+   — PURGE: курсор отбрасывается за экран, долгое моргание, сброс
# быстро водить курсором туда-сюда — PLEASED: нижнее веко выгибается дугой, зрачок больше
# отпустить раньше 25 с — успокоение за 6 с; ESC — выход.

import pygame
import math
import random
import time

SCREEN_W, SCREEN_H = 1280, 800
FPS = 30
SECONDS = 15.2

COLS, ROWS = 120, 40
CELL_W = SCREEN_W / COLS
CELL_H = SCREEN_H / ROWS

INK = {
    "cloth": (237, 242, 255),
    "ice":   (214, 247, 255),
    "cyan":  (77, 247, 255),
    "sky":   (89, 191, 255),
    "azure": (51, 128, 255),
    "violet":(153, 115, 255),
    "star":  (140, 180, 220),
    "red":   (255, 60, 60),
    "dark_red": (120, 20, 20),
    "warm":  (255, 200, 120),
}

STAR_CHARS = ".+*·"

def clamp(v, a, b): return max(a, min(b, v))
def lerp(a, b, t): return a + (b - a) * t

def char_for_iris(r, max_r):
    t = clamp(r / max_r, 0, 1)
    if t < 0.15: return " "
    if t < 0.30: return "@"
    if t < 0.45: return "#"
    if t < 0.60: return "%"
    if t < 0.75: return "+"
    if t < 0.90: return "="
    return ":"

def color_for_iris(r, max_r):
    t = clamp(r / max_r, 0, 1)
    if t < 0.25: return "cyan"
    if t < 0.50: return "ice"
    if t < 0.75: return "sky"
    return "azure"

class Eye:
    def __init__(self, cx, cy, half_w, up, down):
        self.cx, self.cy = cx, cy
        self.half_w, self.up, self.down = half_w, up, down
        self.pupil = 0.35
        self.open = 1.0
        self.open_top = 1.0
        self.bottom_curve = 0.0
        self.look = (0.0, 0.0)
        self.blink_t = 0.0
        self.blink_dur = 1.0
        self.blink_scale = 1.0

    def inside(self, x, y):
        dx = abs(x - self.cx) / max(self.half_w, 1)
        dy_raw = y - self.cy

        if dy_raw >= 0:
            curve = self.bottom_curve * (1.0 - dx * dx) * self.down
            dy_raw = dy_raw + curve
            denom = self.down * self.blink_scale
        else:
            denom = self.up * self.open_top * self.blink_scale

        dy = abs(dy_raw) / max(denom, 0.001)
        return dx * dx + dy * dy <= 1.0 * self.open

    def iris_radius(self, x, y):
        return math.hypot(x - self.cx - self.look[0], y - self.cy - self.look[1])

    def start_blink(self, dur=None):
        self.blink_dur = dur if dur else 1.0
        self.blink_t = self.blink_dur

    def update_blink(self, dt):
        if self.blink_t > 0:
            self.blink_t = max(0.0, self.blink_t - dt)

    @property
    def blinking(self):
        return self.blink_t > 0

class SkyEye:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
        pygame.display.set_caption("sky eye: blindfold — ASCII")
        self.clock = pygame.time.Clock()

        self.font = pygame.font.SysFont("consolas", int(CELL_H * 0.9))
        self.small = pygame.font.SysFont("consolas", 16)

        self.eye = Eye(COLS // 2, ROWS // 2, COLS // 4, ROWS // 5, ROWS // 5)
        self.t = 0.0
        self.frame_i = 0

        self.mouse = (COLS // 2, ROWS // 2)
        self.mouse_prev = self.mouse
        self.cloth_offset = 0.0

        rng = random.Random(91)
        self.stars = [(rng.randint(0, COLS - 1), rng.randint(0, ROWS - 1),
                       rng.choice(STAR_CHARS)) for _ in range(340)]
        self.torrent = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.5, 1.0))
                        for _ in range(320)]

        self.start = time.time()
        self.running = True

        self.mouse_down = False
        self.anger = 0.0
        self.anger_hold = False
        self.hold_time = 0.0
        self.calming = False
        self.calm_timer = 0.0
        self.calm_duration = 6.0
        self.calm_start_anger = 0.0

        self.last_time = time.time()
        self.pulse_t = 0.0
        self.last_click_info = "нет кликов"

        self.phase = "idle"
        self.purge_timer = 0.0
        self.recover_timer = 0.0
        self.purge_done = False

        self.pleasure = 0.0
        self.wiggle_history = []
        self.last_mouse_pos = self.mouse

    def px_to_cell(self, pos):
        mx, my = pos
        return (clamp(int(mx / CELL_W), 0, COLS - 1),
                clamp(int(my / CELL_H), 0, ROWS - 1))

    def get_mouse(self):
        self.mouse = self.px_to_cell(pygame.mouse.get_pos())

    def handle_events(self):
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                self.running = False
            elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                self.running = False
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                self.mouse_down = True
                cell = self.px_to_cell(ev.pos)
                self.mouse = cell
                in_eye = self.eye.inside(*cell)
                self.last_click_info = f"click {cell} in_eye={in_eye}"
                if in_eye and self.phase not in ("PURGE", "RECOVER"):
                    self.anger_hold = True
                    self.hold_time = 0.0
                    self.calming = False
                    self.calm_timer = 0.0
                    self.calm_start_anger = 0.0
                    self.phase = "ANGER"
                elif not in_eye:
                    self.eye.start_blink(1.0)
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                self.mouse_down = False
                if self.anger_hold and self.phase in ("ANGER", "EVIL"):
                    self.anger_hold = False
                    self.calming = True
                    self.calm_timer = self.calm_duration
                    self.calm_start_anger = self.anger
                    self.phase = "idle"

    def update_pleasure(self, dt):
        if self.phase in ("ANGER", "EVIL", "PURGE", "RECOVER"):
            self.pleasure = max(0.0, self.pleasure - dt * 0.8)
            self.wiggle_history.clear()
            return

        mx, my = self.mouse
        px, py = self.last_mouse_pos
        dx, dy = mx - px, my - py
        self.last_mouse_pos = self.mouse

        now = time.time()
        if abs(dx) + abs(dy) > 0:
            self.wiggle_history.append((now, dx, dy))
        self.wiggle_history = [(t, a, b) for (t, a, b) in self.wiggle_history
                               if now - t <= 0.6]

        flips = 0
        last_sign = 0
        for (_, a, _) in self.wiggle_history:
            if a == 0:
                continue
            sign = 1 if a > 0 else -1
            if last_sign != 0 and sign != last_sign:
                flips += 1
            last_sign = sign

        if flips >= 4:
            self.pleasure = min(1.0, self.pleasure + dt * 2.0)
        else:
            self.pleasure = max(0.0, self.pleasure - dt * 0.6)

        if self.pleasure > 0.4 and self.phase == "idle":
            self.phase = "PLEASED"
        elif self.pleasure <= 0.15 and self.phase == "PLEASED":
            self.phase = "idle"

    def aim_eye(self):
        e = self.eye
        if self.anger_hold and self.phase in ("ANGER", "EVIL"):
            amp = 0.6 if self.phase == "ANGER" else 1.0
            jx = (random.random() - 0.5) * amp
            jy = (random.random() - 0.5) * amp
            e.look = (e.look[0] + jx, e.look[1] + jy)
            e.look = (clamp(e.look[0], -COLS*0.08, COLS*0.08),
                      clamp(e.look[1], -ROWS*0.08, ROWS*0.08))
            return
        mx, my = self.mouse
        dx = clamp((mx - e.cx) / (COLS / 2), -1, 1)
        dy = clamp((my - e.cy) / (ROWS / 2), -1, 1)
        e.look = (lerp(e.look[0], dx * COLS * 0.06, 0.15),
                  lerp(e.look[1], dy * ROWS * 0.06, 0.15))

    def update_anger(self, dt):
        self.pulse_t += dt

        if self.anger_hold:
            self.hold_time += dt
            if self.phase == "ANGER" and self.hold_time >= 15.0:
                self.phase = "EVIL"
            elif self.phase == "EVIL" and self.hold_time >= 25.0:
                self.phase = "PURGE"
                self.anger_hold = False
                self.mouse_down = False
                self.purge_done = True
                self.purge_timer = 0.0
                self._kick_cursor()

        if self.phase == "PURGE":
            self.anger = 1.0
            self.purge_timer += dt
            if self.purge_timer >= 2.0:
                self.phase = "RECOVER"
                self.eye.start_blink(2.0)
                self.recover_timer = 2.0
        elif self.phase == "RECOVER":
            self.anger = max(0.0, self.anger - dt * 0.8)
            self.recover_timer -= dt
            if self.recover_timer <= 0:
                self.phase = "idle"
                self.anger = 0.0
                self.hold_time = 0.0
                self.purge_done = False
        elif self.anger_hold:
            self.anger = min(1.0, self.anger + dt * 1.5)
            self.calming = False
        elif self.calming:
            self.calm_timer -= dt
            if self.calm_timer <= 0:
                self.calming = False
                self.calm_timer = 0.0
                self.anger = 0.0
            else:
                u = 1.0 - self.calm_timer / max(self.calm_duration, 0.1)
                ease = 1.0 - (1.0 - u) ** 2
                self.anger = self.calm_start_anger * (1.0 - ease)
        else:
            self.anger = max(0.0, self.anger - dt * 0.5)

    def _kick_cursor(self):
        try:
            pygame.mouse.set_pos(SCREEN_W + 500, SCREEN_H + 500)
        except Exception:
            pass

    def alive(self, dt):
        e = self.eye
        e.open = 1.0 - 0.02 * math.sin(self.t * 3.1)

        base = clamp(0.35 + 0.01 * math.sin(self.t * 2.6), 0.25, 0.6)

        if self.phase == "ANGER":
            base = 0.18 + 0.03 * math.sin(self.t * 14.0)
        elif self.phase == "EVIL":
            base = 0.10 + 0.02 * math.sin(self.t * 22.0)
            e.open *= 0.85
        elif self.phase == "PURGE":
            base = 0.08
        elif self.phase == "RECOVER":
            base = 0.20
        elif self.phase == "PLEASED":
            base = 0.55 + 0.04 * math.sin(self.t * 6.0) * self.pleasure
            e.open_top = 1.0 + 0.15 * self.pleasure
            e.bottom_curve = 0.25 * self.pleasure

        if self.phase != "PLEASED":
            e.open_top = lerp(e.open_top, 1.0, 0.15)
            e.bottom_curve = lerp(e.bottom_curve, 0.0, 0.15)

        e.pupil = base

        e.update_blink(dt)
        if e.blinking:
            k = e.blink_t / e.blink_dur
            e.blink_scale = max(0.02, abs(k * 2 - 1))
        else:
            e.blink_scale = 1.0

        self.aim_eye()

    def tug(self):
        mx, my = self.mouse
        d = math.hypot(mx - self.eye.cx, my - self.eye.cy)
        self.cloth_offset = lerp(self.cloth_offset,
                                 clamp(1.0 - d / (COLS / 3), 0, 1), 0.1)

    def draw_char(self, x, y, ch, color):
        if not (0 <= x < COLS and 0 <= y < ROWS):
            return
        surf = self.font.render(ch, True, color)
        px = int(x * CELL_W + (CELL_W - surf.get_width()) / 2)
        py = int(y * CELL_H + (CELL_H - surf.get_height()) / 2)
        self.screen.blit(surf, (px, py))

    def mix(self, c1, c2, t):
        return tuple(int(lerp(c1[i], c2[i], t)) for i in range(3))

    def anger_pulse(self):
        speed = 8.0 if self.phase != "EVIL" else 16.0
        return 0.75 + 0.25 * math.sin(self.pulse_t * speed)

    def draw(self):
        ap = self.anger * self.anger_pulse()
        bg = self.mix((5, 8, 14), (45, 5, 5), ap)
        self.screen.fill(bg)

        for x, y, ch in self.stars:
            col = self.mix(INK["star"], INK["red"], ap * 0.8)
            self.draw_char(x, y, ch, col)

        for ang, rad in self.torrent:
            r = rad * (1.0 + 0.1 * math.sin(self.t * 1.7 + ang * 3))
            x = int(self.eye.cx + math.cos(ang) * r * self.eye.half_w)
            y = int(self.eye.cy + math.sin(ang) * r * self.eye.down)
            col = self.mix(INK["ice"], INK["red"], ap * 0.8)
            self.draw_char(x, y, ".", col)

        max_r = max(self.eye.half_w, self.eye.down)
        for y in range(ROWS):
            for x in range(COLS):
                if not self.eye.inside(x, y):
                    continue
                r = self.eye.iris_radius(x, y)
                ch = char_for_iris(r, max_r * 0.6)
                if ch == " ":
                    continue
                base = INK[color_for_iris(r, max_r * 0.6)]
                col = self.mix(base, INK["red"], ap * 0.85)
                if self.phase == "PLEASED":
                    col = self.mix(col, INK["warm"], 0.15 * self.pleasure)
                self.draw_char(x, y, ch, col)

        pr = max(1, int(self.eye.pupil * 3))
        px = int(self.eye.cx + self.eye.look[0])
        py = int(self.eye.cy + self.eye.look[1])
        for dy in range(-pr, pr + 1):
            for dx in range(-pr, pr + 1):
                if dx * dx + dy * dy <= pr * pr:
                    col = self.mix(INK["cyan"], INK["dark_red"], ap)
                    self.draw_char(px + dx, py + dy, " ", col)

        mx, my = self.mouse
        cur_col = self.mix(INK["cloth"], INK["red"], ap)
        self.draw_char(mx, my, "+", cur_col)

        state = self.phase if self.phase != "idle" else (
            "CALM" if self.calming else "idle")
        hud = self.small.render(
            f"state={state} hold={self.hold_time:.1f}s anger={self.anger:.2f} "
            f"pleasure={self.pleasure:.2f} curve={self.eye.bottom_curve:.2f} | {self.last_click_info}",
            True, (180, 200, 220))
        self.screen.blit(hud, (10, 8))

        pygame.display.flip()

    def run(self):
        while self.running:
            now = time.time()
            dt = now - self.last_time
            self.last_time = now

            self.handle_events()

            self.t = time.time() - self.start
            if self.t >= SECONDS:
                self.t = 0.0
                self.start = time.time()

            self.frame_i += 1
            self.mouse_prev = self.mouse
            self.get_mouse()

            self.update_pleasure(dt)
            self.update_anger(dt)
            self.alive(dt)
            self.tug()

            self.draw()
            self.clock.tick(FPS)

        pygame.quit()
SkyEye().run()
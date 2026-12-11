"""Human-like timing models for typing and mouse movement."""
from __future__ import annotations

import datetime as _dt
import math
import random
import re
from dataclasses import asdict, dataclass, fields

# ----------------------------------------------------------------------------- typing profile


@dataclass
class TypingProfile:
    wpm: float = 65            # average speed
    variance: float = 0.35     # per-keystroke rhythm spread (log-normal sigma)
    burstiness: float = 0.5    # how strongly speed drifts between fast & slow phases
    typo_rate: float = 0.03    # chance per letter of making a mistake
    fix_rate: float = 1.0      # chance a mistake gets noticed & corrected
    notice_max: int = 3        # extra chars typed before noticing the mistake
    punct_pause: float = 0.45  # extra seconds after . ! ? (scaled randomly)
    think_rate: float = 0.03   # chance of a "thinking" pause between words
    think_pause: float = 1.4   # average thinking pause seconds
    hold_ms: float = 75        # average key hold duration

    @classmethod
    def from_dict(cls, d: dict | None) -> "TypingProfile":
        p = cls()
        for f in fields(cls):
            if d and f.name in d:
                setattr(p, f.name, type(getattr(p, f.name))(d[f.name]))
        return p

    def to_dict(self) -> dict:
        return asdict(self)


PRESETS: dict[str, TypingProfile] = {
    "Careful writer": TypingProfile(wpm=45, variance=0.30, burstiness=0.35, typo_rate=0.01,
                                    notice_max=1, punct_pause=0.7, think_rate=0.06, think_pause=1.8),
    "Average human": TypingProfile(),
    "Fast typist": TypingProfile(wpm=105, variance=0.28, burstiness=0.6, typo_rate=0.025,
                                 notice_max=2, punct_pause=0.25, think_rate=0.015, hold_ms=60),
    "Sloppy & rushed": TypingProfile(wpm=85, variance=0.5, burstiness=0.8, typo_rate=0.08,
                                     fix_rate=0.9, notice_max=4, punct_pause=0.2, think_rate=0.01),
    "Hunt & peck": TypingProfile(wpm=22, variance=0.55, burstiness=0.4, typo_rate=0.04,
                                 notice_max=0, punct_pause=0.9, think_rate=0.1, think_pause=2.2, hold_ms=110),
    "Robotic (no mistakes)": TypingProfile(wpm=120, variance=0.05, burstiness=0.0, typo_rate=0.0,
                                           punct_pause=0.0, think_rate=0.0, hold_ms=40),
}

# ----------------------------------------------------------------------------- keyboard geometry
_ROWS = ["1234567890-=", "qwertyuiop[]", "asdfghjkl;'", "zxcvbnm,./"]
_POS = {ch: (r, c) for r, row in enumerate(_ROWS) for c, ch in enumerate(row)}
_LEFT_HAND = set("12345qwertasdfgzxcvb`")
FAST_BIGRAMS = {"th", "he", "in", "er", "an", "re", "on", "at", "en", "nd", "ti", "es", "or",
                "te", "of", "ed", "is", "it", "al", "ar", "st", "to", "nt", "ng", "se", "ha",
                "ou", "io", "le", "ve", "co", "me", "de", "hi", "ri", "ro", "ic", "ne", "ea"}
_SHIFTED = set('~!@#$%^&*()_+{}|:"<>?')


def neighbour(ch: str, rng: random.Random) -> str:
    low = ch.lower()
    if low not in _POS:
        return ch
    r, c = _POS[low]
    cands = []
    for dr, dcs in ((0, (-1, 1)), (-1, (0, 1)), (1, (-1, 0))):
        rr = r + dr
        if 0 <= rr < len(_ROWS):
            for dc in dcs:
                cc = c + dc
                if 0 <= cc < len(_ROWS[rr]):
                    cands.append(_ROWS[rr][cc])
    if not cands:
        return ch
    w = rng.choice(cands)
    return w.upper() if ch.isupper() else w


# ----------------------------------------------------------------------------- plan


@dataclass
class Op:
    kind: str          # "char" | "back" | "pause"
    ch: str = ""
    delay: float = 0.0  # seconds to wait BEFORE this op
    hold: float = 0.0   # key hold duration


def plan_typing(text: str, p: TypingProfile, rng: random.Random | None = None) -> list[Op]:
    """Turn text into a keystroke script with realistic rhythm, typos and fixes."""
    rng = rng or random.Random()
    base = 60.0 / (max(p.wpm, 1.0) * 5.0)
    ops: list[Op] = []
    speed = 1.0
    prev = " "
    b = max(0.0, min(1.0, p.burstiness))

    def delay_for(ch: str) -> float:
        nonlocal speed, prev
        # speed drifts like a random walk -> natural fast and slow phases
        speed += rng.gauss(0, 0.09 * b) + (1.0 - speed) * 0.06
        speed = max(1 - 0.45 * b, min(1 + 0.9 * b, speed))
        d = base * speed * rng.lognormvariate(-0.5 * p.variance ** 2, max(p.variance, 0.001))
        pair = (prev + ch).lower()
        if pair in FAST_BIGRAMS:
            d *= 0.72
        elif len(pair) == 2 and pair[0] == pair[1]:
            d *= 0.85
        elif len(pair) == 2 and pair[0].isalpha() and pair[1].isalpha() and \
                (pair[0] in _LEFT_HAND) == (pair[1] in _LEFT_HAND):
            d *= 1.12  # same hand is a bit slower than alternating hands
        if ch.isupper() or ch in _SHIFTED:
            d *= 1.3
        if prev == " ":
            d *= 1.12
            if rng.random() < p.think_rate:
                d += rng.uniform(0.4, 1.6) * p.think_pause
        if prev in ".!?":
            d += p.punct_pause * rng.uniform(0.6, 1.6)
        elif prev in ",;:":
            d += p.punct_pause * rng.uniform(0.2, 0.6)
        elif prev == "\n":
            d += p.punct_pause * rng.uniform(0.8, 2.0)
        prev = ch
        return max(0.012, min(d, 8.0))

    def hold() -> float:
        return max(0.018, rng.gauss(p.hold_ms, p.hold_ms * 0.25) / 1000.0)

    def emit(ch: str) -> None:
        # WPM is keydown-to-keydown, so the previous key's hold is part of the interval
        d, h = delay_for(ch), hold()
        ops.append(Op("char", ch, max(0.008, d - h), h))

    def backspaces(n: int) -> None:
        for k in range(n):
            h = max(0.02, hold() * 0.8)
            d = max(0.01, base * rng.uniform(0.45, 0.8) - h) if k else 0.0
            ops.append(Op("back", "", d, h))

    i, n = 0, len(text)
    guard = 0
    while i < n:
        c = text[i]
        if i >= guard and i > 0 and c.isalnum() and rng.random() < p.typo_rate:
            nxt = text[i + 1] if i + 1 < n else ""
            kind = rng.choices(["neighbour", "double", "skip", "swap", "case"],
                               [55, 10, 12, 18, 5])[0]
            if kind == "skip" and nxt.isalnum():
                wrong, consumed = [nxt], 2
            elif kind == "swap" and nxt.isalnum() and nxt != c:
                wrong, consumed = [nxt, c], 2
            elif kind == "double":
                wrong, consumed = [c, c], 1
            elif kind == "case" and c.isalpha():
                wrong, consumed = [c.swapcase()], 1
            else:
                w = neighbour(c, rng)
                wrong, consumed = ([w], 1) if w != c else ([c, c], 1)
            for w in wrong:
                emit(w)
            if rng.random() < p.fix_rate:
                k = rng.randint(0, max(0, p.notice_max))
                extra = text[i + consumed:i + consumed + k].split("\n")[0]
                for e in extra:
                    emit(e)
                # "oops" reaction, quick burst of backspaces, short re-orientation
                ops.append(Op("pause", "", rng.uniform(0.18, 0.55) + 0.05 * len(extra)))
                backspaces(len(wrong) + len(extra))
                ops.append(Op("pause", "", rng.uniform(0.08, 0.3)))
                prev = text[i - 1]
                guard = i + consumed
                continue  # retype from i correctly
            i += consumed
            continue
        emit(c)
        i += 1
    return ops


def plan_duration(ops: list[Op]) -> float:
    return sum(o.delay + o.hold for o in ops)


# ----------------------------------------------------------------------------- text expansion
_SPIN = re.compile(r"\{([^{}]*\|[^{}]*)\}")
_RAND = re.compile(r"\{rand:(-?\d+)-(-?\d+)\}")


def expand_text(text: str, rng: random.Random | None = None) -> str:
    """Spintax {a|b|c}, {rand:1-100}, {date}, {time}, {datetime}."""
    rng = rng or random.Random()
    now = _dt.datetime.now()
    text = text.replace("{date}", now.strftime("%Y-%m-%d")).replace("{time}", now.strftime("%H:%M"))
    text = text.replace("{datetime}", now.strftime("%Y-%m-%d %H:%M"))
    text = _RAND.sub(lambda m: str(rng.randint(int(m[1]), int(m[2]))), text)
    for _ in range(20):  # nested spintax resolves inside-out
        new = _SPIN.sub(lambda m: rng.choice(m[1].split("|")), text)
        if new == text:
            break
        text = new
    return text


# ----------------------------------------------------------------------------- mouse paths


def mouse_path(start: tuple[int, int], end: tuple[int, int], rng: random.Random | None = None,
               speed: float = 1.0, overshoot: bool = True) -> list[tuple[int, int, float]]:
    """Bezier path with Fitts-law duration, ease-in-out, micro jitter and optional overshoot.

    Returns a list of (x, y, sleep_before_seconds).
    """
    rng = rng or random.Random()
    x0, y0 = start
    x1, y1 = end
    dist = math.hypot(x1 - x0, y1 - y0)
    if dist < 3:
        return [(x1, y1, 0.0)]
    duration = (0.08 + 0.095 * math.log2(1 + dist / 10)) / max(speed, 0.1) * rng.uniform(0.85, 1.2)

    tx, ty = float(x1), float(y1)
    do_over = overshoot and dist > 160 and rng.random() < 0.35
    if do_over:
        ux, uy = (x1 - x0) / dist, (y1 - y0) / dist
        o = rng.uniform(4, min(18, dist * 0.06))
        tx, ty = x1 + ux * o + rng.uniform(-3, 3), y1 + uy * o + rng.uniform(-3, 3)

    px, py = -(ty - y0) / dist, (tx - x0) / dist  # perpendicular
    bend = dist * rng.uniform(0.04, 0.22) * rng.choice((-1, 1))
    a1, a2 = rng.uniform(0.2, 0.4), rng.uniform(0.6, 0.85)
    c1 = (x0 + (tx - x0) * a1 + px * bend, y0 + (ty - y0) * a1 + py * bend)
    c2 = (x0 + (tx - x0) * a2 + px * bend * rng.uniform(0.2, 0.9),
          y0 + (ty - y0) * a2 + py * bend * rng.uniform(0.2, 0.9))

    steps = max(8, int(duration * 125))
    dt = duration / steps
    pts: list[tuple[int, int, float]] = []
    last = (x0, y0)
    for s in range(1, steps + 1):
        t = s / steps
        t = t * t * (3 - 2 * t)  # smoothstep ease-in-out
        u = 1 - t
        bx = u ** 3 * x0 + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * tx
        by = u ** 3 * y0 + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * ty
        j = (1 - t) * 1.2
        p = (int(round(bx + rng.uniform(-j, j))), int(round(by + rng.uniform(-j, j))))
        if p != last:
            pts.append((p[0], p[1], dt * rng.uniform(0.8, 1.2)))
            last = p
        elif pts:
            pts[-1] = (pts[-1][0], pts[-1][1], pts[-1][2] + dt)

    if do_over:
        pts[-1] = (pts[-1][0], pts[-1][1], pts[-1][2] + rng.uniform(0.04, 0.12))
        corr = rng.randint(5, 10)
        sx, sy = pts[-1][0], pts[-1][1]
        for s in range(1, corr + 1):
            t = s / corr
            t = 1 - (1 - t) ** 2
            pts.append((int(round(sx + (x1 - sx) * t)), int(round(sy + (y1 - sy) * t)),
                        0.012 * rng.uniform(0.8, 1.3)))
    if not pts or (pts[-1][0], pts[-1][1]) != (x1, y1):
        pts.append((x1, y1, dt))
    return pts

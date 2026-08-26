#!/usr/bin/env python3
import argparse
import math
import random
import sys
import time

import numpy as np

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0
    HAS_PYAUTOGUI = True
except Exception:
    HAS_PYAUTOGUI = False


def ease_in_out(t: np.ndarray) -> np.ndarray:
    return 0.5 - 0.5 * np.cos(np.pi * t)


def cubic_bezier(p0, p1, p2, p3, t: np.ndarray) -> np.ndarray:
    t = t[:, None]
    return (
        (1 - t) ** 3 * p0
        + 3 * (1 - t) ** 2 * t * p1
        + 3 * (1 - t) * t ** 2 * p2
        + t ** 3 * p3
    )


def make_control_points(start, end, curviness: float):
    start = np.array(start, dtype=float)
    end = np.array(end, dtype=float)
    dist = np.linalg.norm(end - start) or 1.0

    direction = (end - start) / dist
    normal = np.array([-direction[1], direction[0]])

    max_offset = dist * curviness
    offset1 = random.uniform(-max_offset, max_offset)
    offset2 = random.uniform(-max_offset, max_offset)

    p1 = start + direction * dist * 0.33 + normal * offset1
    p2 = start + direction * dist * 0.66 + normal * offset2
    return p1, p2


def generate_human_path(start, end, num_points=100, curviness=0.2, jitter=0.5):
    start = np.array(start, dtype=float)
    end = np.array(end, dtype=float)

    p1, p2 = make_control_points(start, end, curviness)

    t_linear = np.linspace(0, 1, num_points)
    t_eased = ease_in_out(t_linear)

    path = cubic_bezier(start, p1, p2, end, t_eased)

    dist = np.linalg.norm(end - start) or 1.0
    direction = (end - start) / dist
    normal = np.array([-direction[1], direction[0]])

    noise_freq = random.uniform(1.0, 2.0)
    noise_phase = random.uniform(0, 2 * np.pi)
    tremor = jitter * np.sin(noise_freq * 2 * np.pi * t_linear + noise_phase)
    tremor *= np.sin(np.pi * t_linear)
    path += normal[None, :] * tremor[:, None]

    return path, t_eased


def maybe_add_overshoot(path, end, chance=0.35, max_overshoot_px=12):
    if random.random() > chance:
        return path

    start = path[-2] if len(path) > 1 else path[0]
    direction = np.array(end, dtype=float) - np.array(start, dtype=float)
    dist = np.linalg.norm(direction)
    if dist < 1e-6:
        return path
    direction /= dist

    overshoot_dist = random.uniform(3, max_overshoot_px)
    overshoot_point = np.array(end, dtype=float) + direction * overshoot_dist

    correction_steps = random.randint(4, 8)
    t = ease_in_out(np.linspace(0, 1, correction_steps))
    correction = (1 - t[:, None]) * overshoot_point + t[:, None] * np.array(end, dtype=float)

    return np.vstack([path, [overshoot_point], correction])


def humanized_move(
    end_x,
    end_y,
    start=None,
    duration=None,
    curviness=0.2,
    jitter=0.5,
    overshoot_chance=0.35,
    dry_run=False,
):
    if start is None:
        if HAS_PYAUTOGUI and not dry_run:
            start = pyautogui.position()
        else:
            start = (0, 0)

    end = (end_x, end_y)
    dist = math.hypot(end[0] - start[0], end[1] - start[1])

    if duration is None:
        base = 0.05 + dist / 4500.0
        duration = max(0.05, random.gauss(base, base * 0.15))

    num_points = max(15, int(duration * 300))
    path, _ = generate_human_path(start, end, num_points=num_points, curviness=curviness, jitter=jitter)
    path = maybe_add_overshoot(path, end, chance=overshoot_chance)

    if dry_run or not HAS_PYAUTOGUI:
        return path

    n = len(path)
    start_time = time.perf_counter()
    for i, (x, y) in enumerate(path):
        target_elapsed = duration * (i / (n - 1)) if n > 1 else duration
        sleep_for = start_time + target_elapsed - time.perf_counter()
        if sleep_for > 0:
            time.sleep(sleep_for)
        pyautogui.moveTo(x, y, duration=0, _pause=False)

    pyautogui.moveTo(end[0], end[1], duration=0, _pause=False)
    return path


def humanized_click(x, y, button="left", **kwargs):
    dry_run = kwargs.get("dry_run", False)
    humanized_move(x, y, **kwargs)
    time.sleep(random.uniform(0.05, 0.18))
    if HAS_PYAUTOGUI and not dry_run:
        pyautogui.click(button=button)


QWERTY_ADJACENT = {
    "q": "wa", "w": "qeas", "e": "wrsd", "r": "edft", "t": "rfgy",
    "y": "tghu", "u": "yhji", "i": "ujko", "o": "iklp", "p": "ol",
    "a": "qwsz", "s": "awedxz", "d": "serfcx", "f": "drtgvc", "g": "ftyhbv",
    "h": "gyujnb", "j": "huikmn", "k": "jiolm", "l": "kop",
    "z": "asx", "x": "zsdc", "c": "xdfv", "v": "cfgb", "b": "vghn",
    "n": "bhjm", "m": "njk",
}


def char_delay(base_interval, ch):
    mult = 1.0
    if ch == " ":
        mult = random.uniform(1.0, 1.8)
    elif ch in ".,!?;:":
        mult = random.uniform(1.6, 2.6)
    elif ch == "\n":
        mult = random.uniform(1.8, 2.6)
    return max(0.01, random.gauss(base_interval * mult, base_interval * mult * 0.35))


def generate_typing_events(text, wpm=None, mistake_chance=0.04, thinking_pause_chance=0.06):
    if wpm is None:
        wpm = random.uniform(38, 70)

    chars_per_sec = (wpm * 5) / 60.0
    base_interval = 1.0 / chars_per_sec

    events = []
    for ch in text:
        lower = ch.lower()
        if lower in QWERTY_ADJACENT and random.random() < mistake_chance:
            typo = random.choice(QWERTY_ADJACENT[lower])
            if ch.isupper():
                typo = typo.upper()
            events.append(("type", typo, char_delay(base_interval, ch)))
            events.append(("backspace", None, random.uniform(0.08, 0.25)))
            events.append(("type", ch, char_delay(base_interval, ch)))
        else:
            events.append(("type", ch, char_delay(base_interval, ch)))

        if ch == " " and random.random() < thinking_pause_chance:
            events.append(("pause", None, random.uniform(0.2, 0.6)))

    return events


def humanized_type(text, wpm=None, mistake_chance=0.04, thinking_pause_chance=0.06, dry_run=False):
    events = generate_typing_events(text, wpm=wpm, mistake_chance=mistake_chance, thinking_pause_chance=thinking_pause_chance)

    if dry_run or not HAS_PYAUTOGUI:
        return events

    for action, value, delay in events:
        time.sleep(delay)
        if action == "type":
            pyautogui.write(value, _pause=False)
        elif action == "backspace":
            pyautogui.press("backspace", _pause=False)

    return events


def parse_coord(s):
    x, y = s.split(",")
    return float(x), float(y)


def run_demo(dry_run):
    screen_w, screen_h = (1920, 1080)
    if HAS_PYAUTOGUI and not dry_run:
        screen_w, screen_h = pyautogui.size()

    targets = [
        (random.uniform(50, screen_w - 50), random.uniform(50, screen_h - 50))
        for _ in range(4)
    ]
    pos = (screen_w / 2, screen_h / 2)
    for tx, ty in targets:
        print(f"Moving to ({tx:.0f}, {ty:.0f})")
        path = humanized_move(tx, ty, start=pos, dry_run=dry_run)
        pos = (tx, ty)
        if dry_run:
            print(f"  -> {len(path)} path points generated")

    demo_text = "the quick brown fox jumps over the lazy dog."
    print(f"Typing: {demo_text!r}")
    events = humanized_type(demo_text, dry_run=dry_run)
    if dry_run:
        typo_count = sum(1 for a, _, _ in events if a == "backspace")
        total_delay = sum(d for _, _, d in events)
        print(f"  -> {len(events)} key events, {typo_count} simulated typo(s), ~{total_delay:.2f}s")


def main():
    parser = argparse.ArgumentParser(description="Humanized mouse and keyboard automation")
    parser.add_argument("--to", type=parse_coord, help="Target coordinate as x,y")
    parser.add_argument("--from", dest="start", type=parse_coord, default=None, help="Start coordinate as x,y (defaults to current cursor position)")
    parser.add_argument("--duration", type=float, default=None, help="Total move duration in seconds")
    parser.add_argument("--curviness", type=float, default=0.2, help="How much the path bows away from a straight line (0 = straight)")
    parser.add_argument("--jitter", type=float, default=0.5, help="Pixel amplitude of hand tremor")
    parser.add_argument("--click", action="store_true", help="Click at the destination after moving")
    parser.add_argument("--type", dest="text", type=str, default=None, help="Text to type with humanized timing (after moving, if --to is also given)")
    parser.add_argument("--wpm", type=float, default=None, help="Target typing speed in words per minute (randomized per run if omitted)")
    parser.add_argument("--mistake-chance", type=float, default=0.04, help="Probability per letter of a simulated typo that gets backspaced and corrected")
    parser.add_argument("--demo", action="store_true", help="Run a short demo sequence of random moves plus a typed sentence")
    parser.add_argument("--dry-run", action="store_true", help="Compute the path/keystrokes without touching the real cursor/keyboard (also used automatically if pyautogui/display is unavailable)")
    args = parser.parse_args()

    if not HAS_PYAUTOGUI and not args.dry_run:
        print("Note: pyautogui is not installed or no display is available; running in --dry-run mode.", file=sys.stderr)
        args.dry_run = True

    if args.demo:
        run_demo(args.dry_run)
        return

    if not args.to and not args.text:
        parser.error("one of --to x,y, --type TEXT, or --demo is required")

    if args.to:
        fn = humanized_click if args.click else humanized_move
        path = fn(
            args.to[0],
            args.to[1],
            start=args.start,
            duration=args.duration,
            curviness=args.curviness,
            jitter=args.jitter,
            dry_run=args.dry_run,
        )
        if args.dry_run:
            print(f"Generated {len(path)} path points from {args.start or 'current position'} to {args.to}:")
            for x, y in path[:: max(1, len(path) // 10)]:
                print(f"  ({x:.1f}, {y:.1f})")

    if args.text:
        events = humanized_type(
            args.text,
            wpm=args.wpm,
            mistake_chance=args.mistake_chance,
            dry_run=args.dry_run,
        )
        if args.dry_run:
            typo_count = sum(1 for a, _, _ in events if a == "backspace")
            total_delay = sum(d for _, _, d in events)
            print(f"Generated {len(events)} key events for {args.text!r}: {typo_count} simulated typo(s), ~{total_delay:.2f}s total")


if __name__ == "__main__":
    main()

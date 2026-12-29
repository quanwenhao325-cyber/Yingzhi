"""Resolve narration to scene-local seconds once, before drawing any frames."""
import bisect
import re

MIN_STEP = 0.65  # Includes a frame of leeway at 24 fps.


def compact(text):
    return re.sub(r"[^a-z0-9一-鿿]", "", text.lower())


def track(marks, lines, times, intro, length, spoken):
    """Use provider offsets only if the *whole* transcript matches the take.

    Reading substitutions and percentages can change character counts. Keep
    the actual spoken spelling for matching, but never show it on screen.
    """
    starts = []
    parts = []
    for mark in marks:
        word = compact(mark["text"])
        if not word:
            continue
        at = mark["offset"] / 1e7
        if not 0 <= at < length or (starts and at < starts[-1]):
            starts = []
            break
        starts.append(at)
        parts.append(word)
    mode = "phrase" if marks and marks[0].get("phrase") else "word"
    if not starts or "".join(parts) != compact(spoken):
        parts = [compact(line) for line in lines]
        starts = times[:-1]
        mode = "estimate"
    return dict(parts=parts, starts=[intro + t for t in starts],
                end=intro + length, mode=mode)


def phrase_marks(phrases, text, length):
    """A recording may carry authoritative phrase starts in any aspect ratio."""
    try:
        if not phrases or "".join(s for _, s in phrases) != text:
            return []
        if not all(0 <= t < length for t, _ in phrases):
            return []
        if any(x[0] >= y[0] for x, y in zip(phrases, phrases[1:])):
            return []
        return [dict(text=s, offset=round(t * 1e7), phrase=True) for t, s in phrases]
    except (ValueError, TypeError, KeyError):
        return []


def locate(data, terms, rewrite):
    """Match in spoken order, interpolating *inside* a phrase when necessary."""
    if not terms or not data:
        return [], "even"
    stream = "".join(data["parts"])
    bounds = data["starts"] + [data["end"]]
    cursor = 0
    found = []
    mode = data["mode"]
    for term in terms:
        needle = compact(rewrite(term) if data["mode"] != "estimate" else term)
        index = stream.find(needle, cursor)
        if not needle or index < 0:
            return [], "even"
        cursor = index + len(needle)
        for part, a, b in zip(data["parts"], bounds, bounds[1:]):
            if index < len(part):
                if index:
                    mode = "estimate"
                found.append(a + (b-a) * index / len(part))
                break
            index -= len(part)
    return found, mode


def plan(scene, data, duration, insert, figure="", rewrite=str):
    """One time axis for diagram, photo annotations and number card."""
    labels = [str(x).strip() for x in scene.get("labels", []) if str(x).strip()][:3]
    if scene.get("diagram") == "compare":
        labels = labels[:2]
    starts, mode = locate(data, labels, rewrite)
    if (not starts or starts[-1] > duration - MIN_STEP or
            any(b - a < MIN_STEP for a, b in zip(starts, starts[1:]))):
        # No word times, unmatched terms, or not enough room. Divide only
        # the interval in which the diagram is fully visible.
        mode = "even"
        left, right = (0.40*duration, 0.74*duration) if insert else (0, duration)
        starts = [left + (right-left)*i/len(labels) for i in range(len(labels))]
    else:
        left = starts[0]
        right = min(duration, max(left + 2.0, starts[-1] + 1.55))
        if not insert:
            right = duration
    numbers, number_mode = locate(data, [figure], rewrite) if figure else ([], "even")
    if figure and not numbers:
        # Do not guess a fixed time for an unmatched spoken number.
        figure = ""
    number = numbers[0] if numbers else duration * .30
    # Nudge the whole diagram together. Moving each step independently
    # against the edges could collapse two adjacent highlights into one.
    shift = scene.get("cueShift", 0)
    if shift and starts:
        delta = min(max(shift, -starts[0]), max(0, duration - MIN_STEP - starts[-1]))
        starts = [value + delta for value in starts]
        left += delta
        if insert:
            right = min(duration, right + delta)
    if shift and figure:
        number = max(0, min(number + shift, duration - MIN_STEP))
    return dict(steps=starts, mode=mode, window=[left, right], insert=insert,
                number=number,
                number_mode=number_mode, figure=figure)


def step(cue, t):
    """Return -1 before the first reveal, otherwise the index and progress."""
    starts = cue["steps"]
    j = bisect.bisect_right(starts, t) - 1
    if j < 0:
        return -1, 0.0
    end = starts[j+1] if j+1 < len(starts) else cue["window"][1]
    return j, min(1.0, (t-starts[j]) / max(.001, end-starts[j]))

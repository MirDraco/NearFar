"""Scale the Windows desktop layout into a drawing area."""


def _usable(output):
    values = [output.get(k) for k in ('x', 'y', 'width', 'height')]
    return all(type(v) in (int, float) for v in values) and values[2] > 0 and values[3] > 0


def fit(outputs, width, height, padding):
    """Return one (left, top, right, bottom) per output, or None when it cannot be drawn.

    Reported sizes already include rotation, so they are never rotated here.
    """
    usable = [o for o in outputs if _usable(o)]
    room_x, room_y = width - 2 * padding, height - 2 * padding
    if not usable or room_x <= 0 or room_y <= 0:
        return [None] * len(outputs)
    left, top = min(o['x'] for o in usable), min(o['y'] for o in usable)
    span_x = max(o['x'] + o['width'] for o in usable) - left
    span_y = max(o['y'] + o['height'] for o in usable) - top
    scale = min(room_x / span_x, room_y / span_y)
    dx, dy = (width - span_x * scale) / 2, (height - span_y * scale) / 2

    def place(o):
        x, y = dx + (o['x'] - left) * scale, dy + (o['y'] - top) * scale
        return x, y, x + o['width'] * scale, y + o['height'] * scale
    return [place(o) if _usable(o) else None for o in outputs]

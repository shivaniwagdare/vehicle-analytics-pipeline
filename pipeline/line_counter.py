"""Line-crossing logic (replacement for nvdsanalytics line crossing).

A vehicle is counted when its centre moves from one side of the line to the other.
Each tracker ID is counted at most once, so jitter near the line cannot double count.
"""


class LineCounter:
    def __init__(self, p1, p2):
        self.p1, self.p2 = p1, p2        # pixel coordinates (x, y)
        self.last_side = {}              # tracker_id -> -1 / +1
        self.counted = set()             # IDs that already triggered an event
        self.totals = {"down": 0, "up": 0}

    def _side(self, pt):
        (x1, y1), (x2, y2) = self.p1, self.p2
        v = (x2 - x1) * (pt[1] - y1) - (y2 - y1) * (pt[0] - x1)   # cross product
        return 0 if v == 0 else (1 if v > 0 else -1)

    def update(self, track_id, point):
        """Feed the latest centre point of a track. Returns 'down'/'up' on a new crossing, else None."""
        side = self._side(point)
        if side == 0:
            return None
        prev = self.last_side.get(track_id)
        self.last_side[track_id] = side
        if prev is None or prev == side or track_id in self.counted:
            return None
        self.counted.add(track_id)
        direction = "down" if prev < 0 else "up"   # for the default horizontal line: top->bottom = down
        self.totals[direction] += 1
        return direction

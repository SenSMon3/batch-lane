import heapq
from dataclasses import dataclass
from itertools import count


@dataclass
class Alarm:
    callback: object
    cancelled: bool = False

    def cancel(self):
        self.cancelled = True


class ManualClock:
    def __init__(self):
        self.now = 0.0
        self.ids = count()
        self.alarms = []

    def time(self):
        return self.now

    def call_at(self, when, callback):
        alarm = Alarm(callback)
        heapq.heappush(self.alarms, (when, next(self.ids), alarm))
        return alarm

    def advance(self, to):
        assert to >= self.now
        self.now = to
        while self.alarms and self.alarms[0][0] <= to:
            _, _, alarm = heapq.heappop(self.alarms)
            if not alarm.cancelled:
                alarm.callback()

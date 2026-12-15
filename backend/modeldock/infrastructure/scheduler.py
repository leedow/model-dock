"""Single-event-loop admission. Only tasks with a slot spawn execution coroutines."""

import heapq
import time
from dataclasses import dataclass, field


@dataclass(order=True, frozen=True)
class Pending:
    created_at: float
    task_id: str
    realtime: bool
    received_at: float
    deadline: float


@dataclass
class ModelQueue:
    limit: int
    streak: int = 0
    served_aged: bool = False
    realtime: list[Pending] = field(default_factory=list)
    background: list[Pending] = field(default_factory=list)

    def push(self, item: Pending) -> None:
        heapq.heappush(self.realtime if item.realtime else self.background, item)

    def discard(self, item: Pending) -> None:
        queue = self.realtime if item.realtime else self.background
        queue.remove(item)
        heapq.heapify(queue)

    def take(self) -> Pending | None:
        # After serving an aged background job allow realtime to run again.
        if self.background and (
            not self.realtime
            or self.streak >= 8
            or (not self.served_aged and time.time() - self.background[0].created_at >= 30)
        ):
            self.streak = 0
            self.served_aged = bool(self.realtime)
            return heapq.heappop(self.background)
        if self.realtime:
            self.served_aged = False
            self.streak = self.streak + 1 if self.background else 0
            return heapq.heappop(self.realtime)
        return None

"""What the admin Test clock panel needs from the test clock
(docs/decisions/sender-interface-and-simulated-templates.md).

The portal only knows this protocol. The real implementation moves the stored offset and runs
whatever became due; tests pass a fake. Each method returns a short status line for the panel,
such as "Jumped 25 h, sent 1 nudge".
"""

from __future__ import annotations

from typing import Protocol


class ClockPanel(Protocol):
    async def next_event(self) -> str:
        """Jump to the next due item and run it."""
        ...

    async def jump(self, hours: float) -> str:
        """Move the clock forward by ``hours`` and run what became due."""
        ...

    async def reset(self) -> str:
        """Set the offset back to zero."""
        ...

from dataclasses import dataclass
from datetime import datetime

@dataclass(frozen=True)
class Event:
    event_id: str
    type: str
    charger_id: str
    timestamp: datetime
    session_id: str | None = None
    meter_wh: int | None = None
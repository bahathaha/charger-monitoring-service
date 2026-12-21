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

@dataclass(frozen=True)
class ChargerStatus:
    charger_id: str
    status: str
    last_heartbeat: datetime | None
    first_seen: datetime

@dataclass(frozen=True)
class SessionStatus:
    session_id: str
    charger_id: str
    status: str
    energy_wh: int | None

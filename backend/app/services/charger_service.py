from datetime import datetime, timedelta

from app.models import ChargerStatus
from app.services.event_store import EventStore


HEARTBEAT_TIMEOUT = timedelta(seconds=300)


def get_charger_statuses(
    store: EventStore,
    at: datetime
) -> list[ChargerStatus]:
    """Calculate charger statuses at the requested time."""

    snapshot = store.get_charger_events_snapshot()

    statuses: list[ChargerStatus] = []

    for charger_id, events in snapshot.items():

        first_seen = None
        latest_heartbeat = None

        for event in events:

            if event.timestamp > at:
                continue

            if (
                first_seen is None
                or event.timestamp < first_seen
            ):
                first_seen = event.timestamp

            if event.type == "heartbeat":

                if (
                    latest_heartbeat is None
                    or event.timestamp > latest_heartbeat
                ):
                    latest_heartbeat = event.timestamp

        if first_seen is None:
            continue

        if (
            latest_heartbeat is None
            or at - latest_heartbeat > HEARTBEAT_TIMEOUT
        ):
            status = "offline"
        else:
            status = "online"

        statuses.append(
            ChargerStatus(
                charger_id=charger_id,
                status=status,
                last_heartbeat=latest_heartbeat,
                first_seen=first_seen
            )
        )

    return sorted(
        statuses,
        key=lambda charger: charger.charger_id
    )


def get_offline_chargers(
    store: EventStore,
    at: datetime
) -> list[str]:
    """Return sorted IDs of chargers offline at the requested time."""

    statuses = get_charger_statuses(store, at)

    return [
        charger.charger_id
        for charger in statuses
        if charger.status == "offline"
    ]
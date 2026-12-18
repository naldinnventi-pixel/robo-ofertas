"""Escolha experimental de horários BRT, usando métricas locais opcionais."""
from datetime import datetime, timedelta, timezone
from statistics import median

from ratec_queue import utc, target

BRT = timezone(timedelta(hours=-3))
BASE_HOURS = (12, 18, 20)


def suggest_hours(records, destination):
    p, a = target(destination)
    buckets = {}
    for row in records:
        try:
            if target(row["destination"]) != (p, a):
                continue
            published = datetime.fromisoformat(utc(row["published_at"])).astimezone(BRT)
            views = int(row["views"])
            if views < 0:
                continue
            buckets.setdefault(published.hour, []).append(views)
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
    eligible = [hour for hour, values in buckets.items() if len(values) >= 3]
    eligible.sort(key=lambda h: (-median(buckets[h]), -len(buckets[h]), h))
    return (tuple(eligible[:3]), "historical_median") if eligible else (BASE_HOURS, "experimental")


def next_slot(queue, destination, records=(), now=None):
    hours, source = suggest_hours(records, destination)
    p, a = target(destination)
    now = datetime.fromisoformat(utc(now)).astimezone(BRT)
    # Examinar todos os horários futuros, inclusive por conta/rede, para evitar colisão.
    with queue.connect() as db:
        occupied = [datetime.fromisoformat(row[0]).astimezone(BRT) for row in db.execute(
            "SELECT due FROM jobs WHERE platform=? AND account=? AND state!='cancelled' "
            "AND due>=?", (p, a, utc(now - timedelta(hours=2))))]
    for day in range(366):
        for hour in sorted(hours):
            slot = (now + timedelta(days=day)).replace(hour=hour, minute=0, second=0, microsecond=0)
            if slot > now and all(abs((slot - prev).total_seconds()) >= 7200 for prev in occupied):
                return utc(slot), source
    raise ValueError("Não há horário livre no próximo ano.")

"""Бизнес-правила варианта 3: свободные слоты, бронирование, отмена, сводка."""
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class BookingError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.message = message
        self.status = status


async def free_slots(session: AsyncSession, service_id: int,
                     date_from: date, date_to: date, limit: int = 50):
    service = (await session.execute(
        text("SELECT id, name, duration_min FROM services WHERE id = :id"),
        {"id": service_id})).mappings().first()
    if not service:
        raise BookingError("Услуга не найдена", 404)
    start = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
    finish = datetime.combine(date_to + timedelta(days=1), time.min,
                              tzinfo=timezone.utc)
    rows = (await session.execute(text("""
        SELECT s.id, s.starts_at, s.duration_min,
               sp.full_name, sp.specialization, sp.room
          FROM slots s
          JOIN specialists sp ON sp.id = s.specialist_id
          JOIN specialist_services ss
            ON ss.specialist_id = s.specialist_id AND ss.service_id = :service
         WHERE s.starts_at >= :start AND s.starts_at < :finish
           AND s.starts_at > now()
           AND s.duration_min >= :duration
           AND NOT EXISTS (
                 SELECT 1
                   FROM appointments a
                   JOIN slots busy ON busy.id = a.slot_id
                  WHERE a.status = 'booked'
                    AND busy.specialist_id = s.specialist_id
                    AND busy.starts_at < s.starts_at
                        + make_interval(mins => s.duration_min)
                    AND busy.starts_at + make_interval(mins => busy.duration_min)
                        > s.starts_at)
         ORDER BY s.starts_at
         LIMIT :limit
    """), {"service": service_id, "start": start, "finish": finish,
           "duration": service["duration_min"], "limit": limit})).mappings().all()
    return service, rows


async def book_slot(session: AsyncSession, slot_id: int, service_id: int,
                    patient_name: str) -> int:
    patient_name = (patient_name or "").strip()
    if not patient_name:
        raise BookingError("Укажите имя пациента", 422)

    slot = (await session.execute(text("""
        SELECT id, specialist_id, starts_at, duration_min
          FROM slots WHERE id = :id FOR UPDATE
    """), {"id": slot_id})).mappings().first()
    if not slot:
        raise BookingError("Слот не найден", 404)

    service = (await session.execute(text("""
        SELECT id, name, duration_min FROM services WHERE id = :id
    """), {"id": service_id})).mappings().first()
    if not service:
        raise BookingError("Услуга не найдена", 404)

    if slot["duration_min"] < service["duration_min"]:
        raise BookingError("Длительность услуги больше свободного слота")

    allowed = (await session.execute(text("""
        SELECT 1 FROM specialist_services
         WHERE specialist_id = :spec AND service_id = :service
    """), {"spec": slot["specialist_id"], "service": service_id})).first()
    if not allowed:
        raise BookingError("Специалист не оказывает эту услугу")

    start = slot["starts_at"]
    end = start + timedelta(minutes=slot["duration_min"])
    if start <= datetime.now(timezone.utc):
        raise BookingError("Слот уже прошёл")

    overlap = (await session.execute(text("""
        SELECT 1
          FROM appointments a
          JOIN slots busy ON busy.id = a.slot_id
         WHERE a.status = 'booked'
           AND busy.specialist_id = :spec
           AND busy.starts_at < :end
           AND busy.starts_at + make_interval(mins => busy.duration_min) > :start
         LIMIT 1
    """), {"spec": slot["specialist_id"], "start": start, "end": end})).first()
    if overlap:
        raise BookingError("На это время у специалиста уже есть запись")

    new_id = (await session.execute(text("""
        INSERT INTO appointments (slot_id, specialist_id, service_id,
                                  patient_name, status, created_at)
        VALUES (:slot, :spec, :service, :patient, 'booked', now())
        RETURNING id
    """), {"slot": slot_id, "spec": slot["specialist_id"],
           "service": service_id, "patient": patient_name})).scalar_one()
    await session.commit()
    return new_id


async def cancel_appointment(session: AsyncSession, appointment_id: int) -> int:
    row = (await session.execute(text("""
        UPDATE appointments
           SET status = 'cancelled', cancelled_at = now()
         WHERE id = :id AND status = 'booked'
        RETURNING id
    """), {"id": appointment_id})).scalar_one_or_none()
    if row is None:
        exists = (await session.execute(
            text("SELECT status FROM appointments WHERE id = :id"),
            {"id": appointment_id})).scalar_one_or_none()
        await session.rollback()
        if exists is None:
            raise BookingError("Запись не найдена", 404)
        raise BookingError("Запись уже отменена")
    await session.commit()
    return row


async def summary_data(session: AsyncSession, date_from: date, date_to: date):
    start = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
    finish = datetime.combine(date_to + timedelta(days=1), time.min,
                              tzinfo=timezone.utc)

    overall = (await session.execute(text("""
        SELECT count(*) AS total,
               count(*) FILTER (WHERE a.status = 'cancelled') AS cancelled
          FROM appointments a
          JOIN slots s ON s.id = a.slot_id
         WHERE s.starts_at >= :start AND s.starts_at < :finish
    """), {"start": start, "finish": finish})).mappings().one()

    specialists = (await session.execute(text("""
        SELECT sp.id, sp.full_name, sp.specialization,
               count(DISTINCT sl.id) AS slots_total,
               count(*) FILTER (WHERE a.status = 'booked') AS booked,
               count(*) FILTER (WHERE a.status = 'cancelled') AS cancelled
          FROM specialists sp
          LEFT JOIN slots sl
            ON sl.specialist_id = sp.id
           AND sl.starts_at >= :start AND sl.starts_at < :finish
          LEFT JOIN appointments a ON a.slot_id = sl.id
         GROUP BY sp.id, sp.full_name, sp.specialization
         ORDER BY booked DESC, sp.full_name
         LIMIT 50
    """), {"start": start, "finish": finish})).mappings().all()

    services = (await session.execute(text("""
        SELECT sv.name, count(*) AS appointments
          FROM appointments a
          JOIN services sv ON sv.id = a.service_id
          JOIN slots s ON s.id = a.slot_id
         WHERE s.starts_at >= :start AND s.starts_at < :finish
         GROUP BY sv.name
         ORDER BY count(*) DESC, sv.name
         LIMIT 10
    """), {"start": start, "finish": finish})).mappings().all()

    total = overall["total"] or 0
    cancelled = overall["cancelled"] or 0
    share = (cancelled * 100.0 / total) if total else 0.0
    return {"total": total, "cancelled": cancelled, "share": share,
            "specialists": specialists, "services": services}

"""Тесты бизнес-правил варианта 3: бронирование, отмена, наложения, сводка."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.services import (BookingError, book_slot, cancel_appointment,
                          summary_data)


async def make_base(db, suffix=""):
    service_id = (await db.execute(text("""
        INSERT INTO services (name, specialization, duration_min, price)
        VALUES (:name, 'тест', 30, 1000) RETURNING id
    """), {"name": "Тестовая услуга " + suffix})).scalar_one()
    other_id = (await db.execute(text("""
        INSERT INTO services (name, specialization, duration_min, price)
        VALUES (:name, 'тест', 30, 1000) RETURNING id
    """), {"name": "Другая услуга " + suffix})).scalar_one()
    specialist_id = (await db.execute(text("""
        INSERT INTO specialists (full_name, specialization, room)
        VALUES (:name, 'тест', '999') RETURNING id
    """), {"name": "Тестовый Специалист " + suffix})).scalar_one()
    await db.execute(text("""
        INSERT INTO specialist_services (specialist_id, service_id)
        VALUES (:sp, :sv)
    """), {"sp": specialist_id, "sv": service_id})
    await db.commit()
    return specialist_id, service_id, other_id


async def make_slot(db, specialist_id, start):
    slot_id = (await db.execute(text("""
        INSERT INTO slots (specialist_id, starts_at, duration_min)
        VALUES (:sp, :start, 30) RETURNING id
    """), {"sp": specialist_id, "start": start})).scalar_one()
    await db.commit()
    return slot_id


async def cleanup(db, specialist_id, *service_ids):
    await db.execute(text("DELETE FROM appointments WHERE specialist_id = :sp"),
                     {"sp": specialist_id})
    await db.execute(text("DELETE FROM slots WHERE specialist_id = :sp"),
                     {"sp": specialist_id})
    await db.execute(text("DELETE FROM specialist_services WHERE specialist_id = :sp"),
                     {"sp": specialist_id})
    await db.execute(text("DELETE FROM specialists WHERE id = :sp"),
                     {"sp": specialist_id})
    for service_id in service_ids:
        await db.execute(text("DELETE FROM services WHERE id = :id"),
                         {"id": service_id})
    await db.commit()


def tomorrow(hour=10, minute=0):
    base = datetime.now(timezone.utc).replace(
        hour=hour, minute=minute, second=0, microsecond=0)
    return base + timedelta(days=2)


async def test_booking_free_slot(db):
    sp, sv, other = await make_base(db, "1")
    slot = await make_slot(db, sp, tomorrow())
    try:
        appointment = await book_slot(db, slot, sv, "Петров П.")
        status = (await db.execute(text(
            "SELECT status FROM appointments WHERE id = :id"),
            {"id": appointment})).scalar_one()
        assert status == "booked"
    finally:
        await cleanup(db, sp, sv, other)


async def test_same_slot_booked_twice_rejected(db):
    sp, sv, other = await make_base(db, "2")
    slot = await make_slot(db, sp, tomorrow())
    try:
        await book_slot(db, slot, sv, "Петров П.")
        with pytest.raises(BookingError) as error:
            await book_slot(db, slot, sv, "Сидоров С.")
        assert error.value.status == 409
    finally:
        await cleanup(db, sp, sv, other)


async def test_cancel_returns_slot_to_free(db):
    sp, sv, other = await make_base(db, "3")
    slot = await make_slot(db, sp, tomorrow())
    try:
        appointment = await book_slot(db, slot, sv, "Петров П.")
        await cancel_appointment(db, appointment)
        second = await book_slot(db, slot, sv, "Сидоров С.")
        assert second != appointment
    finally:
        await cleanup(db, sp, sv, other)


async def test_overlapping_slot_rejected(db):
    sp, sv, other = await make_base(db, "4")
    first = await make_slot(db, sp, tomorrow(10, 0))
    second = await make_slot(db, sp, tomorrow(10, 15))
    try:
        await book_slot(db, first, sv, "Петров П.")
        with pytest.raises(BookingError):
            await book_slot(db, second, sv, "Сидоров С.")
    finally:
        await cleanup(db, sp, sv, other)


async def test_specialist_without_service_rejected(db):
    sp, sv, other = await make_base(db, "5")
    slot = await make_slot(db, sp, tomorrow())
    try:
        with pytest.raises(BookingError) as error:
            await book_slot(db, slot, other, "Петров П.")
        assert error.value.status == 409
    finally:
        await cleanup(db, sp, sv, other)


async def test_summary_counts_cancelled_share(db):
    sp, sv, other = await make_base(db, "6")
    day = tomorrow()
    booked_slot = await make_slot(db, sp, day.replace(hour=9))
    cancelled_slot = await make_slot(db, sp, day.replace(hour=12))
    try:
        booked = await book_slot(db, booked_slot, sv, "Петров П.")
        cancelled = await book_slot(db, cancelled_slot, sv, "Сидоров С.")
        await cancel_appointment(db, cancelled)
        data = await summary_data(db, day.date(), day.date())
        assert data["total"] == 2
        assert data["cancelled"] == 1
        assert data["share"] == 50.0
        row = next(item for item in data["specialists"] if item["id"] == sp)
        assert row["booked"] == 1
        assert row["cancelled"] == 1
    finally:
        await cleanup(db, sp, sv, other)

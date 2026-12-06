"""Воспроизводимое наполнение базы сервиса записи на приём.

    python db/seed.py --volume small
    python db/seed.py --volume large

Повторный запуск с тем же объёмом даёт те же строки: генератор случайных чисел
и опорная дата фиксированы.
"""
import argparse
import asyncio
import hashlib
import os
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import asyncpg

SCHEMA = "aleksei_romanenkov"
BASE = datetime(2026, 11, 1, tzinfo=timezone.utc)
DAYS_BACK = 365
DAYS_FORWARD = 180
SLOTS_PER_DAY = 16
DAY_START_HOUR = 9

SURNAMES = [
    "Иванов", "Смирнов", "Кузнецов", "Попов", "Васильев", "Петров", "Соколов",
    "Михайлов", "Новиков", "Фёдоров", "Морозов", "Волков", "Алексеев", "Лебедев",
    "Семёнов", "Егоров", "Павлов", "Козлов", "Степанов", "Николаев", "Орлов",
    "Андреев", "Макаров", "Никитин", "Захаров", "Зайцев", "Соловьёв", "Борисов",
    "Яковлев", "Григорьев", "Романов", "Воробьёв", "Сергеев", "Кузьмин",
    "Фролов", "Александров", "Дмитриев", "Королёв", "Гусев", "Киселёв",
]
FEMALE_SURNAMES = [
    "Иванова", "Смирнова", "Кузнецова", "Попова", "Васильева", "Петрова",
    "Соколова", "Михайлова", "Новикова", "Фёдорова", "Морозова", "Волкова",
    "Алексеева", "Лебедева", "Семёнова", "Егорова", "Павлова", "Козлова",
    "Степанова", "Николаева", "Орлова", "Андреева", "Макарова", "Никитина",
    "Захарова", "Зайцева", "Соловьёва", "Борисова", "Яковлева", "Григорьева",
    "Романова", "Воробьёва", "Сергеева", "Кузьмина", "Фролова",
    "Александрова", "Дмитриева", "Королёва", "Гусева", "Киселёва",
]
MALE_NAMES = [
    "Алексей", "Дмитрий", "Иван", "Сергей", "Андрей", "Михаил", "Максим",
    "Егор", "Артём", "Николай", "Павел", "Роман", "Владимир", "Кирилл",
]
FEMALE_NAMES = [
    "Анна", "Мария", "Ольга", "Елена", "Татьяна", "Ирина", "Светлана",
    "Наталья", "Юлия", "Екатерина",
]
PATIENTS = ["Петрова", "Сидоров", "Ковалёв", "Тихонов", "Белов", "Крылов",
            "Громов", "Савельев", "Тарасов", "Мельников", "Щербаков", "Калинин"]
NAMES = MALE_NAMES + FEMALE_NAMES
SPECIALIZATIONS = [
    ("терапевт", "Терапия"), ("кардиолог", "Кардиология"),
    ("невролог", "Неврология"), ("хирург", "Хирургия"),
    ("офтальмолог", "Офтальмология"), ("стоматолог", "Стоматология"),
    ("лор", "Оториноларингология"), ("дерматолог", "Дерматология"),
    ("эндокринолог", "Эндокринология"), ("уролог", "Урология"),
]
SERVICES = [
    ("Первичный приём терапевта", "терапевт", 30, 2500),
    ("Консультация кардиолога", "кардиолог", 30, 2800),
    ("Консультация невролога", "невролог", 30, 2700),
    ("Консультация хирурга", "хирург", 30, 2900),
    ("Проверка зрения", "офтальмолог", 30, 1900),
    ("Осмотр стоматолога", "стоматолог", 30, 1700),
    ("Консультация оториноларинголога", "лор", 30, 2400),
    ("Консультация дерматолога", "дерматолог", 30, 2300),
    ("Консультация эндокринолога", "эндокринолог", 30, 2600),
    ("Консультация уролога", "уролог", 30, 2500),
    ("Повторный приём терапевта", "терапевт", 30, 1800),
    ("ЭКГ с расшифровкой", "кардиолог", 30, 2100),
    ("ЭЭГ", "невролог", 60, 3200),
    ("Перевязка", "хирург", 30, 1500),
    ("Тонометрия", "офтальмолог", 30, 1200),
    ("Лечение кариеса", "стоматолог", 60, 4500),
    ("Промывание лакун", "лор", 30, 2000),
    ("Дерматоскопия", "дерматолог", 30, 2200),
    ("УЗИ щитовидной железы", "эндокринолог", 30, 2400),
    ("УЗИ почек", "уролог", 30, 2300),
    ("Профилактический осмотр", "терапевт", 30, 1600),
    ("Холтеровское мониторирование", "кардиолог", 60, 3800),
    ("Блокада", "невролог", 30, 3000),
    ("Удаление новообразования", "хирург", 60, 5000),
    ("Аудиометрия", "лор", 30, 2100),
    ("Профессиональная чистка", "стоматолог", 60, 4000),
    ("Криотерапия", "дерматолог", 30, 2500),
    ("Анализ гормонов", "эндокринолог", 30, 2800),
    ("Цистоскопия", "уролог", 60, 4500),
    ("Подбор очков", "офтальмолог", 30, 1800),
]


def pwd(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def services_for(n: int):
    return [(i + 1, name, spec, duration, price)
            for i, (name, spec, duration, price) in enumerate(SERVICES[:n])]


def generate(volume: str):
    if volume == "small":
        n_spec, n_serv, n_slots, n_app = 10, 10, 500, 300
        rng = random.Random(1000)
    elif volume == "large":
        n_spec, n_serv, n_slots, n_app = 200, 30, 200000, 80000
        rng = random.Random(2000)
    else:
        raise SystemExit("объём: small или large")

    users = [(1, "admin", pwd("portal"), "admin"),
             (2, "registrar", pwd("portal"), "registrar"),
             (3, "doctor", pwd("portal"), "doctor")]

    services = services_for(n_serv)
    by_spec = {}
    for sid, name, spec, duration, price in services:
        by_spec.setdefault(spec, []).append(sid)

    specialists = []
    specialist_services = []
    for i in range(n_spec):
        spec, _ = SPECIALIZATIONS[i % len(SPECIALIZATIONS)]
        if i % 2 == 0:
            surname = SURNAMES[(i // 2) % len(SURNAMES)]
            name = MALE_NAMES[(i // 2) % len(MALE_NAMES)]
        else:
            surname = FEMALE_SURNAMES[(i // 2) % len(FEMALE_SURNAMES)]
            name = FEMALE_NAMES[(i // 2) % len(FEMALE_NAMES)]
        full = "%s %s" % (surname, name)
        specialists.append((i + 1, full, spec, "%d" % (100 + i % 50), True))
        for sid in by_spec[spec]:
            specialist_services.append((i + 1, sid))

    total_days = DAYS_BACK + DAYS_FORWARD
    per_specialist = n_slots // n_spec
    slots = []
    slot_id = 1
    for i in range(n_spec):
        sid = i + 1
        picks = rng.sample(range(total_days * SLOTS_PER_DAY), per_specialist)
        for pick in picks:
            day = pick // SLOTS_PER_DAY
            part = pick % SLOTS_PER_DAY
            starts = (BASE - timedelta(days=DAYS_BACK) + timedelta(days=day)
                      + timedelta(hours=DAY_START_HOUR, minutes=part * 30))
            slots.append((slot_id, sid, starts, 30))
            slot_id += 1

    for idx, (slot_id, sid, starts, duration) in enumerate(slots):
        if starts < BASE:
            shift = timedelta(days=sid % 7, minutes=30 * (sid % 2))
            slots[idx] = (slot_id, sid, starts - shift, duration)

    past = [s for s in slots if s[2] < BASE]
    rng.shuffle(past)
    chosen = past[:n_app]
    spec_services = {}
    for spec_id, service_id in specialist_services:
        spec_services.setdefault(spec_id, []).append(service_id)

    appointments = []
    for aid, (slot_id, spec_id, starts, _duration) in enumerate(chosen, start=1):
        service_id = rng.choice(spec_services[spec_id])
        patient = "%s %s." % (rng.choice(PATIENTS),
                              rng.choice(NAMES)[0])
        created = starts - timedelta(days=rng.randint(1, 30),
                                     hours=rng.randint(0, 8))
        cancelled = rng.random() < 0.12
        status = "cancelled" if cancelled else "booked"
        cancelled_at = (created + timedelta(hours=rng.randint(1, 48))
                        if cancelled else None)
        appointments.append((aid, slot_id, spec_id, service_id, patient,
                             status, created, cancelled_at))
    return users, services, specialists, specialist_services, slots, appointments


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--volume", choices=["small", "large"], default="small")
    args = ap.parse_args()
    dsn = os.environ.get("SEED_DSN",
                         "postgresql://portal:portal@db:5432/aleksei_romanenkov_dz1")
    users, services, specialists, spec_serv, slots, appointments = generate(args.volume)

    conn = await asyncpg.connect(dsn)
    try:
        await conn.execute(Path("db/schema.sql").read_text())
        await conn.execute("SET search_path TO %s" % SCHEMA)
        await conn.execute(
            "TRUNCATE %s.appointments, %s.slots, %s.specialist_services, "
            "%s.services, %s.specialists, %s.users RESTART IDENTITY CASCADE"
            % ((SCHEMA,) * 6))
        await conn.copy_records_to_table("users", records=users, schema_name=SCHEMA)
        await conn.copy_records_to_table("services", records=services, schema_name=SCHEMA)
        await conn.copy_records_to_table("specialists", records=specialists, schema_name=SCHEMA)
        await conn.copy_records_to_table("specialist_services", records=spec_serv, schema_name=SCHEMA)
        await conn.copy_records_to_table("slots", records=slots, schema_name=SCHEMA)
        await conn.copy_records_to_table("appointments", records=appointments, schema_name=SCHEMA)
        for table in ("users", "services", "specialists", "slots", "appointments"):
            await conn.execute(
                "SELECT setval(pg_get_serial_sequence('%s.%s', 'id'), "
                "coalesce((SELECT max(id) FROM %s.%s), 1))"
                % (SCHEMA, table, SCHEMA, table))
        print("наполнение %s: специалистов %d, услуг %d, слотов %d, записей %d"
              % (args.volume, len(specialists), len(services), len(slots),
                 len(appointments)))
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())

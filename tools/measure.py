"""Замер времени ответа операций сервиса (p50, p95, максимум, размер).

    python tools/measure.py --base http://localhost:30000 --repeats 20
"""
import argparse
import json
import math
import re
import statistics
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar


def login(base, user, password):
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.open(base + "/login")
    data = urllib.parse.urlencode({"login": user, "password": password}).encode()
    opener.open(base + "/login", data=data)
    return opener


def first_appointment(opener, base):
    body = opener.open(base + "/appointments?page=1&size=20").read().decode()
    match = re.search(r'/appointments/(\d+)', body)
    return int(match.group(1))


def measure(opener, base, path, repeats):
    times, size = [], 0
    for attempt in range(repeats + 1):
        response = opener.open(base + path)
        body = response.read()
        size = len(body)
        if attempt:
            times.append(float(response.headers.get("X-Response-Time-ms", 0)))
    times.sort()
    p95 = times[math.ceil(0.95 * len(times)) - 1]
    return statistics.median(times), p95, times[-1], size


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:30000")
    ap.add_argument("--user", default="registrar")
    ap.add_argument("--password", default="portal")
    ap.add_argument("--repeats", type=int, default=20)
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    opener = login(args.base, args.user, args.password)
    appointment_id = first_appointment(opener, args.base)
    operations = [
        ("Список записей (фильтр)", "/appointments?status=booked&page=1"),
        ("Список записей (без фильтра)", "/appointments?page=1&size=20"),
        ("Карточка записи", "/appointments/%d" % appointment_id),
        ("Свободные слоты", "/appointments/new?service_id=1"),
        ("Сводка за 30 дней", "/summary"),
    ]
    print("условия: портал %s, учётная запись %s, повторов %d (плюс прогрев), "
          "карточка №%d" % (args.base, args.user, args.repeats, appointment_id))
    print("%-32s %10s %10s %10s %10s" % ("операция", "p50, мс", "p95, мс",
                                        "макс, мс", "ответ, байт"))
    result = []
    for name, path in operations:
        p50, p95, mx, size = measure(opener, args.base, path, args.repeats)
        result.append({"operation": name, "p50": p50, "p95": p95,
                       "max": mx, "size": size})
        print("%-32s %10.1f %10.1f %10.1f %10d" % (name, p50, p95, mx, size))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"appointment_id": appointment_id, "operations": result},
                      fh, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()

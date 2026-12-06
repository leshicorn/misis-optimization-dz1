"""Разложение времени операции: страница, база, код и число запросов.

Запускается внутри контейнера api (там есть asyncpg):

    python tools/sloi.py --url "/appointments?status=booked&page=1"
"""
import argparse
import asyncio
import os
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

import asyncpg

DSN = os.environ.get(
    "SEED_DSN", "postgresql://portal:portal@db:5432/aleksei_romanenkov_dz1")


def login(base, user, password):
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.open(base + "/login")
    opener.open(base + "/login", data=urllib.parse.urlencode(
        {"login": user, "password": password}).encode())
    opener.open(base + "/").read()
    return opener


def request(opener, base, path):
    response = opener.open(base + path)
    response.read()
    return float(response.headers.get("X-Response-Time-ms", 0))


async def run(base, path, user, password, top):
    opener = login(base, user, password)
    request(opener, base, path)

    conn = await asyncpg.connect(DSN)
    try:
        await conn.execute("SELECT pg_stat_statements_reset()")
        page_ms = request(opener, base, path)
        rows = await conn.fetch("""
            SELECT calls, round(total_exec_time::numeric, 2) AS total_ms,
                   left(regexp_replace(query, '\\s+', ' ', 'g'), 70) AS query
              FROM pg_stat_statements
             WHERE query LIKE '%FROM%'
               AND query NOT LIKE '%pg_stat_statements%'
             ORDER BY total_exec_time DESC
             LIMIT $1
        """, top)
        total = await conn.fetchrow("""
            SELECT coalesce(sum(calls), 0) AS calls,
                   round(coalesce(sum(total_exec_time), 0)::numeric, 2) AS total_ms
              FROM pg_stat_statements
             WHERE query LIKE '%FROM%'
               AND query NOT LIKE '%pg_stat_statements%'
        """)
    finally:
        await conn.close()

    print("страница: %s" % path)
    print("%8s %12s  %s" % ("вызовов", "суммарно, мс", "запрос"))
    for row in rows:
        print("%8d %12s  %s" % (row["calls"], row["total_ms"], row["query"]))
    print("%8s %12s  %s" % ("-" * 7, "-" * 12, "-" * 40))
    print("%8d %12s  всего в базе за один визит"
          % (total["calls"], total["total_ms"]))
    print()
    print("время страницы:  %8.1f мс" % page_ms)
    print("из них в базе:   %8.1f мс" % float(total["total_ms"]))
    print("значит в коде:   %8.1f мс" % (page_ms - float(total["total_ms"])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--user", default="registrar")
    ap.add_argument("--password", default="portal")
    ap.add_argument("--url", required=True)
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args()
    asyncio.run(run(args.base, args.url, args.user, args.password, args.top))


if __name__ == "__main__":
    main()

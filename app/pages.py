"""Экраны сервиса записи на приём."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from . import services
from .auth import check_password, current_user
from .db import get_session

router = APIRouter()
templates = None
PAGE_SIZE = 20


def render(request, name, user, **context):
    return templates.TemplateResponse(request, name, {"user": user, **context})


def require(user):
    return RedirectResponse("/login", status_code=302) if not user else None


def parse_date(value: str, default: date):
    try:
        return date.fromisoformat(value) if value else default
    except ValueError:
        return default


@router.get("/", response_class=HTMLResponse)
async def index(request: Request, session: AsyncSession = Depends(get_session)):
    user = await current_user(request, session)
    return require(user) or RedirectResponse("/appointments", status_code=302)


@router.get("/login", response_class=HTMLResponse)
async def login_form(request: Request, session: AsyncSession = Depends(get_session)):
    return render(request, "login.html", None)


@router.post("/login")
async def login(request: Request, login: str = Form(...),
                password: str = Form(...),
                session: AsyncSession = Depends(get_session)):
    user = await check_password(session, login, password)
    if not user:
        return templates.TemplateResponse(
            request, "login.html",
            {"user": None, "error": "Неверный логин или пароль"},
            status_code=401)
    request.session["user"] = user["login"]
    return RedirectResponse("/appointments", status_code=302)


@router.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=302)


@router.get("/appointments", response_class=HTMLResponse)
async def appointments_list(request: Request, status: str = "",
                            specialist_id: int = 0, date_from: str = "",
                            date_to: str = "", page: int = 1, size: int = PAGE_SIZE,
                            session: AsyncSession = Depends(get_session)):
    user = await current_user(request, session)
    redirect = require(user)
    if redirect:
        return redirect
    page = max(page, 1)
    size = min(max(size, 1), 100)

    where, params = ["1 = 1"], {}
    if status:
        where.append("a.status = :status")
        params["status"] = status
    if specialist_id:
        where.append("a.specialist_id = :specialist")
        params["specialist"] = specialist_id
    if date_from:
        where.append("s.starts_at >= :date_from")
        params["date_from"] = datetime.fromisoformat(date_from)
    if date_to:
        where.append("s.starts_at < :date_to")
        params["date_to"] = datetime.fromisoformat(date_to) + timedelta(days=1)
    clause = " AND ".join(where)

    total = (await session.execute(text(
        f"SELECT count(*) FROM appointments a JOIN slots s ON s.id = a.slot_id "
        f"WHERE {clause}"), params)).scalar_one()

    params.update({"limit": size, "offset": (page - 1) * size})
    rows = (await session.execute(text(f"""
        SELECT a.id, a.patient_name, a.status, a.created_at, a.cancelled_at,
               s.starts_at, s.duration_min,
               sp.full_name AS specialist, sp.specialization,
               sv.name AS service, sv.price
          FROM appointments a
          JOIN slots s ON s.id = a.slot_id
          JOIN specialists sp ON sp.id = a.specialist_id
          JOIN services sv ON sv.id = a.service_id
         WHERE {clause}
         ORDER BY s.starts_at DESC, a.id DESC
         LIMIT :limit OFFSET :offset
    """), params)).mappings().all()

    specialists = (await session.execute(text(
        "SELECT id, full_name FROM specialists ORDER BY full_name"
    ))).mappings().all()

    return render(request, "appointments.html", user, rows=rows, total=total,
                  page=page, size=size, pages=max((total + size - 1) // size, 1),
                  specialists=specialists, status=status,
                  specialist_id=specialist_id, date_from=date_from,
                  date_to=date_to)


@router.get("/appointments/new", response_class=HTMLResponse)
async def appointment_form(request: Request, service_id: int = 0,
                           date_from: str = "", date_to: str = "",
                           session: AsyncSession = Depends(get_session)):
    user = await current_user(request, session)
    redirect = require(user)
    if redirect:
        return redirect
    today = date.today()
    from_date = parse_date(date_from, today)
    to_date = parse_date(date_to, today + timedelta(days=60))
    services_list = (await session.execute(text(
        "SELECT id, name, duration_min, price FROM services ORDER BY name"
    ))).mappings().all()

    service, rows, error = None, [], None
    if service_id:
        try:
            service, rows = await services.free_slots(
                session, service_id, from_date, to_date)
        except services.BookingError as exc:
            error = exc.message
    return render(request, "new.html", user, services=services_list,
                  service=service, rows=rows, service_id=service_id,
                  date_from=from_date.isoformat(),
                  date_to=to_date.isoformat(), error=error)


@router.post("/appointments")
async def appointment_create(request: Request, slot_id: int = Form(...),
                             service_id: int = Form(...),
                             patient_name: str = Form(""),
                             session: AsyncSession = Depends(get_session)):
    user = await current_user(request, session)
    redirect = require(user)
    if redirect:
        return redirect
    try:
        new_id = await services.book_slot(session, slot_id, service_id,
                                          patient_name)
    except services.BookingError as exc:
        await session.rollback()
        today = date.today()
        services_list = (await session.execute(text(
            "SELECT id, name, duration_min, price FROM services ORDER BY name"
        ))).mappings().all()
        service, rows = None, []
        try:
            service, rows = await services.free_slots(
                session, service_id, today, today + timedelta(days=60))
        except services.BookingError:
            pass
        return templates.TemplateResponse(
            request, "new.html",
            {"user": user, "services": services_list, "service": service,
             "rows": rows, "service_id": service_id,
             "date_from": today.isoformat(),
             "date_to": (today + timedelta(days=60)).isoformat(),
             "error": exc.message},
            status_code=exc.status)
    return RedirectResponse("/appointments/%d" % new_id, status_code=302)


@router.get("/appointments/{appointment_id}", response_class=HTMLResponse)
async def appointment_card(appointment_id: int, request: Request,
                           session: AsyncSession = Depends(get_session)):
    user = await current_user(request, session)
    redirect = require(user)
    if redirect:
        return redirect
    item = (await session.execute(text("""
        SELECT a.id, a.patient_name, a.status, a.created_at, a.cancelled_at,
               s.starts_at, s.duration_min,
               sp.id AS specialist_id, sp.full_name AS specialist,
               sp.specialization, sp.room,
               sv.name AS service, sv.duration_min AS service_duration,
               sv.price
          FROM appointments a
          JOIN slots s ON s.id = a.slot_id
          JOIN specialists sp ON sp.id = a.specialist_id
          JOIN services sv ON sv.id = a.service_id
         WHERE a.id = :id
    """), {"id": appointment_id})).mappings().first()
    if not item:
        return templates.TemplateResponse(
            request, "not_found.html", {"user": user}, status_code=404)

    related = (await session.execute(text("""
        SELECT a.id, a.patient_name, a.status, s.starts_at, sv.name AS service
          FROM appointments a
          JOIN slots s ON s.id = a.slot_id
          JOIN services sv ON sv.id = a.service_id
         WHERE a.specialist_id = :spec AND a.id <> :id
           AND s.starts_at >= date_trunc('day', CAST(:starts AS timestamptz))
           AND s.starts_at < date_trunc('day', CAST(:starts AS timestamptz)) + interval '1 day'
         ORDER BY s.starts_at
         LIMIT 10
    """), {"spec": item["specialist_id"], "id": appointment_id,
           "starts": item["starts_at"]})).mappings().all()
    return render(request, "appointment.html", user, item=item, related=related)


@router.post("/appointments/{appointment_id}/cancel")
async def appointment_cancel(appointment_id: int, request: Request,
                             session: AsyncSession = Depends(get_session)):
    user = await current_user(request, session)
    redirect = require(user)
    if redirect:
        return redirect
    try:
        await services.cancel_appointment(session, appointment_id)
    except services.BookingError as exc:
        return RedirectResponse(
            "/appointments/%d?error=%s" % (appointment_id, exc.message),
            status_code=302)
    return RedirectResponse("/appointments/%d" % appointment_id,
                            status_code=302)


@router.get("/summary", response_class=HTMLResponse)
async def summary(request: Request, date_from: str = "", date_to: str = "",
                  session: AsyncSession = Depends(get_session)):
    user = await current_user(request, session)
    redirect = require(user)
    if redirect:
        return redirect
    today = date.today()
    start = parse_date(date_from, today - timedelta(days=30))
    finish = parse_date(date_to, today)
    data = await services.summary_data(session, start, finish)
    return render(request, "summary.html", user, data=data,
                  date_from=start.isoformat(), date_to=finish.isoformat())


@router.get("/healthz")
async def healthz(session: AsyncSession = Depends(get_session)):
    await session.execute(text("SELECT 1"))
    return Response("ok", media_type="text/plain")

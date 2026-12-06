"""Тесты операций контракта: коды ответов и поведение без авторизации."""


async def test_guest_redirected_to_login(client):
    response = await client.get("/appointments")
    assert response.status_code == 302
    assert response.headers["location"] == "/login"


async def test_wrong_password_rejected(client):
    response = await client.post(
        "/login", data={"login": "registrar", "password": "нет"})
    assert response.status_code == 401
    assert "Неверный логин или пароль" in response.text


async def test_login_opens_list(logged):
    response = await logged.get("/appointments")
    assert response.status_code == 200
    assert "Записи на приём" in response.text


async def test_list_filters_and_pagination(logged):
    response = await logged.get(
        "/appointments?status=booked&page=1&size=5")
    assert response.status_code == 200
    assert "Страница 1" in response.text
    bad = await logged.get("/appointments?page=abc")
    assert bad.status_code == 422


async def test_card_and_missing_card(logged):
    response = await logged.get("/appointments/1")
    assert response.status_code == 200
    assert "Запись №1" in response.text
    missing = await logged.get("/appointments/99999999")
    assert missing.status_code == 404


async def test_free_slots_page(logged):
    response = await logged.get("/appointments/new?service_id=1")
    assert response.status_code == 200
    assert "Свободные слоты" in response.text


async def test_summary_page(logged):
    response = await logged.get("/summary")
    assert response.status_code == 200
    assert "Сводка за период" in response.text
    assert "Загрузка специалистов" in response.text


async def test_healthz(client):
    response = await client.get("/healthz")
    assert response.status_code == 200
    assert response.text == "ok"

"""Авторизация: логин и подписанная кука сессии."""
import hashlib

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


def hash_password(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


async def load_user(session: AsyncSession, login: str):
    row = (await session.execute(
        text("SELECT id, login, role FROM users WHERE login = :login"),
        {"login": login})).mappings().first()
    return dict(row) if row else None


async def check_password(session: AsyncSession, login: str, password: str):
    row = (await session.execute(
        text("SELECT id, login, role FROM users "
             "WHERE login = :login AND password = :password"),
        {"login": login, "password": hash_password(password)})).mappings().first()
    return dict(row) if row else None


async def current_user(request, session: AsyncSession):
    login = request.session.get("user")
    if not login:
        return None
    return await load_user(session, login)

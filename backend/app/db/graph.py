from neo4j import AsyncDriver, AsyncGraphDatabase

from app.config import get_settings

_driver: AsyncDriver | None = None


def get_driver() -> AsyncDriver:
    global _driver
    if _driver is None:
        s = get_settings()
        _driver = AsyncGraphDatabase.driver(s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password))
    return _driver


async def ping() -> bool:
    await get_driver().verify_connectivity()
    return True


async def close() -> None:
    global _driver
    if _driver is not None:
        await _driver.close()
        _driver = None

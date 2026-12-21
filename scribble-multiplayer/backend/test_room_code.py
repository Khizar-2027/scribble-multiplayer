import asyncio

from app.db.session import AsyncSessionLocal
from app.services.room_service import generate_unique_room_code


async def main():
    async with AsyncSessionLocal() as session:
        code = await generate_unique_room_code(session)
        print("Generated unique room code:", code)


asyncio.run(main())
"""Rejalashtirilgan testlar: guruh ro'yxati ochiladi, umumiy ro'yxat, hammasini o'chirish (bot va Mini App)."""
import asyncio
from datetime import timedelta

from aiohttp.test_utils import TestClient, TestServer

from bot import keyboards as kb
from bot import texts as T
from bot.timeutil import utcnow
from bot.web.api import create_app
from tests.test_flow import build_dispatcher, cb_update, msg_update, out_text
from tests.test_schedule import ADMIN, SUPER, U1, setup
from tests.webapp_seed import init_data


async def make_tests(db, g):
    now = utcnow()
    s = await db.create_test(g.id, "Ertangi test", "ABCD", None, None, ADMIN)
    await db.schedule_test(s.id, now + timedelta(days=1), None, None)
    q = await db.create_test(g.id, "Navbatdagi", "ABCD", None, None, ADMIN)
    await db.queue_test(q.id, 24, now)
    d = await db.create_test(g.id, "Qoralama", "ABCD", None, None, ADMIN)
    return s, q, d


def test_bot_upcoming_and_delete_all():
    async def scenario():
        db, cfg, session, bot, g = await setup()
        s, q, d = await make_tests(db, g)
        dp = build_dispatcher(db, cfg)

        async def run(uid, update):
            session.sent.clear()
            await dp.feed_update(bot, update)
            return [out_text(m) for m in session.sent if out_text(m)]

        # guruh testlari ro'yxati rejalashtirilgan test bilan ham ochiladi
        out = await run(ADMIN, cb_update(ADMIN, kb.GroupCb(action="tests", group_id=g.id)))
        assert any("rejalashtirilgan" in o for o in out)
        out = await run(ADMIN, msg_update(ADMIN, T.BTN_UPCOMING))
        assert "Ertangi test" in out[0] and "Navbatdagi" in out[0] and "Qoralama" not in out[0]
        await run(ADMIN, cb_update(ADMIN, kb.UpcomingCb(action="delall")))
        out = await run(ADMIN, cb_update(ADMIN, kb.UpcomingCb(action="delall_ok")))
        assert any("2 ta" in o for o in out)
        assert await db.get_test(s.id) is None and await db.get_test(q.id) is None
        assert await db.get_test(d.id) is not None          # qoralama qoladi
        out = await run(SUPER, msg_update(SUPER, T.BTN_UPCOMING))
        assert "yo'q" in out[0]
        await db.close()

    asyncio.run(scenario())


def test_api_upcoming():
    async def scenario():
        db, cfg, session, bot, g = await setup()
        s, q, d = await make_tests(db, g)
        client = TestClient(TestServer(create_app(db, bot, cfg)))
        await client.start_server()
        h = {"X-Telegram-Init-Data": init_data(ADMIN)}
        data = await (await client.get("/api/admin/groups", headers=h)).json()
        assert [t["title"] for t in data["upcoming"]] == ["Ertangi test", "Navbatdagi"]
        assert data["upcoming"][0]["group"] == "G"
        r = await client.post("/api/admin/upcoming/delete", headers={"X-Telegram-Init-Data": init_data(U1)})
        assert r.status == 403
        r = await (await client.post("/api/admin/upcoming/delete", headers=h)).json()
        assert r["deleted"] == 2
        assert (await (await client.get("/api/admin/groups", headers=h)).json())["upcoming"] == []
        await client.close()
        await db.close()

    asyncio.run(scenario())

import asyncio

from django.test import SimpleTestCase
from . import live


class LiveDeliveryTests(SimpleTestCase):
    async def test_change_signals_are_scoped_and_disconnects_unregister(self):
        before = len(live._listeners)
        stream = live.hints(["cy"], 12)
        try:
            self.assertIn("data: ready", await anext(stream))
            change = asyncio.create_task(anext(stream))
            live.notify("mg")
            live.notify("cy", user_id=18)
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            self.assertFalse(change.done())
            await asyncio.to_thread(live.notify, "cy", 12)
            self.assertEqual(await asyncio.wait_for(change, timeout=2), "data: changed\n\n")
        finally:
            await stream.aclose()
        self.assertEqual(len(live._listeners), before)

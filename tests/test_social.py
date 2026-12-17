import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hub"))
from hub import Caller, Hub


class Writer:
    def __init__(self):
        self.transport = self
        self.messages = []

    def get_write_buffer_size(self):
        return 0

    def is_closing(self):
        return False

    def write(self, message):
        self.messages.append(message.decode("ascii").strip())


class SocialTests(unittest.TestCase):
    def setUp(self):
        self.hub = Hub({"lab": "test"})
        self.addCleanup(self.hub.stats.close)
        self.a = Caller("lab/1", "Ada@lab", Writer())
        self.b = Caller("lab/2", "Bea@lab", Writer())
        for caller in (self.a, self.b):
            self.hub.community.remember(caller)
            self.hub.online[caller.id] = caller

    def test_history_is_bounded_and_private_chat_is_excluded(self):
        for index in range(55):
            self.hub.command(self.a, f"public message {index:02}")
        self.hub.command(self.a, "/private hidden")
        self.hub.command(self.a, "private message")
        self.hub.command(self.b, "/catchup")
        output = self.b.writer.messages[-51:]
        self.assertIn("50 retained messages", output[0])
        self.assertIn("public message 05", output[1])
        self.assertIn("public message 54", output[-1])
        self.assertFalse(any("private message" in line for line in output))

    def test_ghost_survives_restart_and_resumes_once(self):
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp) / "hub.sqlite")
            first = Hub({"lab": "test"}, path)
            first.command(self.a, "/join retro")
            first.command(self.a, "already read")
            first.command(self.a, "/ghost")
            self.assertTrue(self.a.parked)
            first.stats.close()
            second = Hub({"lab": "test"}, path)
            try:
                second.deliver_chat("retro", "missed message")
                room, cursor = second.social.resume(self.a)
                self.assertEqual(room, "retro")
                second.social.history(self.a, after=cursor)
                self.assertIn("missed message", self.a.writer.messages[-1])
                self.assertIn("1 retained messages", self.a.writer.messages[-2])
                self.assertIsNone(second.social.resume(self.a))
            finally:
                second.stats.close()

    def test_canvas_actions_badges_and_status(self):
        self.hub.command(self.a, "/canvas put 1 1 *")
        self.hub.command(self.b, "/canvas")
        self.assertTrue(any(line.startswith("|*") for line in self.b.writer.messages))
        self.hub.admin("mod lab/1")
        self.hub.command(self.a, "/action add cheers $user cheers for $target")
        self.hub.command(self.a, "/action cheers lab/2")
        self.assertIn("* Ada@lab cheers for you", self.b.writer.messages)
        self.assertIn("* Ada@lab cheers for Bea@lab", self.a.writer.messages)
        self.hub.command(self.a, "/mode +m")
        self.hub.command(self.b, "/canvas erase 1 1")
        self.assertIn("moderated", self.b.writer.messages[-1])
        self.hub.command(self.a, "/badge O O| ^ |---")
        self.hub.command(self.b, "/look lab/1")
        self.assertTrue(any("O O" in line for line in self.b.writer.messages))
        self.hub.command(self.a, "/status Playing LORD")
        self.hub.command(self.b, "/who")
        self.assertTrue(any("Playing LORD" in line for line in self.b.writer.messages))


if __name__ == "__main__":
    unittest.main()

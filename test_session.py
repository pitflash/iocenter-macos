import unittest
from unittest.mock import patch

import bqlink


class InactiveSessionTests(unittest.TestCase):
    def link(self, exchange):
        link = object.__new__(bqlink.QLink)
        link.allowed_commands = {(0x10, 0x06)}
        link.session = 2
        link.fd = None
        link._exchange = exchange

        def reopen():
            link.session, link.active = 3, True

        link._open_session = reopen
        return link

    def test_rejected_write_is_retried_after_reactivation(self):
        calls = []

        def exchange(command, payload=b"", session=None, return_frame=False):
            calls.append((command, payload))
            if command == (0x10, 0x06) and len(calls) == 1:
                raise bqlink.NotActiveError("9")
            return b"ok"

        with patch.object(bqlink.time, "sleep"):
            self.assertEqual(self.link(exchange).request((0x10, 0x06)), b"ok")
        self.assertEqual(calls[1], (bqlink.CMD_CLOSE_SESSION, b"\x02"))
        self.assertEqual(len(calls), 3)


if __name__ == "__main__":
    unittest.main()

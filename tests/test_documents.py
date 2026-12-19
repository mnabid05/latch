import unittest

from latch.documents import decode, DocumentError


class DocumentTests(unittest.TestCase):
    def test_limits_and_duplicate_names_apply_at_every_depth(self):
        self.assertEqual(decode(b"{}", limit=2), {})
        for raw in (b" " * 1025, br'[{"a":1,"\u0061":2}]', b"NaN", b"1.2", b"\xff"):
            with self.assertRaises(DocumentError):
                decode(raw, limit=1024)

    def test_portable_integer_bounds(self):
        for n in (-2**63, 0, 2**63-1):
            self.assertEqual(decode(str(n).encode()), n)
        for n in (2**63, -2**63-1, 10**1000):
            with self.assertRaises(DocumentError):
                decode(str(n).encode())

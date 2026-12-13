import unittest

import app


class AppTest(unittest.TestCase):
    def test_health(self):
        self.assertEqual(app.handle("/health"), (200, "ok"))

    def test_version_route(self):
        status, body = app.handle("/version")
        self.assertEqual(status, 200)
        self.assertRegex(body, r"^\d+\.\d+\.\d+$")

    def test_unknown(self):
        self.assertEqual(app.handle("/nope")[0], 404)


if __name__ == "__main__":
    unittest.main()

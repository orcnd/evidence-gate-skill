import unittest

from pagination import page_count, paginate


class PageCountTest(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(page_count(20, 10), 2)

    def test_partial(self):
        self.assertEqual(page_count(21, 10), 3)

    def test_empty(self):
        self.assertEqual(page_count(0, 10), 0)


class PaginateTest(unittest.TestCase):
    def test_rejects_page_zero(self):
        with self.assertRaises(ValueError):
            paginate(list(range(5)), 0)


if __name__ == "__main__":
    unittest.main()

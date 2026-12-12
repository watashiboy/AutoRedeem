import unittest

from reset_voucher import select_targets

URL_ONE = "https://gift.truemoney.com/campaign/AbCdEf?x=1"
URL_TWO = "https://gift.truemoney.com/campaign/ZyXwVu?x=2"


def make_rows(*urls):
    return [{"id": index, "voucher_url": url, "status": "notified",
             "detected_at": "2026-01-01T00:00:00+00:00", "chat_title": "Test"}
            for index, url in enumerate(urls, start=1)]


class SelectTargetsTests(unittest.TestCase):
    def setUp(self):
        self.rows = make_rows(URL_ONE, URL_TWO)

    def test_selects_by_id(self):
        self.assertEqual([row["id"] for row in select_targets(self.rows, row_id=2)], [2])

    def test_selects_normalized_url(self):
        target = "http://www.gift.truemoney.com/campaign/AbCdEf?x=1#fragment"
        self.assertEqual([row["id"] for row in select_targets(self.rows, url=target)], [1])

    def test_selects_by_masked_reference(self):
        self.assertEqual([row["id"] for row in select_targets(self.rows, ref="Ab…Ef")], [1])

    def test_selects_last(self):
        self.assertEqual([row["id"] for row in select_targets(self.rows, last=True)], [1])

    def test_unknown_reference_returns_nothing(self):
        self.assertEqual(select_targets(self.rows, ref="zz…zz"), [])


if __name__ == "__main__":
    unittest.main()

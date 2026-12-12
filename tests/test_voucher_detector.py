import unittest

from voucher_detector import extract_voucher_urls, masked_reference


class VoucherDetectorTests(unittest.TestCase):
    def test_extracts_and_normalizes_multiple_links(self):
        text = "See gift.truemoney.com/campaign/?v=one and https://gift.truemoney.com/campaign/AbC?x=1"
        self.assertEqual(extract_voucher_urls(text), [
            "https://gift.truemoney.com/campaign/?v=one",
            "https://gift.truemoney.com/campaign/AbC?x=1",
        ])

    def test_ignores_lookalikes_and_other_paths(self):
        text = "https://gift.truemoney.com.evil.test/campaign/x https://gift.truemoney.com/other/x"
        self.assertEqual(extract_voucher_urls(text), [])

    def test_deduplicates_and_masks_reference(self):
        url = "https://gift.truemoney.com/campaign/AbCdEf?secret=value"
        self.assertEqual(extract_voucher_urls(url + " " + url), [url])
        self.assertEqual(masked_reference(url), "Ab…Ef")

    def test_masks_voucher_id_from_query_when_path_is_campaign(self):
        url = "https://gift.truemoney.com/campaign/?v=AbCdEf123"
        self.assertEqual(masked_reference(url), "Ab…23")

    def test_extracts_link_without_slash_before_query(self):
        url = "https://gift.truemoney.com/campaign?v=AbCdEf123"
        self.assertEqual(extract_voucher_urls(url), [url])
        self.assertEqual(masked_reference(url), "Ab…23")

    def test_ignores_campaign_page_without_voucher(self):
        self.assertEqual(extract_voucher_urls("https://gift.truemoney.com/campaign"), [])
        self.assertEqual(extract_voucher_urls("https://gift.truemoney.com/campaign/"), [])


if __name__ == "__main__":
    unittest.main()

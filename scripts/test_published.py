"""Cover stale HTTP 200 responses on the subscription URLs used by phones."""

from io import BytesIO
import unittest
from unittest.mock import patch

from verify_config import download


class PublishedContentTests(unittest.TestCase):
    url = "https://example.org/Shadowrocket.conf"

    @patch("verify_config.time.sleep")
    @patch("verify_config.urlopen")
    def test_stale_cache_then_updated_content(self, fetch, sleep):
        fetch.side_effect = [BytesIO(b"old\n"), BytesIO(b"current\r\n")]
        self.assertEqual(download(self.url, expected="current\n"), "current\n")
        sleep.assert_called_once_with(10)
        self.assertEqual(fetch.call_count, 2)
        last_request = fetch.call_args.args[0]
        self.assertEqual(last_request.full_url, self.url)
        self.assertEqual(dict(last_request.header_items())["Cache-control"], "no-cache")

    @patch("verify_config.time.sleep")
    @patch("verify_config.urlopen")
    def test_persistent_mismatch_is_reported(self, fetch, sleep):
        fetch.side_effect = [BytesIO(b"old") for _ in range(3)]
        with self.assertRaisesRegex(ValueError, "still differs"):
            download(self.url, expected="current")
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [10, 20])


if __name__ == "__main__":
    unittest.main()

import unittest
from network_policy import external_asset_request


class ExternalAssetPolicyTests(unittest.TestCase):
    def test_allows_only_https_presentation_gets(self):
        for kind in ('stylesheet', 'script', 'image', 'font'):
            with self.subTest(kind=kind):
                self.assertTrue(external_asset_request('https://cdn.example.org/asset', kind, 'GET'))
        self.assertFalse(external_asset_request('http://cdn.example.org/theme.css', 'stylesheet', 'GET'))
        self.assertFalse(external_asset_request('https://api.example.org/data', 'xhr', 'GET'))
        self.assertFalse(external_asset_request('https://api.example.org/data', 'fetch', 'GET'))
        self.assertFalse(external_asset_request('https://cdn.example.org/theme.css', 'stylesheet', 'POST'))

    def test_blocks_private_and_local_destinations(self):
        for url in ('https://127.0.0.1/secret', 'https://10.0.0.7/private.css',
                    'https://localhost/asset.js', 'https://postgres:5432/db'):
            with self.subTest(url=url):
                self.assertFalse(external_asset_request(url, 'image', 'GET'))


if __name__ == '__main__':
    unittest.main()

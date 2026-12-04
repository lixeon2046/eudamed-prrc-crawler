"""Unit tests for endpoint parameters and payload extraction."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eudamed import api  # noqa: E402


class ApiTests(unittest.TestCase):
    def test_page_size_is_clamped_to_server_cap(self):
        self.assertEqual(api.clamp_page_size(1000), api.MAX_PAGE_SIZE)
        self.assertEqual(api.clamp_page_size(500), api.MAX_PAGE_SIZE)
        self.assertEqual(api.clamp_page_size(0), 1)
        self.assertEqual(api.clamp_page_size("bad"), api.DEFAULT_PAGE_SIZE)

    def test_search_params_use_clamped_size(self):
        params = dict(api.search_params(0, page_size=1000))
        self.assertEqual(int(params["pageSize"]), api.MAX_PAGE_SIZE)
        self.assertEqual(int(params["size"]), api.MAX_PAGE_SIZE)
        self.assertEqual(params["languageIso2Code"], "en")
        self.assertEqual(params["countryIso2Code"], "CN")

    def test_extract_prrc(self):
        detail = {"actorDataPublicView": {
            "regulatoryComplianceResponsibles": [
                {"firstName": "San", "familyName": "Zhang",
                 "telephone": "123", "electronicMail": "san@example.com",
                 "position": "a) ..."},
                {"firstName": "", "familyName": "", "telephone": None,
                 "electronicMail": "qa@example.com"},
            ],
        }}
        persons = api.extract_prrc(detail)
        self.assertEqual(len(persons), 2)
        self.assertEqual(persons[0]["name"], "San Zhang")
        self.assertEqual(persons[0]["email"], "san@example.com")
        self.assertIsNone(persons[1]["name"])

    def test_row_to_actor_requires_uuid(self):
        self.assertIsNone(api.row_to_actor({"srn": "CN-MF-1"}))
        actor = api.row_to_actor({"uuid": "u", "srn": "CN-MF-1",
                                  "names": {"textByDefaultLanguage": "A"},
                                  "countryIso2Code": "CN"})
        self.assertEqual(actor["srn"], "CN-MF-1")
        self.assertEqual(actor["name"], "A")


if __name__ == "__main__":
    unittest.main()

"""Unit tests for the Chinese region classifier (v1.1)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eudamed.classify import AMBIGUOUS_CITIES, classify  # noqa: E402


class ClassifyTests(unittest.TestCase):
    def test_postal_code_wins(self):
        self.assertEqual(classify({"city": "Shenzhen", "postalZone": "518100"})["province"],
                         "Guangdong")
        self.assertEqual(classify({"city": "Beijing", "postalZone": "100020"})["region"],
                         "North China")

    def test_ambiguous_cities_use_postal_code(self):
        self.assertEqual(classify({"city": "Suzhou", "postalZone": "215123"})["province"],
                         "Jiangsu")
        self.assertEqual(classify({"city": "Suzhou", "postalZone": "234000"})["province"],
                         "Anhui")
        self.assertEqual(classify({"city": "Taizhou", "postalZone": "225300"})["province"],
                         "Jiangsu")
        self.assertEqual(classify({"city": "Taizhou", "postalZone": "318000"})["province"],
                         "Zhejiang")
        self.assertEqual(classify({"city": "Fuzhou", "postalZone": "350000"})["province"],
                         "Fujian")
        self.assertEqual(classify({"city": "Fuzhou", "postalZone": "344000"})["province"],
                         "Jiangxi")

    def test_ambiguous_city_without_postal_is_unknown(self):
        # v1.0 mapped Suzhou to Anhui and Fuzhou to Jiangxi here.
        for city in ("Suzhou", "Fuzhou", "Taizhou", "Yichun"):
            result = classify({"city": city, "postalZone": None, "name": "X"})
            self.assertEqual(result["province"], "Unknown", city)
            self.assertIn(city, {k.title() for k in AMBIGUOUS_CITIES})

    def test_foreign_postal_code_is_not_a_chinese_province(self):
        result = classify({"city": "Berlin", "postalZone": "10115"}, country="DE")
        self.assertEqual(result["region"], "Overseas")
        self.assertNotIn("Beijing", result["province"])

        # Even without an explicit country, a five-digit ZIP is not a CN code.
        result = classify({"city": "Berlin", "postalZone": "10115"})
        self.assertEqual(result["region"], "Overseas")

    def test_non_cn_country_never_gets_a_cn_region(self):
        result = classify({"city": "Shanghai", "postalZone": "200000"}, country="US")
        self.assertEqual(result["region"], "Overseas")

    def test_hong_kong_and_macau(self):
        self.assertEqual(classify({"city": "Hong Kong"}, country="HK")["region"],
                         "South China")
        self.assertEqual(classify({"city": "Macau"}, country="MO")["region"],
                         "South China")
        self.assertEqual(classify({"city": "Hong Kong"}, country="HK")["province"],
                         "Hong Kong")

    def test_province_from_text_still_works(self):
        result = classify({"city": "Ningbo, Zhejiang", "postalZone": None})
        self.assertEqual(result["province"], "Zhejiang")


if __name__ == "__main__":
    unittest.main()

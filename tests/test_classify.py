import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from eudamed.classify import classify

tests = [
    ("Shenzhen", "518100"), ("Wenzhou", "325000"), ("Nanning", "530105"),
    ("Suzhou", "215123"), ("Beijing", "100020"), ("Chengdu", "610041"),
    ("Wuhan", "430070"), ("Zhengzhou", "450000"), ("Xi'an", "710000"),
    ("Harbin", "150000"), ("Urumqi", "830000"), ("Lhasa", "850000"),
    ("Ningbo, Zhejiang", "315000"), ("Anhui", "239000"), ("Jining", "273100"),
]
for city, pc in tests:
    r = classify({"city": city, "postalZone": pc, "name": "X"})
    print("{:20} {} -> {:16} {:15} {}".format(
        city, pc, r["province"], r["region"], r["regionCn"]))

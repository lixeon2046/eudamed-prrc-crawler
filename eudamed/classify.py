"""Geographic classification of Chinese actors into standard regions.

Primary signal: the 2-digit prefix of the Chinese postal code (postalZone),
which deterministically maps to a province. Fallbacks: English province /
city keywords found in the cityName, address or company name.

Regions (national standard division of China):
  华北 North China   东北 Northeast   华东 East China   华中 Central China
  华南 South China   西南 Southwest  西北 Northwest
"""

PROVINCES = {
    "Beijing": "北京", "Tianjin": "天津", "Hebei": "河北", "Shanxi": "山西",
    "Inner Mongolia": "内蒙古", "Liaoning": "辽宁", "Jilin": "吉林",
    "Heilongjiang": "黑龙江", "Shanghai": "上海", "Jiangsu": "江苏",
    "Zhejiang": "浙江", "Anhui": "安徽", "Fujian": "福建", "Jiangxi": "江西",
    "Shandong": "山东", "Henan": "河南", "Hubei": "湖北", "Hunan": "湖南",
    "Guangdong": "广东", "Guangxi": "广西", "Hainan": "海南",
    "Chongqing": "重庆", "Sichuan": "四川", "Guizhou": "贵州", "Yunnan": "云南",
    "Tibet": "西藏", "Shaanxi": "陕西", "Gansu": "甘肃", "Qinghai": "青海",
    "Ningxia": "宁夏", "Xinjiang": "新疆", "Hong Kong": "香港", "Macau": "澳门",
    "Overseas": "境外",
}

REGION_OF_PROVINCE = {
    "Beijing": "North China", "Tianjin": "North China", "Hebei": "North China",
    "Shanxi": "North China", "Inner Mongolia": "North China",
    "Liaoning": "Northeast", "Jilin": "Northeast", "Heilongjiang": "Northeast",
    "Shanghai": "East China", "Jiangsu": "East China", "Zhejiang": "East China",
    "Anhui": "East China", "Fujian": "East China", "Jiangxi": "East China",
    "Shandong": "East China",
    "Henan": "Central China", "Hubei": "Central China", "Hunan": "Central China",
    "Guangdong": "South China", "Guangxi": "South China", "Hainan": "South China",
    "Hong Kong": "South China", "Macau": "South China",
    "Chongqing": "Southwest", "Sichuan": "Southwest", "Guizhou": "Southwest",
    "Yunnan": "Southwest", "Tibet": "Southwest",
    "Shaanxi": "Northwest", "Gansu": "Northwest", "Qinghai": "Northwest",
    "Ningxia": "Northwest", "Xinjiang": "Northwest",
    "Overseas": "Overseas",
}

REGION_CN = {
    "North China": "华北", "Northeast": "东北", "East China": "华东",
    "Central China": "华中", "South China": "华南", "Southwest": "西南",
    "Northwest": "西北", "Overseas": "境外?", "Unknown": "未知?",
}

REGION_ORDER = ["North China", "Northeast", "East China", "Central China",
                "South China", "Southwest", "Northwest", "Overseas", "Unknown"]

FOREIGN_RE = None


def _foreign_re():
    global FOREIGN_RE
    if FOREIGN_RE is None:
        import re
        words = [
            "usa", "u.s.", "u.s.a.", "united states", "america",
            "texas", "delaware", "california", "new york", "new jersey",
            "florida", "illinois", "massachusetts", "pennsylvania", "ohio",
            "michigan", "washington", "oregon", "arizona", "colorado",
            "germany", "france", "united kingdom", "great britain",
            "japan", "korea", "singapore", "australia", "canada", "italy",
            "spain", "netherlands", "switzerland", "sweden", "denmark",
            "vietnam", "thailand", "malaysia", "indonesia", "philippines",
            "india", "russia", "brazil", "mexico", "turkey", "poland",
        ]
        FOREIGN_RE = re.compile(r"\b(" + "|".join(re.escape(w) for w in words) + r")\b")
    return FOREIGN_RE

PROVINCE_ORDER = list(PROVINCES.keys())

POSTAL_PREFIX = {
    "10": "Beijing",
    "30": "Tianjin",
    "05": "Hebei", "06": "Hebei", "07": "Hebei",
    "03": "Shanxi", "04": "Shanxi",
    "01": "Inner Mongolia", "02": "Inner Mongolia",
    "11": "Liaoning", "12": "Liaoning",
    "13": "Jilin",
    "15": "Heilongjiang", "16": "Heilongjiang",
    "20": "Shanghai",
    "21": "Jiangsu", "22": "Jiangsu",
    "23": "Anhui", "24": "Anhui",
    "25": "Shandong", "26": "Shandong", "27": "Shandong",
    "31": "Zhejiang", "32": "Zhejiang",
    "33": "Jiangxi", "34": "Jiangxi",
    "35": "Fujian", "36": "Fujian",
    "40": "Chongqing",
    "41": "Hunan", "42": "Hunan",
    "43": "Hubei", "44": "Hubei",
    "45": "Henan", "46": "Henan", "47": "Henan",
    "51": "Guangdong", "52": "Guangdong",
    "53": "Guangxi", "54": "Guangxi",
    "55": "Guizhou", "56": "Guizhou",
    "57": "Hainan",
    "61": "Sichuan", "62": "Sichuan", "63": "Sichuan", "64": "Sichuan",
    "65": "Yunnan", "66": "Yunnan", "67": "Yunnan",
    "85": "Tibet", "86": "Tibet",
    "71": "Shaanxi", "72": "Shaanxi",
    "73": "Gansu", "74": "Gansu",
    "75": "Ningxia",
    "81": "Qinghai",
    "83": "Xinjiang", "84": "Xinjiang",
    "99": "Hong Kong",
}

POSTAL_FULL = {
    "999077": "Hong Kong",
    "999078": "Macau",
}

CITY_TO_PROVINCE = {
    "Guangzhou": "Guangdong", "Shenzhen": "Guangdong", "Zhuhai": "Guangdong",
    "Shantou": "Guangdong", "Foshan": "Guangdong", "Shaoguan": "Guangdong",
    "Zhanjiang": "Guangdong", "Zhaoqing": "Guangdong", "Jiangmen": "Guangdong",
    "Maoming": "Guangdong", "Huizhou": "Guangdong", "Meizhou": "Guangdong",
    "Shanwei": "Guangdong", "Heyuan": "Guangdong", "Yangjiang": "Guangdong",
    "Qingyuan": "Guangdong", "Dongguan": "Guangdong", "Zhongshan": "Guangdong",
    "Chaozhou": "Guangdong", "Jieyang": "Guangdong", "Yunfu": "Guangdong",
    "Nanning": "Guangxi", "Liuzhou": "Guangxi", "Guilin": "Guangxi",
    "Wuzhou": "Guangxi", "Beihai": "Guangxi", "Yulin": "Guangxi",
    "Haikou": "Hainan", "Sanya": "Hainan",
    "Nanjing": "Jiangsu", "Wuxi": "Jiangsu", "Xuzhou": "Jiangsu",
    "Changzhou": "Jiangsu", "Nantong": "Jiangsu",
    "Lianyungang": "Jiangsu", "Huai'an": "Jiangsu", "Huaian": "Jiangsu",
    "Yancheng": "Jiangsu", "Yangzhou": "Jiangsu", "Zhenjiang": "Jiangsu",
    "Suqian": "Jiangsu", "Kunshan": "Jiangsu",
    "Hangzhou": "Zhejiang", "Ningbo": "Zhejiang", "Wenzhou": "Zhejiang",
    "Jiaxing": "Zhejiang", "Huzhou": "Zhejiang", "Shaoxing": "Zhejiang",
    "Jinhua": "Zhejiang", "Quzhou": "Zhejiang", "Zhoushan": "Zhejiang",
    "Lishui": "Zhejiang", "Yiwu": "Zhejiang",
    "Cixi": "Zhejiang", "Yuyao": "Zhejiang",
    "Hefei": "Anhui", "Wuhu": "Anhui", "Bengbu": "Anhui", "Huainan": "Anhui",
    "Ma'anshan": "Anhui", "Maanshan": "Anhui", "Huaibei": "Anhui",
    "Tongling": "Anhui", "Anqing": "Anhui", "Huangshan": "Anhui",
    "Chuzhou": "Anhui", "Fuyang": "Anhui",
    "Lu'an": "Anhui", "Bozhou": "Anhui", "Chizhou": "Anhui", "Xuancheng": "Anhui",
    "Xiamen": "Fujian", "Putian": "Fujian",
    "Sanming": "Fujian", "Quanzhou": "Fujian", "Zhangzhou": "Fujian",
    "Nanping": "Fujian", "Longyan": "Fujian", "Ningde": "Fujian",
    "Nanchang": "Jiangxi", "Jingdezhen": "Jiangxi", "Pingxiang": "Jiangxi",
    "Jiujiang": "Jiangxi", "Xinyu": "Jiangxi", "Yingtan": "Jiangxi",
    "Ganzhou": "Jiangxi", "Ji'an": "Jiangxi",
    "Shangrao": "Jiangxi",
    "Jinan": "Shandong", "Qingdao": "Shandong", "Zibo": "Shandong",
    "Zaozhuang": "Shandong", "Dongying": "Shandong", "Yantai": "Shandong",
    "Weifang": "Shandong", "Jining": "Shandong", "Tai'an": "Shandong",
    "Taian": "Shandong", "Weihai": "Shandong", "Rizhao": "Shandong",
    "Linyi": "Shandong", "Dezhou": "Shandong", "Liaocheng": "Shandong",
    "Binzhou": "Shandong", "Heze": "Shandong", "Laiwu": "Shandong",
    "Zhengzhou": "Henan", "Kaifeng": "Henan", "Luoyang": "Henan",
    "Pingdingshan": "Henan", "Anyang": "Henan", "Hebi": "Henan",
    "Xinxiang": "Henan", "Jiaozuo": "Henan", "Puyang": "Henan",
    "Xuchang": "Henan", "Luohe": "Henan", "Sanmenxia": "Henan",
    "Nanyang": "Henan", "Shangqiu": "Henan", "Xinyang": "Henan",
    "Zhoukou": "Henan", "Zhumadian": "Henan", "Changyuan": "Henan",
    "Wuhan": "Hubei", "Huangshi": "Hubei", "Shiyan": "Hubei",
    "Yichang": "Hubei", "Xiangyang": "Hubei", "Ezhou": "Hubei",
    "Jingmen": "Hubei", "Xiaogan": "Hubei", "Jingzhou": "Hubei",
    "Huanggang": "Hubei", "Xianning": "Hubei", "Suizhou": "Hubei",
    "Changsha": "Hunan", "Zhuzhou": "Hunan", "Xiangtan": "Hunan",
    "Hengyang": "Hunan", "Shaoyang": "Hunan", "Yueyang": "Hunan",
    "Changde": "Hunan", "Zhangjiajie": "Hunan", "Yiyang": "Hunan",
    "Chenzhou": "Hunan", "Yongzhou": "Hunan", "Huaihua": "Hunan",
    "Loudi": "Hunan",
    "Chengdu": "Sichuan", "Zigong": "Sichuan", "Panzhihua": "Sichuan",
    "Luzhou": "Sichuan", "Deyang": "Sichuan", "Mianyang": "Sichuan",
    "Guangyuan": "Sichuan", "Suining": "Sichuan", "Neijiang": "Sichuan",
    "Leshan": "Sichuan", "Nanchong": "Sichuan", "Meishan": "Sichuan",
    "Yibin": "Sichuan", "Guang'an": "Sichuan", "Dazhou": "Sichuan",
    "Ya'an": "Sichuan", "Bazhong": "Sichuan", "Ziyang": "Sichuan",
    "Guiyang": "Guizhou", "Liupanshui": "Guizhou", "Zunyi": "Guizhou",
    "Kunming": "Yunnan", "Qujing": "Yunnan", "Yuxi": "Yunnan", "Dali": "Yunnan",
    "Lhasa": "Tibet", "Xian": "Shaanxi", "Xi'an": "Shaanxi",
    "Baoji": "Shaanxi", "Xianyang": "Shaanxi", "Weinan": "Shaanxi",
    "Lanzhou": "Gansu", "Tianshui": "Gansu", "Xining": "Qinghai",
    "Yinchuan": "Ningxia", "Urumqi": "Xinjiang", "Wulumuqi": "Xinjiang",
    "Shijiazhuang": "Hebei", "Tangshan": "Hebei", "Qinhuangdao": "Hebei",
    "Handan": "Hebei", "Xingtai": "Hebei", "Baoding": "Hebei",
    "Zhangjiakou": "Hebei", "Chengde": "Hebei", "Cangzhou": "Hebei",
    "Langfang": "Hebei", "Hengshui": "Hebei",
    "Taiyuan": "Shanxi", "Datong": "Shanxi", "Yangquan": "Shanxi",
    "Changzhi": "Shanxi", "Jincheng": "Shanxi", "Linfen": "Shanxi",
    "Hohhot": "Inner Mongolia", "Baotou": "Inner Mongolia",
    "Shenyang": "Liaoning", "Dalian": "Liaoning", "Anshan": "Liaoning",
    "Dandong": "Liaoning", "Jinzhou": "Liaoning", "Changchun": "Jilin",
    "Harbin": "Heilongjiang", "Daqing": "Heilongjiang",
    "Mudanjiang": "Heilongjiang",
}

# Prefecture-level cities whose name exists in more than one province.
# Postal code is the only safe discriminator; without it the classifier
# reports Unknown instead of silently guessing (v1.0 mapped Suzhou to Anhui
# and Fuzhou to Jiangxi because the later dict key won).
AMBIGUOUS_CITIES = {
    "suzhou": ("Jiangsu", "Anhui"),
    "taizhou": ("Jiangsu", "Zhejiang"),
    "fuzhou": ("Fujian", "Jiangxi"),
    "yichun": ("Jiangxi", "Heilongjiang"),
}

CN_COUNTRY_CODES = {"CN", "HK", "MO"}

KEYWORD_PROVINCE = {
    "beijing": "Beijing", "tianjin": "Tianjin", "shanghai": "Shanghai",
    "chongqing": "Chongqing", "guangdong": "Guangdong", "guangxi": "Guangxi",
    "hainan": "Hainan", "jiangsu": "Jiangsu", "zhejiang": "Zhejiang",
    "anhui": "Anhui", "fujian": "Fujian", "jiangxi": "Jiangxi",
    "shandong": "Shandong", "henan": "Henan", "hubei": "Hubei",
    "hunan": "Hunan", "sichuan": "Sichuan", "guizhou": "Guizhou",
    "yunnan": "Yunnan", "tibet": "Tibet", "xizang": "Tibet",
    "shaanxi": "Shaanxi", "gansu": "Gansu", "qinghai": "Qinghai",
    "ningxia": "Ningxia", "xinjiang": "Xinjiang", "hebei": "Hebei",
    "shanxi": "Shanxi", "inner mongolia": "Inner Mongolia",
    "neimenggu": "Inner Mongolia", "liaoning": "Liaoning", "jilin": "Jilin",
    "heilongjiang": "Heilongjiang",
    "hong kong": "Hong Kong", "hongkong": "Hong Kong",
    "kowloon": "Hong Kong", "new territories": "Hong Kong",
    "macau": "Macau", "macao": "Macau",
    "shan dong": "Shandong", "guang dong": "Guangdong", "guang xi": "Guangxi",
    "hu nan": "Hunan", "hu bei": "Hubei", "he nan": "Henan", "he bei": "Hebei",
    "zhe jiang": "Zhejiang", "jiang su": "Jiangsu", "jiang xi": "Jiangxi",
    "si chuan": "Sichuan", "hei long jiang": "Heilongjiang",
    "nei meng gu": "Inner Mongolia", "xin jiang": "Xinjiang", "ning xia": "Ningxia",
}


def province_from_postal(postal):
    """Chinese postal codes are exactly six digits (999077 = Hong Kong)."""
    if not postal:
        return None
    digits = "".join(ch for ch in str(postal) if ch.isdigit())
    if len(digits) != 6:
        return None
    if digits in POSTAL_FULL:
        return POSTAL_FULL[digits]
    return POSTAL_PREFIX.get(digits[:2])


def province_from_text(*texts):
    for text in texts:
        if not text:
            continue
        low = str(text).lower()
        for kw, prov in KEYWORD_PROVINCE.items():
            if kw in low:
                return prov
        for city, prov in CITY_TO_PROVINCE.items():
            if city.lower() in low:
                return prov
    return None


def city_from_name(city):
    if not city:
        return None
    c = str(city).split(",")[0].strip()
    for suffix in (" Province", " Province.", " Municipality", " Autonomous Region",
                   " province", " Shi", " City"):
        if c.endswith(suffix):
            c = c[: -len(suffix)].strip()
    return c or None


def foreign_hint(actor, allow_zip=True):
    text = " ".join(str(actor.get(k) or "") for k in ("city", "address", "name"))
    match = _foreign_re().search(text.lower())
    if match:
        return match.group(1).title()
    if allow_zip:
        digits = "".join(ch for ch in str(actor.get("postalZone") or "") if ch.isdigit())
        if len(digits) == 5:
            return "US-ZIP {}".format(digits)
    return None


def _overseas(label, city):
    label = label or "Overseas"
    return {
        "province": "{} (overseas)".format(label),
        "provinceCn": "{}?境外".format(label),
        "region": "Overseas",
        "regionCn": REGION_CN["Overseas"],
        "city": city or label,
    }


def classify(actor, country=None):
    """Return dict(province, provinceCn, region, regionCn, city) for one actor.

    ``country`` defaults to ``actor["country"]`` (ISO2).  Region classification
    is only meaningful for Chinese actors; anything else is reported as
    Overseas instead of being mapped through a Chinese postal prefix.
    """
    city = city_from_name(actor.get("city"))
    code = str(country if country is not None else actor.get("country") or "").strip().upper()

    if code and code not in CN_COUNTRY_CODES:
        return _overseas(foreign_hint(actor, allow_zip=False) or code, city)

    if code == "HK":
        province = "Hong Kong"
    elif code == "MO":
        province = "Macau"
    else:
        province = province_from_postal(actor.get("postalZone"))
        if not province:
            province = province_from_text(actor.get("city"), actor.get("address"),
                                          actor.get("name"))
        if not province and city:
            province = CITY_TO_PROVINCE.get(city)
        if not province:
            hint = foreign_hint(actor, allow_zip=(code != "CN"))
            if hint:
                return _overseas(hint, city)
            province = "Unknown"

    region = REGION_OF_PROVINCE.get(province, "Unknown")
    return {
        "province": province,
        "provinceCn": PROVINCES.get(province, "未知"),
        "region": region,
        "regionCn": REGION_CN.get(region, "未知"),
        "city": city,
    }

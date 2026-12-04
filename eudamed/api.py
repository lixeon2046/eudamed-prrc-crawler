"""EUDAMED public REST API endpoints and payload extractors.

Endpoints (reverse-engineered from the public Angular frontend bundle):
  SEARCH   GET {BASE}/eos
  DETAIL   GET {BASE}/actors/{uuid}/publicInformation
  ACTORTYPES GET {BASE}/referenceValues?typeCode=ACTOR_TYPE
  COUNTRIES  GET {BASE}/countries

Every call needs the query parameter ``languageIso2Code`` (added globally by
the frontend interceptor); without it the API answers HTTP 500.
"""
import time

from .client import get_json

BASE = "https://ec.europa.eu/tools/eudamed/api"
SEARCH_URL = BASE + "/eos"
DETAIL_URL = BASE + "/actors/{uuid}/publicInformation"
ACTOR_TYPES_URL = BASE + "/referenceValues"
COUNTRIES_URL = BASE + "/countries"

DEFAULT_ACTOR_TYPE = "refdata.actor-type.manufacturer"
DEFAULT_COUNTRY = "CN"
DEFAULT_LANG = "en"
DEFAULT_PAGE_SIZE = 100
# The public search endpoint silently caps a page at 300 rows but still
# reports totalPages based on the requested size.  Asking for more than 300
# would skip rows without any error, so the value is clamped here.
MAX_PAGE_SIZE = 300


def clamp_page_size(page_size):
    try:
        value = int(page_size)
    except (TypeError, ValueError):
        return DEFAULT_PAGE_SIZE
    return max(1, min(MAX_PAGE_SIZE, value))


def search_params(page, page_size=DEFAULT_PAGE_SIZE, actor_type=DEFAULT_ACTOR_TYPE,
                  country=DEFAULT_COUNTRY, lang=DEFAULT_LANG):
    page_size = clamp_page_size(page_size)
    params = [
        ("page", page),
        ("pageSize", page_size),
        ("size", page_size),
        ("rnd", int(time.time() * 1000)),
        ("sort", "srn,asc"),
        ("sort", "versionNumber,DESC"),
        ("languageIso2Code", lang),
    ]
    if actor_type:
        params.append(("actorTypeCode", actor_type))
    if country:
        params.append(("countryIso2Code", country))
    return params


def search_page(page, page_size=DEFAULT_PAGE_SIZE, actor_type=DEFAULT_ACTOR_TYPE,
                country=DEFAULT_COUNTRY, lang=DEFAULT_LANG):
    return get_json(SEARCH_URL, params=search_params(page, page_size, actor_type, country, lang))


def actor_detail(uuid, lang=DEFAULT_LANG):
    return get_json(DETAIL_URL.format(uuid=uuid), params=[("languageIso2Code", lang)])


def reference_actor_types(lang=DEFAULT_LANG):
    try:
        data = get_json(ACTOR_TYPES_URL, params=[("typeCode", "ACTOR_TYPE"),
                                                 ("sort", "displayOrder"),
                                                 ("languageIso2Code", lang)])
        out = []
        items = data if isinstance(data, list) else data.get("content") or data.get("items") or []
        for it in items:
            code = it.get("code")
            label = it.get("translationText") or it.get("name") or code
            if code:
                out.append((code, label))
        return out
    except Exception:
        return []


def reference_countries(lang=DEFAULT_LANG):
    try:
        data = get_json(COUNTRIES_URL, params=[("languageIso2Code", lang)])
        items = data if isinstance(data, list) else data.get("content") or data.get("items") or []
        out = []
        for it in items:
            iso = it.get("iso2Code") or it.get("code")
            name = it.get("name") or it.get("translationText") or iso
            if iso:
                out.append((iso, name))
        return out
    except Exception:
        return []


def row_to_actor(row):
    """Convert a search-result row to the slim actor record kept in the index."""
    uuid = row.get("uuid")
    if not uuid:
        return None
    return {
        "uuid": uuid,
        "srn": row.get("srn") or row.get("eudamedIdentifier"),
        "name": (row.get("names") or {}).get("textByDefaultLanguage") or row.get("name"),
        "country": row.get("countryIso2Code"),
        "countryName": row.get("countryName"),
        "actorType": (row.get("actorType") or {}).get("code"),
        "actorStatus": (row.get("actorStatus") or {}).get("code"),
        "city": row.get("cityName"),
        "postalZone": row.get("postalZone"),
        "address": row.get("geographicalAddress"),
        "versionNumber": row.get("versionNumber"),
        "latestVersion": row.get("latestVersion"),
    }


def extract_prrc(detail):
    """Person Responsible for Regulatory Compliance list from a detail payload."""
    persons = []
    view = (detail or {}).get("actorDataPublicView") or {}
    for p in view.get("regulatoryComplianceResponsibles") or []:
        first = (p.get("firstName") or "").strip()
        family = (p.get("familyName") or "").strip()
        full = " ".join(x for x in (first, family) if x)
        persons.append({
            "name": full or None,
            "firstName": first or None,
            "familyName": family or None,
            "telephone": p.get("telephone"),
            "email": p.get("electronicMail"),
            "position": p.get("position"),
        })
    return persons


def extract_company(detail):
    """Optional company-level fields from a detail payload."""
    view = (detail or {}).get("actorDataPublicView") or {}
    addr = view.get("actorAddress") or {}
    if isinstance(addr, dict):
        address = " ".join(str(x) for x in [
            addr.get("streetName"), addr.get("buildingNumber"),
            addr.get("complement"), addr.get("cityName"),
            addr.get("postalZone")] if x)
        city = addr.get("cityName")
        postal = addr.get("postalZone")
    else:
        address, city, postal = None, None, None
    trade = view.get("tradeRegister") or {}
    return {
        "email": view.get("electronicMail"),
        "telephone": view.get("telephone"),
        "website": view.get("website"),
        "address": address or view.get("geographicalAddress"),
        "city": city,
        "postalZone": postal,
        "eori": view.get("eori"),
        "vatNumber": view.get("europeanVatNumber"),
        "tradeRegisterNumber": trade.get("number") if isinstance(trade, dict) else trade,
    }

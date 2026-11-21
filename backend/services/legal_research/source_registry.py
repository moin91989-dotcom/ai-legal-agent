from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class LegalSource:
    name: str
    domain: str
    authority: str
    jurisdiction: str
    source_type: str


OFFICIAL_LEGAL_SOURCES = (
    LegalSource(
        name="Pakistan Code",
        domain="pakistancode.gov.pk",
        authority="Ministry of Law and Justice, Government of Pakistan",
        jurisdiction="Pakistan",
        source_type="federal_legislation",
    ),
)


def identify_legal_source(url: str):
    if not isinstance(url, str) or not url.strip():
        return None

    try:
        parsed = urlparse(url.strip())

        if parsed.scheme.lower() != "https":
            return None

        hostname = (parsed.hostname or "").lower().rstrip(".")

        if not hostname:
            return None

        for source in OFFICIAL_LEGAL_SOURCES:
            if (
                hostname == source.domain
                or hostname.endswith("." + source.domain)
            ):
                return source

    except ValueError:
        return None

    return None

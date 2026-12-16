from datetime import date
from unittest.mock import Mock

import pytest

from services.legal_research.fcc_judgments import (
    FCCJudgmentError,
    _is_official_fcc_url,
    _parse_fcc_date,
    _parse_fcc_item,
    fetch_fcc_judgment_records,
    calculate_fcc_content_hash,
)


def make_item(key="case-1", file_id="a" * 64, kind="judgement"):
    return {
        "kind": kind,
        "key": key,
        "body": {
            "title": "Test FCC Case",
            "file": file_id,
            "authors": ["Justice Test"],
            "issuedAt": "2026-11-20",
            "approvedForReporting": True,
        },
    }


def test_accepts_official_fcc_file_url():
    url = "https://fccp.gov.pk/api/public/site/files/" + "a" * 64
    assert _is_official_fcc_url(url, pdf=True)


@pytest.mark.parametrize("url", [
    "http://fccp.gov.pk/api/public/site/files/" + "a" * 64,
    "https://evil.example/api/public/site/files/" + "a" * 64,
    "https://fccp.gov.pk.evil.example/api/public/site/files/" + "a" * 64,
    "https://fccp.gov.pk/api/public/site/files/not-a-hash",
    "https://user@fccp.gov.pk/api/public/site/files/" + "a" * 64,
])
def test_rejects_unsafe_fcc_file_urls(url):
    assert not _is_official_fcc_url(url, pdf=True)


def test_parses_valid_fcc_item():
    record = _parse_fcc_item(make_item())

    assert record is not None
    assert record.key == "case-1"
    assert record.title == "Test FCC Case"
    assert record.judges == "Justice Test"
    assert record.decision_date == date(2026, 11, 20)
    assert record.document_type == "judgement"
    assert record.approved_for_reporting is True


def test_rejects_invalid_file_hash():
    assert _parse_fcc_item(
        make_item(file_id="invalid")
    ) is None


def test_rejects_missing_title():
    item = make_item()
    item["body"]["title"] = ""
    assert _parse_fcc_item(item) is None


def test_parses_fcc_date():
    assert _parse_fcc_date("2026-11-20") == date(2026, 11, 20)
    assert _parse_fcc_date(None) is None
    assert _parse_fcc_date("invalid") is None


def test_calculates_sha256():
    import hashlib
    content = b"FCC test document"
    assert calculate_fcc_content_hash(content) == hashlib.sha256(content).hexdigest()


def test_fetches_all_cursor_pages_without_duplicates():
    first = Mock()
    first.url = "https://fccp.gov.pk/api/public/site/publications/judgement,order?size=200"
    first.json.return_value = {
        "items": [make_item("case-1")],
        "next": "cursor-2",
    }
    first.raise_for_status.return_value = None

    second = Mock()
    second.url = "https://fccp.gov.pk/api/public/site/publications/judgement,order?size=200&cursor=cursor-2"
    second.json.return_value = {
        "items": [
            make_item("case-1"),
            make_item("case-2", kind="order"),
        ],
        "next": None,
    }
    second.raise_for_status.return_value = None

    client = Mock()
    client.get.side_effect = [first, second]

    records = fetch_fcc_judgment_records(client=client)

    assert len(records) == 2
    assert [record.key for record in records] == ["case-1", "case-2"]
    assert client.get.call_count == 2


def test_rejects_repeated_cursor():
    response = Mock()
    response.url = "https://fccp.gov.pk/api/public/site/publications/judgement,order"
    response.json.return_value = {
        "items": [make_item()],
        "next": "same-cursor",
    }
    response.raise_for_status.return_value = None

    client = Mock()
    client.get.return_value = response

    with pytest.raises(FCCJudgmentError, match="repeated"):
        fetch_fcc_judgment_records(client=client)


def test_rejects_unsupported_publication_kind():
    with pytest.raises(FCCJudgmentError, match="Unsupported"):
        fetch_fcc_judgment_records(kinds="unknown")


def test_empty_listing_is_valid():
    response = Mock()
    response.url = "https://fccp.gov.pk/api/public/site/publications/judgement,order"
    response.json.return_value = {"items": [], "next": None}
    response.raise_for_status.return_value = None

    client = Mock()
    client.get.return_value = response

    assert fetch_fcc_judgment_records(client=client) == []


def test_save_fcc_records():
    from services.legal_research.fcc_judgments import (
        save_fcc_judgment_records,
    )

    class FakeQuery:
        def __init__(self, existing=None):
            self.existing = existing

        def filter(self, *conditions):
            return self

        def first(self):
            return self.existing

    class FakeSession:
        def __init__(self, existing=None):
            self.added = []
            self.committed = False
            self.rolled_back = False
            self.closed = False
            self.existing = existing

        def query(self, model):
            return FakeQuery(self.existing)

        def add(self, item):
            self.added.append(item)

        def commit(self):
            self.committed = True

        def rollback(self):
            self.rolled_back = True

        def close(self):
            self.closed = True

    fake_session = FakeSession()
    record = _parse_fcc_item(make_item())

    result = save_fcc_judgment_records(
        [record],
        session_factory=lambda: fake_session,
    )

    assert result["inserted"] == 1
    assert result["skipped"] == 0
    assert result["total_processed"] == 1
    assert len(fake_session.added) == 1
    assert fake_session.added[0].court == record.court
    assert fake_session.added[0].title == record.title
    assert fake_session.added[0].source_url == record.source_url
    assert fake_session.added[0].content_hash == "a" * 64
    assert fake_session.added[0].retrieval_status == "pending"
    assert fake_session.added[0].verification_status == "unverified"
    assert fake_session.committed
    assert not fake_session.rolled_back
    assert fake_session.closed





def test_save_fcc_skips_existing_content_hash():
    from types import SimpleNamespace
    from services.legal_research.fcc_judgments import (
        save_fcc_judgment_records,
    )

    existing_record = SimpleNamespace(content_hash="a" * 64)
    fake_session = None

    class FakeQuery:
        def filter(self, *conditions):
            return self

        def first(self):
            return existing_record

    class FakeSession:
        def __init__(self):
            self.added = []
            self.committed = False
            self.closed = False

        def query(self, model):
            return FakeQuery()

        def add(self, item):
            self.added.append(item)

        def commit(self):
            self.committed = True

        def rollback(self):
            pass

        def close(self):
            self.closed = True

    fake_session = FakeSession()
    record = _parse_fcc_item(make_item())

    result = save_fcc_judgment_records(
        [record],
        session_factory=lambda: fake_session,
    )

    assert result["inserted"] == 0
    assert result["skipped"] == 1
    assert fake_session.added == []
    assert fake_session.committed
    assert fake_session.closed

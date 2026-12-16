from datetime import date

from services.legal_research.judgment_retrieval import (
    calculate_relevance,
    search_local_judgments,
)


class FakeJudgment:
    def __init__(
        self,
        judgment_id,
        title,
        citation=None,
        court="Supreme Court of Pakistan",
        judgment_text=None,
        decision_date=None,
    ):
        self.id = judgment_id
        self.title = title
        self.citation = citation
        self.court = court
        self.judgment_text = judgment_text
        self.decision_date = decision_date
        self.source_url = None
        self.source_name = "Test source"
        self.verification_status = "unverified"


def test_relevance_score_rewards_title_match():
    judgment = FakeJudgment(
        1,
        "Right to fair trial under Article 10A",
        judgment_text="Constitutional due process",
    )

    score = calculate_relevance(
        "right fair trial",
        judgment,
    )

    assert score > 0


def test_relevance_score_is_zero_for_empty_query():
    judgment = FakeJudgment(1, "Constitutional Case")

    assert calculate_relevance("", judgment) == 0


def test_search_returns_ranked_results():
    class FakeQuery:
        def filter(self, *args):
            return self

        def order_by(self, *args):
            return self

        def limit(self, amount):
            self.amount = amount
            return self

        def all(self):
            return [
                FakeJudgment(
                    1,
                    "General Constitutional Matter",
                ),
                FakeJudgment(
                    2,
                    "Right to Fair Trial Article 10A",
                    judgment_text="Right to fair trial",
                    decision_date=date(2025, 1, 1),
                ),
            ]

    class FakeDB:
        def query(self, model):
            return FakeQuery()

    results = search_local_judgments(
        FakeDB(),
        "right fair trial",
    )

    assert len(results) == 2
    assert results[0]["judgment_id"] == 2
    assert results[0]["relevance_score"] > results[1]["relevance_score"]
    assert results[0]["has_full_text"] is True
    assert results[0]["provider"] == "local_judgments"


def test_search_rejects_empty_query():
    class FakeDB:
        def query(self, model):
            raise AssertionError("Database should not be queried")

    assert search_local_judgments(FakeDB(), "   ") == []


def test_search_caps_result_limit():
    class FakeQuery:
        def filter(self, *args):
            return self

        def order_by(self, *args):
            return self

        def limit(self, amount):
            self.amount = amount
            return self

        def all(self):
            return []

    class FakeDB:
        def __init__(self):
            self.query_object = FakeQuery()

        def query(self, model):
            return self.query_object

    db = FakeDB()

    search_local_judgments(
        db,
        "constitutional rights",
        limit=500,
    )

    assert db.query_object.amount == 50

def test_external_search_normalizes_mcp_results(monkeypatch):
    from services.legal_research import judgment_retrieval as retrieval

    def fake_search(query, limit, sort):
        return {
            "total": 1,
            "items": [
                {
                    "id": 123,
                    "title": "Right to Fair Trial",
                    "citation": "PLD 2025 SC 100",
                    "court": "Supreme Court",
                    "year": 2025,
                    "url": "https://example.com/case/123",
                    "snippet": "The right to fair trial under Article 10A.",
                }
            ],
        }

    monkeypatch.setattr(retrieval, "search_cases", fake_search)

    results = retrieval.search_external_judgments(
        "right fair trial",
        limit=5,
    )

    assert len(results) == 1
    assert results[0]["external_case_id"] == 123
    assert results[0]["provider"] == "pakistan_case_law_mcp"
    assert results[0]["is_external_reference"] is True
    assert results[0]["relevance_score"] > 0


def test_external_search_forwards_optional_judge_filter(monkeypatch):
    from services.legal_research import judgment_retrieval as retrieval

    captured = {}

    def fake_search(**kwargs):
        captured.update(kwargs)
        return {"items": []}

    monkeypatch.setattr(retrieval, "search_cases", fake_search)

    retrieval.search_external_judgments(
        "constitutional rights",
        judge="  Justice Example  ",
    )

    assert captured["judge"] == "Justice Example"
    assert captured["query"] == "constitutional rights"

def test_external_search_uses_result_as_snippet_fallback(monkeypatch):
    from services.legal_research import judgment_retrieval as retrieval

    monkeypatch.setattr(
        retrieval,
        "search_cases",
        lambda **kwargs: {
            "items": [
                {
                    "id": 10,
                    "title": "Constitutional Case",
                    "result": "Constitutional interpretation",
                }
            ]
        },
    )

    results = retrieval.search_external_judgments(
        "constitutional interpretation"
    )

    assert len(results) == 1
    assert results[0]["snippet"] == "Constitutional interpretation"


def test_external_search_skips_invalid_items(monkeypatch):
    from services.legal_research import judgment_retrieval as retrieval

    monkeypatch.setattr(
        retrieval,
        "search_cases",
        lambda **kwargs: {
            "items": [
                None,
                {"id": 1},
                {"title": "   "},
            ]
        },
    )

    assert retrieval.search_external_judgments(
        "constitutional rights"
    ) == []


def test_external_search_rejects_empty_query(monkeypatch):
    from services.legal_research import judgment_retrieval as retrieval

    def fail_if_called(**kwargs):
        raise AssertionError("MCP must not be called")

    monkeypatch.setattr(retrieval, "search_cases", fail_if_called)

    assert retrieval.search_external_judgments("   ") == []

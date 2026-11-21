
from database import Base

import models.legal_issue
import models.judgment
import models.legal_authority
import models.judgment_analysis
import models.precedent
import models.research_run
import models.research_source
import models.research_query


PHASE2_TABLES = {
    "legal_issues",
    "judgments",
    "legal_authorities",
    "judgment_analyses",
    "precedents",
    "legal_research_runs",
    "research_sources",
    "research_queries",
}


def test_all_phase2_tables_are_registered():
    registered_tables = set(Base.metadata.tables.keys())

    assert PHASE2_TABLES.issubset(registered_tables)


def test_phase2_tables_have_primary_keys():
    for table_name in PHASE2_TABLES:
        table = Base.metadata.tables[table_name]

        assert len(table.primary_key.columns) > 0


def test_research_run_has_required_columns():
    table = Base.metadata.tables["legal_research_runs"]

    required_columns = {
        "id",
        "case_id",
        "user_id",
        "status",
        "progress",
        "current_stage",
        "research_config",
        "created_at",
        "updated_at",
    }

    assert required_columns.issubset(set(table.columns.keys()))


def test_legal_issue_has_case_relationship():
    table = Base.metadata.tables["legal_issues"]

    assert "case_id" in table.columns
    assert len(table.columns["case_id"].foreign_keys) > 0


def test_judgment_analysis_has_judgment_relationship():
    table = Base.metadata.tables["judgment_analyses"]

    assert "judgment_id" in table.columns
    assert len(table.columns["judgment_id"].foreign_keys) > 0


def test_precedent_has_required_relationships():
    table = Base.metadata.tables["precedents"]

    for column_name in ["case_id", "legal_issue_id", "judgment_id"]:
        assert column_name in table.columns
        assert len(table.columns[column_name].foreign_keys) > 0


def test_research_source_has_research_run_relationship():
    table = Base.metadata.tables["research_sources"]

    assert "research_run_id" in table.columns
    assert len(table.columns["research_run_id"].foreign_keys) > 0


def test_research_query_has_research_run_relationship():
    table = Base.metadata.tables["research_queries"]

    assert "research_run_id" in table.columns
    assert len(table.columns["research_run_id"].foreign_keys) > 0

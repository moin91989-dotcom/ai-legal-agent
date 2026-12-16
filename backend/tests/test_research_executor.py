



import json







from tests.conftest import TestSessionLocal



from models.user import User



from models.case import Case



from models.legal_issue import LegalIssue



from models.research_run import ResearchRun



from models.research_query import ResearchQuery



from models.research_source import ResearchSource



from models.legal_authority import LegalAuthority



from models.judgment import Judgment



from models.judgment_analysis import JudgmentAnalysis







from services.legal_research import research_executor











def _create_research_records(email="executor_test@example.com"):



    db = TestSessionLocal()







    user = User(



        name="Executor Test User",



        email=email,



        password_hash="test-hash",



    )



    db.add(user)



    db.commit()



    db.refresh(user)







    case = Case(



        user_id=user.id,



        case_name="Executor Test Case",



        description="A constitutional petition under the Constitution of Pakistan.",



    )



    db.add(case)



    db.commit()



    db.refresh(case)







    issue = LegalIssue(



        case_id=case.id,



        title="Fundamental rights",



        issue_question="Whether the right to fair trial was violated under Article 10A?",



        description="Constitutional rights issue.",



        priority=2,



        confidence=0.9,



        status="proposed",



    )



    db.add(issue)



    db.commit()



    db.refresh(issue)







    run = ResearchRun(



        case_id=case.id,



        user_id=user.id,



        status="queued",



        progress=0,



        current_stage="queued",



        research_config=json.dumps({"jurisdiction": "Pakistan"}),



    )



    db.add(run)



    db.commit()



    db.refresh(run)







    ids = {



        "user_id": user.id,



        "case_id": case.id,



        "issue_id": issue.id,



        "run_id": run.id,



    }







    db.close()



    return ids











def test_executor_completes_and_saves_research(monkeypatch):



    ids = _create_research_records()







    research_executor.BACKGROUND_SESSION_FACTORY = TestSessionLocal







    monkeypatch.setattr(



        research_executor,



        "build_judgment_search_queries",



        lambda issues: [],



    )







    monkeypatch.setattr(



        research_executor,



        "search_pakistan_code",



        lambda *args, **kwargs: [



            {



                "title": "Constitution of Pakistan",



                "description": "Article 10A provides right to fair trial.",



                "source_url": "https://www.pakistancode.gov.pk/english/test-constitution",



                "source_name": "Pakistan Code",



            }



        ],



    )







    monkeypatch.setattr(



        research_executor,



        "fetch_legislation_pdf_url",



        lambda url: "https://www.pakistancode.gov.pk/pdffiles/test.pdf",



    )







    monkeypatch.setattr(



        research_executor,



        "download_legal_pdf",



        lambda url: b"fake-pdf-content",



    )







    monkeypatch.setattr(



        research_executor,



        "extract_pdf_pages",



        lambda content: [



            {"page": 1, "text": "THE CONSTITUTION OF THE ISLAMIC REPUBLIC OF PAKISTAN"}



        ],



    )







    monkeypatch.setattr(



        research_executor,



        "extract_provision_from_pdf",



        lambda content, provision_type, provision_number, subsection=None: {



            "provision_type": provision_type,



            "provision_number": provision_number,



            "provision_text": "Right to fair trial and due process.",



            "raw_provision_text": "Right to fair trial and due process.",



            "start_page": 1,



            "end_page": 1,



            "verification_status": "unverified",



        },



    )







    research_executor.execute_legal_research(ids["run_id"])













    db = TestSessionLocal()







    try:



        run = db.query(ResearchRun).filter_by(id=ids["run_id"]).first()



        issue = db.query(LegalIssue).filter_by(id=ids["issue_id"]).first()







        queries = (



            db.query(ResearchQuery)



            .filter_by(research_run_id=ids["run_id"])



            .all()



        )







        authorities = (



            db.query(LegalAuthority)



            .filter_by(case_id=ids["case_id"])



            .all()



        )







        assert run.status == "completed"



        assert run.progress == 100



        assert run.current_stage == "completed"







        assert len(queries) == 1



        assert queries[0].provider == "pakistan_code"



        assert queries[0].query_type == "legislation"



        assert queries[0].query_text == "Constitution of Pakistan"



        assert queries[0].legal_issue_id is None



        assert queries[0].results_count == 1







        assert len(authorities) == 1



        assert authorities[0].law_name == "Constitution of Pakistan"



        assert authorities[0].provision_type == "article"



        assert authorities[0].provision_number == "10A"



        assert authorities[0].source_url == (



            "https://www.pakistancode.gov.pk/pdffiles/test.pdf"



        )



        assert authorities[0].verification_status == "unverified"



        assert authorities[0].provision_text == (



            "Right to fair trial and due process."



        )







        assert issue.status == "proposed"







        config = json.loads(run.research_config)



        assert config["generated_queries"] == 1



        assert config["saved_authorities"] == 1



        assert config["research_outcome"] == "completed_with_authorities"







    finally:



        db.close()











def test_executor_fails_when_no_legal_issues_exist():



    db = TestSessionLocal()







    user = User(



        name="No Issue Test User",



        email="no_issue_test@example.com",



        password_hash="test-hash",



    )



    db.add(user)



    db.commit()



    db.refresh(user)







    case = Case(



        user_id=user.id,



        case_name="Case Without Issues",



    )



    db.add(case)



    db.commit()



    db.refresh(case)







    run = ResearchRun(



        case_id=case.id,



        user_id=user.id,



        status="queued",



    )



    db.add(run)



    db.commit()



    db.refresh(run)







    run_id = run.id



    db.close()







    research_executor.execute_legal_research(run_id)







    db = TestSessionLocal()







    try:



        run = db.query(ResearchRun).filter_by(id=run_id).first()







        assert run.status == "failed"



        assert run.current_stage == "failed"



        assert "No legal issues found" in run.error_message







    finally:



        db.close()











def test_executor_saves_local_judgment_analysis(monkeypatch):



    ids = _create_research_records(



        email="executor_judgment_test@example.com"



    )



    research_executor.BACKGROUND_SESSION_FACTORY = TestSessionLocal







    db = TestSessionLocal()



    try:



        run = (



            db.query(ResearchRun)



            .filter_by(id=ids["run_id"])



            .first()



        )



        run.research_config = json.dumps({



            "judge_name": "  Justice Example  "



        })







        judgment = Judgment(



            title="Fair Trial Constitutional Judgment",



            citation="2024 SCMR 100",



            court="Supreme Court of Pakistan",



            judgment_text=("The right to fair trial and due process "



                           "must be protected by courts. " * 20),



            verification_status="unverified",



        )



        db.add(judgment)



        db.commit()



        db.refresh(judgment)



        judgment_id = judgment.id



    finally:



        db.close()







    monkeypatch.setattr(



        research_executor,



        "build_judgment_search_queries",



        lambda issues: [



            {



                "issue_index": 0,



                "query_text": "fair trial constitutional judgment",



                "query_type": "judgment",



            },



            {



                "issue_index": 0,



                "query_text": "due process constitutional judgment",



                "query_type": "judgment",



            },



        ],



    )



    monkeypatch.setattr(



        research_executor,



        "search_pakistan_code",



        lambda *args, **kwargs: [],



    )



    monkeypatch.setattr(



        research_executor,



        "search_local_judgments",



        lambda db, query, limit=20: [{



            "judgment_id": judgment_id,



            "title": "Fair Trial Constitutional Judgment",



            "has_full_text": True,



            "relevance_score": 0.8,



            "provider": "local_judgments",



        }],



    )



    mcp_get_case_calls = []







    def fake_get_case(case_id, section="full"):



        mcp_get_case_calls.append((case_id, section))



        return {



            "id": case_id,



            "title": "External MCP Case",



            "citation": "2023 SCMR 456",



            "court": "Supreme Court of Pakistan",



            "judges": ["Test Judge"],



            "year": 2023,



            "case_no": "Civil Petition 100 of 2023",



            "date": "2023-01-15",



            "result": "Petition allowed",



            "url": "https://pakistancaselaw.com/case/187474",



            "author": "Test Author",



            "headnote": {"summary": "Test summary"},



            "body_chars_total": 500,



            "body_truncated": False,



            "body_text": "Full judgment text for integration testing. " * 15,



        }







    monkeypatch.setattr(



        "services.legal_research.external_judgment_retrieval.get_case",



        fake_get_case,



    )



    external_search_calls = []







    def fake_external_search(query, limit=10, judge=None):



        external_search_calls.append({



            "query": query,



            "limit": limit,



            "judge": judge,



        })



        return [{



            "external_case_id": 187474,



            "title": "External MCP Case",



            "citation": "2023 SCMR 456",



            "court": "Supreme Court of Pakistan",



            "year": 2023,



            "source_url": "https://example.com/judgments/external-123",



            "snippet": "Transient external case result",



            "provider": "pakistan_case_law_mcp",



            "is_external_reference": True,



        }]







    monkeypatch.setattr(



        research_executor,



        "search_external_judgments",



        fake_external_search,



    )



    monkeypatch.setattr(



        research_executor,



        "analyze_judgment",



        lambda **kwargs: {



            "summary": "Fair trial judgment summary.",



            "legal_issues": "Fair trial and due process.",



            "parties_arguments": "Arguments recorded in judgment.",



            "court_reasoning": "Court considered constitutional safeguards.",



            "holding": "Fair trial protections must be respected.",



            "legal_principles": "Due process is constitutionally protected.",



            "relevant_paragraphs": "Paragraph 12.",



        },



    )







    research_executor.execute_legal_research(ids["run_id"])



    assert external_search_calls

    assert all(

        call["judge"] == "Justice Example"

        for call in external_search_calls

    )

    assert all(

        call["limit"] == 10

        for call in external_search_calls

    )















    db = TestSessionLocal()



    try:



        run = db.query(ResearchRun).filter_by(id=ids["run_id"]).first()







        analyses = (



            db.query(JudgmentAnalysis)



            .filter_by(



                judgment_id=judgment_id,



                research_run_id=ids["run_id"],



                legal_issue_id=ids["issue_id"],



            )



            .all()



        )







        queries = (



            db.query(ResearchQuery)



            .filter_by(research_run_id=ids["run_id"])



            .all()



        )







        assert run.status == "completed"



        assert len(analyses) == 1



        assert analyses[0].summary == "Fair trial judgment summary."



        assert analyses[0].analysis_status == "completed"







        providers = {query.provider: query.results_count for query in queries}



        assert providers["pakistan_code"] == 0



        assert providers["local_judgments"] == 1



        assert providers["pakistan_case_law_mcp"] == 1







        external_saved = (



            db.query(Judgment)



            .filter_by(title="External MCP Case")



            .first()



        )



        assert external_saved is not None



        assert external_saved.citation == "2023 SCMR 456"



        assert external_saved.court == "Supreme Court of Pakistan"



        assert external_saved.judgment_text == (



            "Full judgment text for integration testing. " * 15



        ).strip()



        assert external_saved.retrieval_status == "downloaded"



        assert external_saved.verification_status == "unverified"



        assert external_saved.source_name == "Pakistan Case Law MCP"







        external_analysis = (



            db.query(JudgmentAnalysis)



            .filter_by(



                judgment_id=external_saved.id,



                research_run_id=ids["run_id"],



                legal_issue_id=ids["issue_id"],



            )



            .first()



        )



        assert external_analysis is not None



        assert external_analysis.summary == "Fair trial judgment summary."



        assert external_analysis.analysis_status == "completed"







        external_source = (



            db.query(ResearchSource)



            .filter_by(



                research_run_id=ids["run_id"],



                source_url="https://example.com/judgments/external-123",



            )



            .first()



        )



        assert external_source is not None



        assert external_source.source_name == "External MCP Case"



        assert external_source.source_type == "external_judgment"



        assert external_source.verification_status == "unverified"







        source_metadata = json.loads(external_source.verification_notes)



        assert source_metadata["citation"] == "2023 SCMR 456"



        assert source_metadata["court"] == "Supreme Court of Pakistan"



        assert source_metadata["year"] == 2023



        assert source_metadata["snippet"] == "Transient external case result"







        config = json.loads(run.research_config)



        assert config["judgment_queries"] == 2



        assert config["local_judgment_results"] == 2



        assert config["external_judgment_results"] == 2



        assert mcp_get_case_calls == [(187474, "full")]



        assert config["external_full_text_retrieval_attempts"] == 1



        assert config["external_full_text_retrieved"] == 1



        assert config["external_full_text_retrieval_failures"] == 0



        assert config["saved_judgment_analyses"] == 2



        assert config["external_judgment_analyses"] == 1



        assert config["research_outcome"] == "no_authorities_found"







    finally:



        db.close()











def test_executor_saves_case_level_article_without_issue_link(monkeypatch):



    ids = _create_research_records(



        email="executor_case_level_test@example.com"



    )



    research_executor.BACKGROUND_SESSION_FACTORY = TestSessionLocal







    db = TestSessionLocal()



    try:



        case = db.query(Case).filter_by(id=ids["case_id"]).first()



        issue = db.query(LegalIssue).filter_by(id=ids["issue_id"]).first()







        case.description = (



            "A constitutional petition under the Constitution of Pakistan. "



            "The petitioner invokes Articles 4 and 10A."



        )



        issue.issue_question = (



            "Whether the petitioner received a fair hearing?"



        )



        db.commit()



    finally:



        db.close()







    monkeypatch.setattr(



        research_executor,



        "build_judgment_search_queries",



        lambda issues: [],



    )



    monkeypatch.setattr(



        research_executor,



        "search_pakistan_code",



        lambda *args, **kwargs: [{



            "title": "Constitution of Pakistan",



            "description": "Official Constitution PDF",



            "source_url": "https://www.pakistancode.gov.pk/english/test-constitution",



            "source_name": "Pakistan Code",



        }],



    )



    monkeypatch.setattr(



        research_executor,



        "fetch_legislation_pdf_url",



        lambda url: "https://www.pakistancode.gov.pk/pdffiles/test-case-level.pdf",



    )



    monkeypatch.setattr(



        research_executor,



        "download_legal_pdf",



        lambda url: b"fake-constitution-pdf",



    )



    monkeypatch.setattr(



        research_executor,



        "extract_pdf_pages",



        lambda content: [{



            "page": 1,



            "text": "THE CONSTITUTION OF THE ISLAMIC REPUBLIC OF PAKISTAN",



        }],



    )



    monkeypatch.setattr(



        research_executor,



        "extract_provision_from_pdf",



        lambda content, provision_type, provision_number, subsection=None: {



            "provision_type": provision_type,



            "provision_number": provision_number,



            "provision_text": "Constitutional provision test text.",



            "raw_provision_text": "Constitutional provision test text.",



            "start_page": 1,



            "end_page": 1,



            "verification_status": "unverified",



        },



    )







    research_executor.execute_legal_research(ids["run_id"])













    db = TestSessionLocal()



    try:



        authority = (



            db.query(LegalAuthority)



            .filter_by(



                case_id=ids["case_id"],



                provision_type="article",



                provision_number="10A",



            )



            .first()



        )







        assert authority is not None



        assert authority.law_name == "Constitution of Pakistan"



        assert authority.legal_issue_id is None



        assert authority.verification_status == "unverified"



        assert authority.provision_text == (



            "Constitutional provision test text."



        )



    finally:



        db.close()











def test_executor_continues_when_external_full_text_retrieval_fails(monkeypatch):



    ids = _create_research_records(



        email="executor_mcp_failure_test@example.com"



    )



    research_executor.BACKGROUND_SESSION_FACTORY = TestSessionLocal







    monkeypatch.setattr(



        research_executor,



        "build_judgment_search_queries",



        lambda issues: [



            {



                "issue_index": 0,



                "query_text": "fair trial constitutional judgment",



                "query_type": "judgment",



            },



            {



                "issue_index": 0,



                "query_text": "due process constitutional judgment",



                "query_type": "judgment",



            },



        ],



    )



    monkeypatch.setattr(



        research_executor,



        "search_pakistan_code",



        lambda *args, **kwargs: [],



    )



    monkeypatch.setattr(



        research_executor,



        "search_local_judgments",



        lambda db, query, limit=20: [],



    )



    monkeypatch.setattr(



        research_executor,



        "search_external_judgments",



        lambda query, limit=10: [{



            "external_case_id": 187475,



            "title": "External MCP Failure Case",



            "citation": "2023 SCMR 456",



            "court": "Supreme Court of Pakistan",



            "year": 2023,



            "source_url": "https://example.com/judgments/mcp-failure",



            "snippet": "External case reference",



            "provider": "pakistan_case_law_mcp",



            "is_external_reference": True,



        }],



    )







    mcp_get_case_calls = []







    def fail_full_text(case_id, section="full"):



        mcp_get_case_calls.append((case_id, section))



        raise RuntimeError("MCP full-text service unavailable")







    monkeypatch.setattr(



        "services.legal_research.external_judgment_retrieval.get_case",



        fail_full_text,



    )







    research_executor.execute_legal_research(ids["run_id"])













    db = TestSessionLocal()



    try:



        run = db.query(ResearchRun).filter_by(id=ids["run_id"]).first()







        config = json.loads(run.research_config)







        external_source = (



            db.query(ResearchSource)



            .filter_by(



                research_run_id=ids["run_id"],



                source_url="https://example.com/judgments/mcp-failure",



            )



            .first()



        )







        assert run.status == "completed", run.error_message



        assert config["external_judgment_results"] == 2



        assert mcp_get_case_calls == [(187475, "full")]



        assert config["external_full_text_retrieval_attempts"] == 1



        assert config["external_full_text_retrieved"] == 0



        assert config["external_full_text_retrieval_failures"] == 1



        warnings = config["retrieval_warnings"]



        assert any(



            "External full-text retrieval failed for 187475" in warning



            for warning in warnings



        )



        assert any(



            "MCP full-text service unavailable" in warning



            for warning in warnings



        )







        assert external_source is not None



        assert external_source.source_name == "External MCP Failure Case"







        failed_judgment = (



            db.query(Judgment)



            .filter_by(title="External MCP Failure Case")



            .first()



        )



        assert failed_judgment is None







    finally:



        db.close()











def test_external_judgment_is_analyzed_once_per_distinct_issue(monkeypatch):



    ids = _create_research_records(



        email="executor_external_multi_issue@example.com"



    )



    research_executor.BACKGROUND_SESSION_FACTORY = TestSessionLocal







    db = TestSessionLocal()



    try:



        second_issue = LegalIssue(



            case_id=ids["case_id"],



            title="Due process",



            issue_question="Whether due process protections were violated?",



            description="A separate constitutional issue.",



            priority=2,



            confidence=0.9,



            status="proposed",



        )



        db.add(second_issue)



        db.commit()



        db.refresh(second_issue)



        second_issue_id = second_issue.id



    finally:



        db.close()







    monkeypatch.setattr(



        research_executor,



        "build_judgment_search_queries",



        lambda issues: [



            {



                "issue_index": 0,



                "query_text": "fair trial",



                "query_type": "judgment",



            },



            {



                "issue_index": 1,



                "query_text": "due process",



                "query_type": "judgment",



            },



        ],



    )



    monkeypatch.setattr(



        research_executor,



        "search_pakistan_code",



        lambda *args, **kwargs: [],



    )



    monkeypatch.setattr(



        research_executor,



        "search_local_judgments",



        lambda *args, **kwargs: [],



    )







    mcp_calls = []







    def fake_get_case(case_id, section="full"):



        mcp_calls.append((case_id, section))



        return {



            "id": case_id,



            "title": "Shared External Constitutional Case",



            "citation": "2023 SCMR 789",



            "court": "Supreme Court of Pakistan",



            "judges": ["Test Judge"],



            "year": 2023,



            "case_no": "Civil Petition 200 of 2023",



            "date": "2023-02-15",



            "url": "https://pakistancaselaw.com/case/187475",



            "author": "Test Author",



            "headnote": {"summary": "Test summary"},



            "body_chars_total": 600,



            "body_truncated": False,



            "body_text": "Complete external judgment text for analysis. " * 15,



        }







    monkeypatch.setattr(



        "services.legal_research.external_judgment_retrieval.get_case",



        fake_get_case,



    )



    monkeypatch.setattr(



        research_executor,



        "search_external_judgments",



        lambda *args, **kwargs: [{



            "external_case_id": 187475,



            "title": "Shared External Constitutional Case",



            "citation": "2023 SCMR 789",



            "court": "Supreme Court of Pakistan",



            "year": 2023,



            "source_url": "https://example.com/judgments/shared-187475",



            "snippet": "Shared external case result",



            "provider": "pakistan_case_law_mcp",



            "is_external_reference": True,



        }],



    )







    analysis_calls = []







    def fake_analyze_judgment(**kwargs):



        analysis_calls.append(kwargs)



        return {



            "summary": "External judgment analysis.",



            "legal_issues": "Constitutional protections.",



            "parties_arguments": "Arguments recorded.",



            "court_reasoning": "Court reasoning recorded.",



            "holding": "Holding recorded.",



            "legal_principles": "Due process principles.",



            "relevant_paragraphs": "Paragraph 15.",



        }







    monkeypatch.setattr(



        research_executor,



        "analyze_judgment",



        fake_analyze_judgment,



    )







    research_executor.execute_legal_research(ids["run_id"])













    db = TestSessionLocal()



    try:



        external_judgment = (



            db.query(Judgment)



            .filter_by(title="Shared External Constitutional Case")



            .first()



        )



        assert external_judgment is not None







        analyses = (



            db.query(JudgmentAnalysis)



            .filter_by(



                judgment_id=external_judgment.id,



                research_run_id=ids["run_id"],



            )



            .all()



        )







        assert len(analyses) == 2



        assert {item.legal_issue_id for item in analyses} == {



            ids["issue_id"],



            second_issue_id,



        }



        assert all(



            item.analysis_status == "completed"



            for item in analyses



        )



        assert len(mcp_calls) == 1



        assert mcp_calls == [(187475, "full")]



        assert len(analysis_calls) == 2







        run = (



            db.query(ResearchRun)



            .filter_by(id=ids["run_id"])



            .first()



        )



        config = json.loads(run.research_config)







        assert run.status == "completed"



        assert config["external_full_text_retrieval_attempts"] == 1



        assert config["external_full_text_retrieved"] == 1



        assert config["external_judgment_analyses"] == 2



        assert config["saved_judgment_analyses"] == 2



    finally:



        db.close()











def test_executor_recovers_precedent_from_existing_local_analysis(monkeypatch):



    from models.precedent import Precedent



    from services.legal_research import precedent_persistence







    ids = _create_research_records(



        email="executor_precedent_recovery@example.com"



    )



    research_executor.BACKGROUND_SESSION_FACTORY = TestSessionLocal







    db = TestSessionLocal()



    try:



        run = (



            db.query(ResearchRun)



            .filter_by(id=ids["run_id"])



            .first()



        )







        judgment = Judgment(



            title="Existing Analysis Recovery Judgment",



            citation="2024 SCMR 999",



            court="Supreme Court of Pakistan",



            judgment_text=(



                "The constitutional right to fair trial and due process "



                "must be protected by courts. " * 20



            ),



            verification_status="unverified",



        )



        db.add(judgment)



        db.commit()



        db.refresh(judgment)



        judgment_id = judgment.id



    finally:



        db.close()







    monkeypatch.setattr(



        research_executor,



        "build_judgment_search_queries",



        lambda issues: [{



            "issue_index": 0,



            "query_text": "fair trial recovery test",



            "query_type": "judgment",



        }],



    )



    monkeypatch.setattr(



        research_executor,



        "search_pakistan_code",



        lambda *args, **kwargs: [],



    )



    monkeypatch.setattr(



        research_executor,



        "search_local_judgments",



        lambda db, query, limit=20: [{



            "judgment_id": judgment_id,



            "title": "Existing Analysis Recovery Judgment",



            "has_full_text": True,



            "relevance_score": 0.9,



            "provider": "local_judgments",



        }],



    )



    monkeypatch.setattr(



        research_executor,



        "search_external_judgments",



        lambda *args, **kwargs: [],



    )







    analysis_calls = []







    def fake_analyze_judgment(**kwargs):



        analysis_calls.append(kwargs)



        return {



            "summary": "The judgment considers constitutional fair trial protections.",



            "legal_issues": "Fair trial and due process.",



            "parties_arguments": "The parties presented their respective arguments.",



            "court_reasoning": "The court examined constitutional safeguards.",



            "holding": "Fair trial protections must be respected by courts.",



            "legal_principles": "Due process is constitutionally protected.",



            "relevant_paragraphs": "Paragraph 12.",



        }







    monkeypatch.setattr(



        research_executor,



        "analyze_judgment",



        fake_analyze_judgment,



    )



    monkeypatch.setattr(



        precedent_persistence,



        "classify_precedent",



        lambda **kwargs: {



            "classification": "supporting",



            "reasoning": (



                "The prior judgment supports the supplied fair trial issue "



                "through its stated constitutional holding."



            ),



            "fact_similarity": 75.0,



            "issue_similarity": 90.0,



            "confidence": 0.85,



        },



    )







    research_executor.execute_legal_research(ids["run_id"])













    db = TestSessionLocal()



    try:



        analysis = (



            db.query(JudgmentAnalysis)



            .filter_by(



                judgment_id=judgment_id,



                research_run_id=ids["run_id"],



                legal_issue_id=ids["issue_id"],



            )



            .first()



        )



        assert analysis is not None



        assert analysis.analysis_status == "completed"







        first_precedent = (



            db.query(Precedent)



            .filter_by(



                case_id=ids["case_id"],



                legal_issue_id=ids["issue_id"],



                judgment_id=judgment_id,



            )



            .first()



        )



        assert first_precedent is not None







        db.delete(first_precedent)



        db.commit()



    finally:



        db.close()







    assert len(analysis_calls) == 1







    research_executor.execute_legal_research(ids["run_id"])













    db = TestSessionLocal()



    try:



        recovered_precedent = (



            db.query(Precedent)



            .filter_by(



                case_id=ids["case_id"],



                legal_issue_id=ids["issue_id"],



                judgment_id=judgment_id,



            )



            .first()



        )



        analyses = (



            db.query(JudgmentAnalysis)



            .filter_by(



                judgment_id=judgment_id,



                research_run_id=ids["run_id"],



                legal_issue_id=ids["issue_id"],



            )



            .all()



        )



        run = (



            db.query(ResearchRun)



            .filter_by(id=ids["run_id"])



            .first()



        )







        assert recovered_precedent is not None



        assert recovered_precedent.classification == "supporting"



        assert recovered_precedent.lawyer_review_status == "pending"



        assert len(analyses) == 1



        assert len(analysis_calls) == 1



        assert run.status == "completed"



        assert json.loads(run.research_config)["saved_precedents"] == 1



    finally:



        db.close()











def test_executor_marks_run_failed_on_unexpected_exception(monkeypatch):



    ids = _create_research_records(



        email="executor_unexpected_failure@example.com"



    )



    research_executor.BACKGROUND_SESSION_FACTORY = TestSessionLocal







    def raise_unexpected_error(*args, **kwargs):



        raise RuntimeError("Unexpected legislation processing failure")







    monkeypatch.setattr(



        research_executor,



        "build_legislation_references",



        raise_unexpected_error,



    )







    research_executor.execute_legal_research(ids["run_id"])













    db = TestSessionLocal()



    try:



        run = (



            db.query(ResearchRun)



            .filter_by(id=ids["run_id"])



            .first()



        )







        assert run.status == "failed"



        assert run.current_stage == "failed"



        assert run.error_message == (



            "Unexpected legislation processing failure"



        )



        assert run.finished_at is not None



    finally:



        db.close()











def test_executor_returns_safely_when_research_run_does_not_exist():



    research_executor.BACKGROUND_SESSION_FACTORY = TestSessionLocal







    research_executor.execute_legal_research(999999999)











def test_existing_unverified_authority_is_refreshed():



    ids = _create_research_records(



        email="executor_authority_refresh@example.com"



    )



    db = TestSessionLocal()







    try:



        authority = LegalAuthority(



            case_id=ids["case_id"],



            legal_issue_id=ids["issue_id"],



            law_name="Income Tax Ordinance, 2001",



            provision_type="section",



            provision_number="122(9)",



            provision_title="Section 122 (subsection 9)",



            provision_text="Incorrect full-section text.",



            jurisdiction="Pakistan",



            source_url="https://www.pakistancode.gov.pk/test.pdf",



            source_name="Pakistan Code",



            verification_status="unverified",



        )



        db.add(authority)



        db.commit()



        db.refresh(authority)







        result = research_executor._refresh_existing_authority_if_unverified(



            db=db,



            authority=authority,



            provision_text="Correct subsection 9 text.",



            provision_title="Section 122 (subsection 9)",



        )







        db.refresh(authority)



        assert result is True



        assert authority.provision_text == "Correct subsection 9 text."







    finally:



        db.close()











def test_existing_reviewed_authority_is_not_overwritten():



    ids = _create_research_records(



        email="executor_authority_reviewed@example.com"



    )



    db = TestSessionLocal()







    try:



        authority = LegalAuthority(



            case_id=ids["case_id"],



            legal_issue_id=ids["issue_id"],



            law_name="Income Tax Ordinance, 2001",



            provision_type="section",



            provision_number="122(9)",



            provision_title="Lawyer-reviewed subsection 9",



            provision_text="Lawyer-reviewed legal text.",



            jurisdiction="Pakistan",



            source_url="https://www.pakistancode.gov.pk/test.pdf",



            source_name="Pakistan Code",



            verification_status="verified",



        )



        db.add(authority)



        db.commit()



        db.refresh(authority)







        result = research_executor._refresh_existing_authority_if_unverified(



            db=db,



            authority=authority,



            provision_text="New extracted text must not replace this.",



            provision_title="New extracted title",



        )







        db.refresh(authority)



        assert result is False



        assert authority.provision_text == "Lawyer-reviewed legal text."



        assert authority.provision_title == "Lawyer-reviewed subsection 9"



        assert authority.verification_status == "verified"







    finally:



        db.close()

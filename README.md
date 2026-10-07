# AI Legal Research & Case Preparation Agent

A web-based AI-assisted legal research and case preparation system designed to help lawyers organize case materials, understand case facts, research legal authorities, analyze judgments, and prepare structured case reports.

> **Disclaimer:** This system assists legal professionals and does not replace professional legal judgment or guarantee legal outcomes.

## Project Status

### Phase 1 — Case Understanding

Implemented features:

* User registration and login
* Case creation and management
* PDF and DOCX document upload
* Document text extraction
* PDF page tracking
* AI-generated case summary
* Party identification
* Key fact extraction
* Timeline/event extraction
* Claims and defences extraction
* Source document tracking
* Source snippets
* Page numbers where available
* AI extraction confidence
* Analysis run tracking

### Phase 2 — AI Legal Research

Planned features:

* Legal issue identification
* Constitution, laws, sections, rules and regulations research
* Legal authority research
* Pakistani Supreme Court and High Court judgment search
* Judgment analysis
* Supporting/adverse precedent classification
* Source-backed legal research reports
* Semantic legal search and RAG

### Phase 3 — Case Preparation & Advanced Intelligence

Planned features:

* Evidence mapping
* Issue → Law → Judgment → Fact → Evidence mapping
* Publicly available judge-related judgment research
* Case comparison
* Complete case-preparation report
* Advanced multi-agent workflow
* Report export/download

## Technology Stack

### Frontend

* Next.js
* React
* TypeScript
* Tailwind CSS

### Backend

* Python
* FastAPI
* SQLAlchemy
* Alembic

### AI

* Groq
* `openai/gpt-oss-20b`

### Database

* PostgreSQL

### Document Processing

* pypdf
* python-docx

### Testing

* pytest

## Project Structure

```text
ai-legal-agent/
│
├── backend/
│   ├── api/
│   ├── models/
│   ├── schemas/
│   ├── services/
│   ├── migrations/
│   ├── uploads/
│   ├── main.py
│   ├── database.py
│   ├── requirements.txt
│   └── .env.example
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── ...
│
├── .gitignore
└── README.md
```

## Requirements

Install the following before running the project:

* Python 3.12.x
* Node.js
* npm
* PostgreSQL
* Git
* Groq API key

## Clone the Repository

```powershell
git clone https://github.com/moin91989-dotcom/ai-legal-agent.git
cd ai-legal-agent
```

## Backend Setup

```powershell
cd backend
```

Create a virtual environment:

```powershell
python -m venv venv
```

Activate it on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

## PostgreSQL Setup

Create a PostgreSQL database named:

```text
ai_legal_agent
```

The database connection string follows this format:

```text
postgresql+psycopg://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/ai_legal_agent
```

## Environment Configuration

Inside the `backend` directory, create:

```text
.env
```

Use `.env.example` as a template:

```text
DATABASE_URL=postgresql+psycopg://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/ai_legal_agent
GROQ_API_KEY=your_groq_api_key_here
```

Never commit the real `.env` file or any API keys/passwords.

## Database Migration

From the `backend` directory:

```powershell
alembic upgrade head
```

## Run the Backend

From:

```text
ai-legal-agent/backend
```

run:

```powershell
uvicorn main:app --reload
```

Backend:

```text
http://127.0.0.1:8000
```

FastAPI documentation:

```text
http://127.0.0.1:8000/docs
```

## Frontend Setup

Open another terminal:

```powershell
cd ai-legal-agent/frontend
```

Install dependencies:

```powershell
npm install
```

Run the development server:

```powershell
npm run dev
```

Frontend:

```text
http://localhost:3000
```

## Phase 1 Workflow

```text
User Login
    ↓
Create Case
    ↓
Upload Case Documents
    ↓
Extract Document Text
    ↓
AI Case Analysis
    ↓
Identify Parties
    ↓
Extract Key Facts
    ↓
Extract Timeline Events
    ↓
Extract Claims / Defences
    ↓
Attach Source Information
    ↓
Display Structured Case Understanding
```

## AI Case Analysis

Groq is used for AI reasoning and structured extraction.

Phase 1 analyzes uploaded case documents to identify:

* Parties
* Facts
* Events
* Claims
* Defences

Extracted information includes source metadata where available, allowing users to review the document information supporting an extraction.

## Legal Research Data Integrity

AI-generated legal reasoning is not treated as an authoritative source of law.

For Phase 2:

* Legal authorities should come from trusted and verifiable sources.
* Judgments should include source information.
* Citations should be preserved.
* Unverified information should be clearly marked as **Not verified**.
* The system must not fabricate laws, sections, cases, citations, or judgments.
* Groq is used for reasoning, summarization and classification, not as the authoritative legal database.

## Testing

From the backend directory:

```powershell
pytest
```

For coverage:

```powershell
pytest --cov
```

## Git Workflow

Development should be performed through feature branches rather than directly on `main`.

Create a Phase 2 branch:

```powershell
git checkout -b feature/phase2-legal-research
```

Commit changes:

```powershell
git add .
git commit -m "Implement Phase 2 legal research"
```

Push the branch:

```powershell
git push -u origin feature/phase2-legal-research
```

Then create a Pull Request for review.

## Development Guidelines

### Protect Phase 1

Existing Phase 1 functionality should not be modified unnecessarily while implementing Phase 2.

### Separate Phase 2 Components

Phase 2 should primarily use dedicated services, models, schemas and API routes.

Suggested structure:

```text
backend/
├── api/
│   ├── cases.py
│   └── legal_research.py
│
├── services/
│   └── legal_research/
│       ├── issue_identifier.py
│       ├── law_researcher.py
│       ├── judgment_search.py
│       ├── judgment_analyzer.py
│       ├── precedent_classifier.py
│       └── research_report.py
│
├── models/
│   ├── legal_issue.py
│   ├── legal_authority.py
│   ├── judgment.py
│   ├── precedent.py
│   └── research_run.py
│
└── schemas/
    └── legal_research.py
```

### Use Phase 1 as Input

Phase 2 should consume the structured information generated by Phase 1:

```text
Case
 ↓
Parties
 ↓
Facts
 ↓
Events
 ↓
Claims / Defences
 ↓
Legal Issue Identification
 ↓
Legal Research
```

## Current Phase 1 API

```text
POST /cases/{case_id}/analyze
```

Authentication is required.

## Overall System

```text
Upload Case
     ↓
AI Understands Case
     ↓
Identify Legal Issues
     ↓
Research Laws
     ↓
Find Relevant Judgments
     ↓
Analyze Precedents
     ↓
Map Evidence
     ↓
Generate Case Preparation Report
```

## Disclaimer

This software is an AI-assisted legal research and case-preparation system.

It is intended to assist legal professionals with organization, research and preparation. It does not replace qualified legal advice, professional legal judgment, verification of legal authorities, or responsibility for decisions made in a legal matter.

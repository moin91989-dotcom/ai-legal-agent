
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Date,
    DateTime,
    ForeignKey,
    func
)

from database import Base


class LegalAuthority(Base):
    __tablename__ = "legal_authorities"

    id = Column(Integer, primary_key=True, index=True)

    case_id = Column(
        Integer,
        ForeignKey("cases.id"),
        nullable=False,
        index=True
    )

    legal_issue_id = Column(
        Integer,
        ForeignKey("legal_issues.id"),
        nullable=True,
        index=True
    )

    law_name = Column(String(500), nullable=False, index=True)

    provision_type = Column(
        String(50),
        nullable=False
    )

    provision_number = Column(String(100), nullable=False)

    provision_title = Column(String(500), nullable=True)

    provision_text = Column(Text, nullable=True)

    jurisdiction = Column(
        String(100),
        nullable=False,
        default="Pakistan",
        server_default="Pakistan"
    )

    source_url = Column(Text, nullable=True)

    source_name = Column(String(255), nullable=True)

    verification_status = Column(
        String(30),
        nullable=False,
        default="unverified",
        server_default="unverified"
    )

    effective_date = Column(Date, nullable=True)

    amendment_status = Column(
        String(50),
        nullable=True
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )

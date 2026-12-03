"""Knowledge library tables (ARCH-197). The corpus is public and shared by every organisation, so
there is deliberately no org_id here."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from archmind.db import Base, utcnow


class KnowledgeSource(Base):
    """One card: the cited source and the metadata every passage is shown with."""

    __tablename__ = "knowledge_sources"
    id: Mapped[str] = mapped_column(String(120), primary_key=True)  # the card id (= file name)
    title: Mapped[str] = mapped_column(String(300))
    jurisdiction: Mapped[str] = mapped_column(String(16), index=True)
    kind: Mapped[str] = mapped_column(String(16), index=True)
    publisher: Mapped[str] = mapped_column(String(300))
    source_title: Mapped[str] = mapped_column(String(500))
    source_url: Mapped[str] = mapped_column(String(2000))
    source_date: Mapped[str] = mapped_column(String(16))  # ISO date or 'unknown'; kept as text
    retrieved: Mapped[date] = mapped_column(Date)
    licence: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(32))
    source_opened: Mapped[bool] = mapped_column(Boolean)
    topics: Mapped[list[Any]] = mapped_column(JSON)
    content_hash: Mapped[str] = mapped_column(String(64))
    ingested_at: Mapped[datetime] = mapped_column(default=utcnow)


class KnowledgePassage(Base):
    """One `##` section of a card. `tsv` is filled by the loader (it spans the source's title and
    topics, which a generated column cannot read from another table)."""

    __tablename__ = "knowledge_passages"
    __table_args__ = (Index("ix_knowledge_passages_tsv", "tsv", postgresql_using="gin"),)
    id: Mapped[str] = mapped_column(String(140), primary_key=True)  # "<source id>:<ordinal>"
    source_id: Mapped[str] = mapped_column(ForeignKey("knowledge_sources.id", ondelete="CASCADE"), index=True)
    ordinal: Mapped[int]
    heading: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    tsv: Mapped[Any] = mapped_column(TSVECTOR)

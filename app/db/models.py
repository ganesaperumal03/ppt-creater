import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Text, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class Run(Base):
    __tablename__ = "runs"

    run_id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    topic = Column(String(500), nullable=False)
    num_slides = Column(Integer, nullable=False)
    style_preference = Column(String(100), nullable=False)
    status = Column(String(50), nullable=False, default="queued")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    output_file_path = Column(String(500), nullable=True)


class ResearchResult(Base):
    __tablename__ = "research_results"

    research_id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36), ForeignKey("runs.run_id"), nullable=False)
    subtopic = Column(String(500), nullable=False)
    facts = Column(Text, nullable=False)
    sources = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class Outline(Base):
    __tablename__ = "outlines"

    outline_id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36), ForeignKey("runs.run_id"), nullable=False)
    slide_json = Column(Text, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class AgentTrace(Base):
    __tablename__ = "agent_traces"

    trace_id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36), ForeignKey("runs.run_id"), nullable=False)
    agent_name = Column(String(100), nullable=False)
    step_index = Column(Integer, nullable=False)
    input_summary = Column(Text, nullable=False)
    output_summary = Column(Text, nullable=False)
    tool_calls = Column(Text, nullable=False)
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow)

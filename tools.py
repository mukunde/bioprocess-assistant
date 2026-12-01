"""Single tool exposed to the agent: query the Neo4j knowledge graph."""
from __future__ import annotations

import os
import math
from pathlib import Path
from textwrap import dedent

from dotenv import dotenv_values
from neo4j import Driver, GraphDatabase

from graph_answer_evidence import record_graph_search
from graph_chat_tracing import TRACE_ENV

PROJECT_ROOT = Path(__file__).resolve().parent
_driver: Driver | None = None

_LUCENE_SPECIALS = r'+-&|!(){}[]^"~*?:\/'

# Default minimum Lucene relevance score required for a symptom match.
# Without this floor, the full-text search returns the top match even when only
# generic terms like "pool" or "élution" overlap - leading to spurious matches
# (e.g. a query about endotoxines matching the HCP symptom on shared common words).
# Tunable at runtime via the Chainlit Settings slider; this value is the default
# used by direct callers (e.g. the __main__ smoke test).
DEFAULT_MIN_MATCH_SCORE = 2.5


def validate_min_score(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError("min_score must be a finite, non-negative number")
    return float(value)


def resolve_min_score(value: float | None) -> float:
    return validate_min_score(DEFAULT_MIN_MATCH_SCORE if value is None else value)


def load_graph_dotenv(path: Path, *, override: bool = False) -> None:
    """Load app settings without changing the process-level tracing switch."""
    for name, value in dotenv_values(path).items():
        if name != TRACE_ENV and value is not None and (override or name not in os.environ):
            os.environ[name] = value


def _get_driver() -> Driver:
    global _driver
    if _driver is None:
        load_graph_dotenv(PROJECT_ROOT / ".env")
        _driver = GraphDatabase.driver(
            os.environ["NEO4J_URI"],
            auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
        )
    return _driver


def _sanitize_for_lucene(q: str) -> str:
    # Replace Lucene operators with spaces to avoid query parse errors.
    for c in _LUCENE_SPECIALS:
        q = q.replace(c, " ")
    return " ".join(q.split())


def query_graph(symptom: str, min_score: float = DEFAULT_MIN_MATCH_SCORE) -> dict:
    """Return the best-matching symptom (Neo4j full-text, English analyzer)
    with its causes and corrective actions, all sourced.

    The score filter is applied Python-side so the caller can observe the top
    score even when it falls under the threshold (useful for the UI footer)."""
    validate_min_score(min_score)
    sanitized = _sanitize_for_lucene(symptom)
    if not sanitized:
        return {
            "found": False,
            "match_score": None,
            "threshold": min_score,
            "symptom": None,
            "causes": [],
        }

    query = dedent("""
    CALL db.index.fulltext.queryNodes('symptom_text', $q) YIELD node AS s, score
    WITH s, score ORDER BY score DESC LIMIT 1
    MATCH (s)-[:INDICATES]->(c:Cause)
    OPTIONAL MATCH (c)-[:RESOLVED_BY]->(a:Action)
    RETURN s.name AS symptom_name,
           s.source AS symptom_source,
           score AS match_score,
           c.name AS cause_name,
           c.description AS cause_description,
           c.source AS cause_source,
           a.name AS action_name,
           a.description AS action_description,
           a.source AS action_source
    ORDER BY c.name, a.name
    """).strip()
    driver = _get_driver()
    parameters = {"q": sanitized}
    with driver.session(database=os.environ["NEO4J_DATABASE"]) as session:
        rows = list(session.run(query, **parameters))
    record_graph_search(query, parameters, rows[0]["match_score"] if rows else None, min_score)

    if not rows:
        return {
            "found": False,
            "match_score": None,
            "threshold": min_score,
            "symptom": None,
            "causes": [],
        }

    top_score = rows[0]["match_score"]
    if top_score < min_score:
        return {
            "found": False,
            "match_score": top_score,
            "threshold": min_score,
            "symptom": None,
            "causes": [],
        }

    causes: dict[str, dict] = {}
    for row in rows:
        cname = row["cause_name"]
        if cname not in causes:
            causes[cname] = {
                "name": cname,
                "description": row["cause_description"],
                "source": row["cause_source"],
                "actions": [],
            }
        if row["action_name"]:
            causes[cname]["actions"].append({
                "name": row["action_name"],
                "description": row["action_description"],
                "source": row["action_source"],
            })

    return {
        "found": True,
        "match_score": top_score,
        "threshold": min_score,
        "symptom": {
            "name": rows[0]["symptom_name"],
            "source": rows[0]["symptom_source"],
        },
        "causes": list(causes.values()),
    }


if __name__ == "__main__":
    # Smoke test: python tools.py
    import json
    print(json.dumps(query_graph("rendement de capture"), indent=2, ensure_ascii=False))

"""Capture evidence for one graph answer, independently of telemetry."""

from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass, field
import re


SOURCE_PDFS = {
    "CY13981": "https://www.mz-at.de/media/fileadmin/user_upload/Downloads/cytiva/Technical-Support_Datasheets_Anwendungen/cytiva_affinity-chromatography-antibodies_hplc_technical-support.pdf",
    "CY12754": "https://cytiva-delivery.sitecorecontenthub.cloud/api/public/content/digi-13584-pdf",
}
_DOCUMENT = re.compile(r"\bCY(?:13981|12754)\b", re.IGNORECASE)
_PAGE = re.compile(r"\bp{1,2}\.?\s*([1-9][0-9]*)\b(?:\s*[-–—]\s*([1-9][0-9]*)\b)?", re.IGNORECASE)
_CAPTURE = ContextVar("graph_answer_evidence", default=None)


def citations(source):
    entries = []
    for reference in re.split(r";\s*(?=Cytiva\b)", source):
        entry = {"text": reference.strip()}
        document = _DOCUMENT.search(reference)
        if document:
            code = document[0].upper()
            entry["document"] = code
            locations = dict.fromkeys(match.groups() for match in _PAGE.finditer(reference))
            entry["links"] = [
                {"pages": f"{start}–{end}" if end else start,
                 "url": f"{SOURCE_PDFS[code]}#page={start}"}
                for start, end in locations
            ] or [{"pages": None, "url": SOURCE_PDFS[code]}]
        entries.append(entry)
    return entries


def _node(data):
    return {"name": data["name"], "citations": citations(data["source"])}


@dataclass
class GraphAnswerEvidence:
    searches: list[dict] = field(default_factory=list)
    selected: list[dict] = field(default_factory=list)

    def for_answer(self, status):
        paths = []
        if status == "answer":
            paths = [
                {"symptom": _node(result["symptom"]), "causes": [
                    {**_node(cause), "actions": [_node(action) for action in cause["actions"]]}
                    for cause in result["causes"]
                ]}
                for result in self.selected
            ]
        return {"searches": self.searches, "paths": paths, "status": status}


@contextmanager
def capture_graph_evidence():
    evidence = GraphAnswerEvidence()
    token = _CAPTURE.set(evidence)
    try:
        yield evidence
    finally:
        _CAPTURE.reset(token)


def record_graph_search(query, parameters, score, threshold):
    evidence = _CAPTURE.get()
    if evidence is not None:
        evidence.searches.append({"cypher": query, "parameters": dict(parameters),
                                  "score": score, "threshold": threshold})


def record_selected_paths(results, ids):
    evidence = _CAPTURE.get()
    if evidence is not None:
        evidence.selected = [deepcopy(results[index]) for index in ids]

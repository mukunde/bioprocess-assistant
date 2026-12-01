"""Exercise the Chainlit evidence action with mocked inference and database transports."""

import json
import os
import re
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from chainlit.context import init_http_context

import agent
import app
import graph_chat_ministral as local
import tools
from graph_answer_evidence import SOURCE_PDFS, citations


YIELD = "Capture step yield drop"
PRESSURE = "High column pressure"
UNSELECTED = "Other matching symptom"


def graph_row(symptom):
    return {
        "symptom_name": symptom,
        "symptom_source": "Cytiva CY13981-25Jan21-HB p166",
        "match_score": 4.25,
        "cause_name": "Recorded possible cause",
        "cause_description": "Cause description",
        "cause_source": "Cytiva CY12754-10Jul20-DF p5; Cytiva CY13981-25Jan21-HB p124 + p166-167",
        "action_name": "Recorded action",
        "action_description": "Action description",
        "action_source": "Source with no registered PDF",
    }


class GraphAnswerEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        init_http_context()

    async def replay(self, backend, prompt, searches, selected, status="answer"):
        state = {"graph_language": "en", "min_score": 3.25}
        selection = json.dumps({"status": status, "language": "en", "result_ids": selected})
        with ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {
                "BIOPROCESS_MODE": "graph", "BIOPROCESS_GRAPH_BACKEND": backend,
                "NEO4J_DATABASE": "fixture", "NEO4J_URI": "bolt://127.0.0.1:7687",
                "ANTHROPIC_API_KEY": "offline-placeholder",
            }))
            stack.enter_context(patch.object(app.cl, "user_session", SimpleNamespace(get=state.get, set=state.__setitem__)))
            stack.enter_context(patch.object(agent, "load_graph_dotenv"))
            stack.enter_context(patch.object(local, "load_graph_dotenv"))
            sdk = stack.enter_context(patch.object(agent, "Anthropic"))
            chat = stack.enter_context(patch.object(local, "_chat"))
            driver = stack.enter_context(patch.object(tools, "_get_driver"))
            run = driver.return_value.session.return_value.__enter__.return_value.run
            run.side_effect = [[graph_row(symptom)] if symptom else [] for _, symptom in searches]
            send = stack.enter_context(patch.object(app.cl.Message, "send", autospec=True))
            title = stack.enter_context(patch.object(app.cl.ElementSidebar, "set_title"))
            show = stack.enter_context(patch.object(app.cl.ElementSidebar, "set_elements"))

            if backend == "ministral":
                chat.side_effect = [
                    {"tool_calls": [{"function": {"name": "query_graph", "arguments": {"symptom": phrase}}}
                                    for phrase, _ in searches]},
                    {"content": selection},
                ]
            else:
                sdk.return_value.messages.create.side_effect = [
                    SimpleNamespace(stop_reason="tool_use", content=[SimpleNamespace(
                        type="tool_use", name="query_graph", id=str(index), input={"symptom": phrase}
                    ) for index, (phrase, _) in enumerate(searches)]),
                    SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=selection)]),
                ]

            await app.on_message(SimpleNamespace(content=prompt))
            response = send.await_args.args[0]
            action, = response.actions
            self.assertEqual(action.label, "Voir les preuves")
            self.assertEqual(action.payload, {})
            show.assert_not_called()
            await app.graph_evidence(SimpleNamespace(forId="other-session-message"))
            show.assert_not_called()
            await app.graph_evidence(SimpleNamespace(forId=response.id))
            title.assert_awaited_once()
            show.assert_awaited_once()
            self.assertEqual(show.await_args.kwargs["key"], response.id)
            element, = show.await_args.args[0]
            self.assertEqual(element.name, "GraphEvidence")
            self.assertEqual(run.call_count, len(searches))
            self.assertEqual([(item.args[0], item.kwargs) for item in run.call_args_list], [
                (search["cypher"], search["parameters"]) for search in element.props["searches"]
            ])
            self.assertEqual((chat.call_count, sdk.return_value.messages.create.call_count),
                             (2, 0) if backend == "ministral" else (0, 2))
            return element.props

    async def test_two_symptoms_keep_only_selected_paths_and_open_their_citations(self):
        for backend in ("claude", "ministral"):
            with self.subTest(backend=backend):
                data = await self.replay(backend, "Pressure rose and yield fell.", [
                    ("high + column pressure", PRESSURE), ("other search", UNSELECTED), ("capture yield", YIELD),
                ], [2, 0])
                self.assertEqual([path["symptom"]["name"] for path in data["paths"]], [YIELD, PRESSURE])
                self.assertEqual(data["searches"][0]["parameters"], {"q": "high column pressure"})
                self.assertEqual(data["searches"][0]["score"], 4.25)
                self.assertIn("$q", data["searches"][0]["cypher"])
                self.assertNotIn("high column pressure", data["searches"][0]["cypher"])
                cause = data["paths"][0]["causes"][0]
                self.assertEqual([[link["pages"] for link in entry["links"]] for entry in cause["citations"]],
                                 [["5"], ["124", "166–167"]])
                self.assertEqual(cause["actions"][0]["citations"], [{"text": "Source with no registered PDF"}])

    async def test_refusal_shows_queries_without_a_retained_path(self):
        for prompt, searches, selected, status in (
            ("What is the maximum pressure?", [("maximum pressure", None)], [], "refuse"),
            ("Pressure increase not confirmed. What is the maximum pressure?",
             [("column pressure", PRESSURE)], [0], "answer"),
        ):
            with self.subTest(prompt=prompt):
                data = await self.replay("ministral", prompt, searches, selected, status)
                self.assertEqual(data["status"], "refuse")
                self.assertEqual(data["paths"], [])
                self.assertEqual(len(data["searches"]), 1)
                self.assertNotIn("citations", json.dumps(data))


class CitationLocationTests(unittest.TestCase):
    def test_keeps_each_location_on_its_document_and_displays_the_entire_range(self):
        first = "Cytiva CY13981-25Jan21-HB p. 124; pp. 166–167 + p124"
        second = "Cytiva CY12754-10Jul20-DF pp. 2-3, Fig 3; p5, Storage"
        first_entry, second_entry = citations(first + "; " + second)
        for entry, text, document, labels, starts in (
            (first_entry, first, "CY13981", ["124", "166–167"], [124, 166]),
            (second_entry, second, "CY12754", ["2–3", "5"], [2, 5]),
        ):
            self.assertEqual(entry["text"], text)
            self.assertEqual(entry["document"], document)
            self.assertEqual(entry["links"], [
                {"pages": label, "url": f"{SOURCE_PDFS[document]}#page={start}"}
                for label, start in zip(labels, starts)
            ])

    def test_distinguishes_a_document_link_from_an_unregistered_reference(self):
        known, = citations("Cytiva CY12754-10Jul20-DF, Fig 11")
        self.assertEqual(known["links"], [{"pages": None, "url": SOURCE_PDFS["CY12754"]}])
        self.assertEqual(citations("Other handbook p7"), [{"text": "Other handbook p7"}])

    def test_seed_uses_pdf_pages_verified_for_the_datasheet_sections(self):
        seed = Path(__file__).resolve().parents[1] / "graph" / "seed.cypher"
        sources = dict(re.findall(r'(\w+)\.source = "([^"\n]+)"', seed.read_text(encoding="utf-8")))
        expected = {
            "a3": ["5"], "s3": ["5"], "c5": ["4"], "a5": ["4", "5"], "a9": ["5"],
            "s6": ["3", "5"], "c11": ["5"], "c12": ["5"], "a11": ["5"], "a12": ["5"],
        }
        for node, pages in expected.items():
            with self.subTest(node=node):
                entry, = [item for item in citations(sources[node]) if item.get("document") == "CY12754"]
                self.assertEqual([link["pages"] for link in entry["links"]], pages)

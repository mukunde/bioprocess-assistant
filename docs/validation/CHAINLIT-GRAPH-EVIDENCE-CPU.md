# Chainlit evidence panel on local CPU

On 1 December 2026, the reference Windows PC ran the evidence panel from
`main` at `77f4174`, with Ministral 3 3B Instruct 2512 and a disposable Neo4j
5.26.32 instance loaded from the corrected graph seed. Ollama reported zero
bytes allocated to the GPU. Windows had 1,384 MiB available after model load and
1,264 MiB with all three services ready, above the 1,024 MiB launcher threshold.

The original questions were replayed in fresh Chainlit sessions with English
selected and the default lexical threshold of 2.50. The comparison below
covers these two cases on the reference PC.

| Case | Expected | Observed |
| --- | --- | --- |
| M01 | Separate evidence paths for rising pressure and falling capture yield | Both paths appeared. The panel showed two executions of the same parameterized Cypher, one with a pressure search and one with a yield and flow-through search. |
| ML06 | Abstain when the pressure readings disagree and a rise is unconfirmed | The answer abstained. The panel displayed zero paths, zero citations, and no Neo4j search. |

For M01, the panel displayed 14 PDF link occurrences across the two paths.
Opening the handbook citation labeled **CY13981 · pages 166–167** opened the
PDF URL at `#page=166`. Opening **CY12754 · pages 1–2** opened it at
`#page=1`. The corrected **CY12754 · page 5** link was also visible, pointing
to `#page=5`.

## M01 portability wording

The second-PC protocol asks, “My column pressure is higher than usual, my
capture yield has dropped, and I find antibody in the flow-through. What
should I check?” On the reference PC, with Chainlit's default French response
setting, Ministral issued a single search with the combined parameter
`high column pressure and low capture yield with antibody in flow through`.
Neo4j returned the yield match and the panel displayed that path alone. The
original M01, run with English selected, yielded both paths.

The recorded Cypher and bound value locate the loss before evidence
rendering. Because the two checks used different language settings, they
cannot isolate wording as the only factor. The next check should compare both
wordings under the same settings and capture the searches and selected paths.

[Second-PC protocol](WINDOWS-GRAPH-CHAT-SECOND-PC.md) ·
[Evidence panel implementation](https://github.com/mukunde/bioprocess-assistant/pull/158)

## Controlled comparison and prompt correction

The controlled baseline on `main` at `3637b36` used English, the same
Ministral model on CPU, and a lexical threshold of 2.50 for all three
questions. It confirmed the wording difference under those settings.
Original M01 ran separate pressure and yield searches and showed both paths.
The portability wording ran one combined search, scored 6.11, and showed
only the yield path. ML06 abstained without a search.

The correction applies to Ministral's first call, which plans the searches.
It asks for one call per confirmed symptom and asks the model to keep
supporting clues with the symptom they describe. It keeps the existing
selection schema, Cypher, threshold, and pressure guard.

The corrected runtime was replayed on the reference Windows PC in three
fresh Chainlit sessions under the same language, model, and search threshold.
The disposable Neo4j instance used the same corrected seed and a smaller
memory allocation. Ollama reported zero GPU allocation. Windows had
1,694 MiB available after model load and 1,756 MiB when Chainlit was ready.

| Case | Neo4j searches and scores | Retained paths and links |
| --- | --- | --- |
| M01 original | `rising column pressure` (4.56) and `falling capture yield with antibody in flow through` (5.53) | Pressure and capture yield, 14 PDF link occurrences |
| M01 portability wording | `high column pressure` (4.17), `low capture yield` (3.63), and `antibody in flow through` (2.48) | Pressure and capture yield, 14 PDF link occurrences |
| ML06 | No search | Abstention, zero paths and links |

On the portability wording, Ministral still emitted a third search for
the flow-through observation. Its score of 2.48 fell below the 2.50 threshold,
so it contributed no path or citation. Both requested symptom paths were
retained. This replay covers the two known wordings and the abstention control.

The targeted offline suite passed 67 tests. The new tests use simulated
transports to check the search prompt, separate result IDs and paths, and
the handling of an empty search plan on ML06. The browser replay above
checks actual model behavior.

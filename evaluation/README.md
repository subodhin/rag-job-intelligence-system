# CV RAG evaluation

## Architecture

The retrieval runner calls the existing `embed_query` Gemini service and `search_cv` Qdrant service. It uses the exact CV and user filters provided by those services and compares returned `chunk_index` values with labelled IDs. It does not duplicate retrieval or generate answers. Reports contain question text and chunk IDs only, never retrieved CV text, secrets, or answers.

## Dataset

`datasets/cv_rag_eval.json` contains a synthetic CV fixture and five questions covering experience, skills, education, and projects. Each question has `relevant_chunk_ids` and `expected_answer_facts`. The fixture is a reference for preparing a separate test CV; Qdrant chunk indexes depend on ingestion and chunking. **Manually label expected chunk IDs and answers against the exact test CV before running a meaningful benchmark.** The bundled illustrative labels are not benchmark results.

## Run

From the repository root:

```bash
python -m evaluation.evaluate_retrieval --cv-id TEST_CV_ID --user-id TEST_USER_ID --k 3
```

Set the normal Gemini and Qdrant configuration used by the application. The command exits nonzero with a concise service/validation error if those services are unavailable. The JSON report prints one metric set per question. Retrieval K controls how many candidates are requested and evaluated.

The helpers in `evaluation.metrics` can be used independently. `evaluate_answer` checks non-empty answer text, case-insensitive expected-fact substrings, and whether all provided citation chunk IDs were retrieved. This is a lightweight deterministic check, not a semantic groundedness evaluation. Citation coverage is reported as a boolean.

## Metrics and interpretation

- Recall@K: relevant retrieved IDs divided by all labelled relevant IDs.
- Precision@K: relevant IDs among the retrieved top K divided by the number actually returned (so short result lists are not penalized for nonexistent slots).
- MRR: reciprocal rank of the first relevant result, or zero when none is found.
- Hit Rate@K: 1 when at least one relevant ID appears in the first K, otherwise 0.

Empty retrieval and an empty relevant set score zero for recall/precision/hit rate as applicable; MRR is zero without a relevant hit. Aggregate scores should be calculated from a suitably labelled representative dataset, not inferred from the synthetic fixture.

## Limitations

Chunk IDs must match the indexed test CV exactly. The synthetic fixture is not automatically ingested and expected labels need human review. The runner evaluates retrieval only; it does not invoke Groq or score answer quality. Substring fact checks miss paraphrases and do not establish that claims are supported by cited evidence. Citation validation only checks references against the retrieved IDs. No results are fabricated when services are unavailable.

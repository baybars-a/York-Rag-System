"""RAGAS-based evaluation for the RAG pipeline.

NOT part of the default workflow. RAGAS defaults to OpenAI for its judge LLM, so
running this needs `pip install ragas datasets` and an OpenAI API key — unlike
the rest of the project, which runs entirely locally at $0.
"""
from __future__ import annotations

from typing import Any

from src.utils.logger import get_logger

logger = get_logger(__name__)

try:  # optional dependency — the module must stay importable without it
    from datasets import Dataset

    _DATASETS_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the environment
    Dataset = None  # type: ignore[assignment]
    _DATASETS_AVAILABLE = False

_INSTALL_HINT = (
    "RAGAS evaluation requires: pip install datasets ragas. "
    "Note that RAGAS defaults to OpenAI for its judge LLM, so this needs an "
    "OPENAI_API_KEY and is not part of the default $0/no-API-keys workflow."
)


def run_evaluation(
    qa_pairs: list[dict[str, str]], pipeline: Any = None
) -> Any:
    if not _DATASETS_AVAILABLE:
        raise RuntimeError(_INSTALL_HINT)
    try:
        from ragas import evaluate
        from ragas.metrics import (
            answer_relevancy,
            context_precision,
            context_recall,
            faithfulness,
        )
    except ImportError as exc:
        raise RuntimeError(_INSTALL_HINT) from exc

    if pipeline is None:
        from src.retrieval.pipeline import RetrievalPipeline

        pipeline = RetrievalPipeline()

    from src.llm.generator import generate_answer

    questions, answers, contexts, ground_truths = [], [], [], []

    for qa in qa_pairs:
        q = qa["question"]
        gt = qa.get("ground_truth", "")
        try:
            result = pipeline.retrieve(q)
            chunks = result["final_chunks"]
            gen = generate_answer(q, chunks)
            questions.append(q)
            answers.append(gen["answer"])
            contexts.append([c.text for c in chunks])
            ground_truths.append(gt)
        except Exception as exc:
            logger.warning(f"Evaluation skipped for '{q}': {exc}")

    dataset = Dataset.from_dict(
        {
            "question": questions,
            "answer": answers,
            "contexts": contexts,
            "ground_truth": ground_truths,
        }
    )

    scores = evaluate(
        dataset,
        metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
    )
    logger.info("RAGAS evaluation complete", extra={"scores": str(scores)})
    return scores

"""
RAGAS-based evaluation for the RAG pipeline.
"""
from typing import List, Dict, Any

from datasets import Dataset

from src.config.settings import settings
from src.utils.logger import get_logger

logger = get_logger(__name__)


def run_evaluation(qa_pairs: List[Dict[str, str]], pipeline=None) -> Dict[str, Any]:
    try:
        from ragas import evaluate
        from ragas.metrics import faithfulness, answer_relevancy, context_precision, context_recall
    except ImportError:
        raise ImportError("Install ragas: pip install ragas")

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
            contexts.append([doc for doc, _, _ in chunks])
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

"""Deterministic, local evaluation over cases separate from training examples."""
import json
from pathlib import Path
from time import perf_counter

from engine.intelligence import CLASSIFIER, analyze_request, jaccard, tfidf_rank
from services.demo import ARTICLES, SCENARIOS

_DATA_PATH = Path(__file__).resolve().parents[2] / "data/evaluation_cases.json"
_CASES = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
CLASSIFICATION_CASES = [(row["text"], row["label"]) for row in _CASES["classification"]]
RETRIEVAL_CASES = [(row["query"], row["article_id"]) for row in _CASES["retrieval"]]
DUPLICATE_CASES = [(row["left"], row["right"], row["duplicate"]) for row in _CASES["duplicates"]]
PRIORITY_CASES = [(row["text"], row["metadata"], row["priority"]) for row in _CASES["priority"]]
TICKET_WORKFLOW_CASES = _CASES["ticket_workflows"]


def _classification_metrics(actual, predicted):
    labels = sorted(set(actual) | set(predicted))
    count = len(actual)
    accuracy = sum(a == p for a, p in zip(actual, predicted)) / count if count else 0
    per_class = {}
    for label in labels:
        tp = sum(a == label and p == label for a, p in zip(actual, predicted))
        fp = sum(a != label and p == label for a, p in zip(actual, predicted))
        fn = sum(a == label and p != label for a, p in zip(actual, predicted))
        precision = tp / (tp + fp) if tp + fp else 0
        recall = tp / (tp + fn) if tp + fn else 0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
        per_class[label] = {"precision":round(precision, 4),"recall":round(recall, 4),"f1":round(f1, 4),"support":sum(a == label for a in actual)}
    return {"classification_accuracy":accuracy,"precision_macro":sum(x["precision"] for x in per_class.values()) / len(labels),"recall_macro":sum(x["recall"] for x in per_class.values()) / len(labels),"f1_macro":sum(x["f1"] for x in per_class.values()) / len(labels),"per_class":per_class}


def evaluate():
    started = perf_counter()
    actual = [label for _, label in CLASSIFICATION_CASES]
    predicted = [CLASSIFIER.predict(text) for text, _ in CLASSIFICATION_CASES]
    result = _classification_metrics(actual, predicted)
    retrieval_rankings = [tfidf_rank(query, ARTICLES) for query, _ in RETRIEVAL_CASES]
    ranked_ids = [ranking[0][0]["id"] for ranking in retrieval_rankings]
    result["knowledge_retrieval_accuracy"] = sum(got == expected for got, (_, expected) in zip(ranked_ids, RETRIEVAL_CASES)) / len(RETRIEVAL_CASES)
    result["knowledge_retrieval_hit_rate_at_3"] = sum(expected in [article["id"] for article, _ in ranking[:3]] for ranking, (_, expected) in zip(retrieval_rankings, RETRIEVAL_CASES)) / len(RETRIEVAL_CASES)
    duplicate_predictions = [jaccard(a, b) >= 0.42 for a, b, _ in DUPLICATE_CASES]
    duplicate_actual = [expected for _, _, expected in DUPLICATE_CASES]
    tp = sum(pred and actual for pred, actual in zip(duplicate_predictions, duplicate_actual))
    fp = sum(pred and not actual for pred, actual in zip(duplicate_predictions, duplicate_actual))
    fn = sum(not pred and actual for pred, actual in zip(duplicate_predictions, duplicate_actual))
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    result["duplicate_detection_accuracy"] = sum(p == a for p, a in zip(duplicate_predictions, duplicate_actual)) / len(DUPLICATE_CASES)
    result["duplicate_precision"] = precision
    result["duplicate_recall"] = recall
    result["duplicate_f1"] = 2 * precision * recall / (precision + recall) if precision + recall else 0
    result["priority_accuracy"] = sum(analyze_request(text, metadata=metadata)["priority"] == expected for text, metadata, expected in PRIORITY_CASES) / len(PRIORITY_CASES)
    result["priority_case_count"] = len(PRIORITY_CASES)

    from services.demo import DemoService
    service_results = []
    for case in TICKET_WORKFLOW_CASES:
        workflow = DemoService()
        if case.get("baseline"):
            workflow.tickets.append(case["baseline"])
        row = workflow.submit(case["title"], case["text"], case.get("metadata"))
        service_results.append(bool(row.get("ticket")) == case["expected_ticket"])
    result["ticket_creation_success_rate"] = sum(service_results) / len(service_results) if service_results else 0
    result["ticket_workflow_case_count"] = len(TICKET_WORKFLOW_CASES)
    reset_workflow = DemoService()
    reset = reset_workflow.reset_request("E1001")
    approved = reset_workflow.approve_reset(reset.get("id", ""), "Examiner") if "error" not in reset else reset
    result["password_reset_workflow_success_rate"] = float(
        "error" not in reset and approved.get("status") == "simulated_complete"
        and any(event["event"] == "reset_simulated_after_approval" for event in reset_workflow.audit)
    )
    result["scenario_count"] = len(SCENARIOS)
    result["classification_case_count"] = len(CLASSIFICATION_CASES)
    result["retrieval_case_count"] = len(RETRIEVAL_CASES)
    result["duplicate_case_count"] = len(DUPLICATE_CASES)
    result["password_reset_case_count"] = 1
    request_times = []
    request_harness = DemoService()
    for title, text, _label in SCENARIOS:
        request_started = perf_counter()
        request_harness.submit(title, text)
        request_times.append((perf_counter() - request_started) * 1000)
    result["request_processing_wall_ms_mean"] = sum(request_times) / len(request_times) if request_times else 0
    result["request_processing_wall_ms_max"] = max(request_times, default=0)
    result["request_timing_note"] = "Local Python DemoService wall time; excludes Worker startup, D1 and network, and is not Cloudflare CPU time."
    result["evaluation_runtime_ms"] = round((perf_counter() - started) * 1000, 3)
    result["runtime_note"] = "Local Python wall time for this metric computation; not Cloudflare Worker CPU time."
    result["method_note"] = "Deterministic authored sample; not an independently reviewed production benchmark."
    return result

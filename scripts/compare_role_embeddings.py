"""Compare retrieval by role on public job panels, without any private profiles or network calls."""

from __future__ import annotations

import argparse
import json
import sys
from hashlib import file_digest
from math import log2
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_resume_relevance import AS_OF, FIXTURES
from src.preprocessing.job_parser import load_all_job_postings
from src.ranking.evidence import duties_text
from src.ranking.semantics import align, goal

DATA_GOALS = {
    "engineering": ["Data Engineering Intern", "Analytics Engineering Intern"],
    "analytics": ["Data Analyst Intern", "Business Intelligence Intern"],
    "science": ["Data Scientist Intern"],
}
# sentence-transformers/all-MiniLM-L6-v2, 1110a243fdf4706b3f48f1d95db1a4f5529b4d41
FILES = {
    "model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}


def panels(holdout: list[dict]):
    def read(filename):
        return json.loads((FIXTURES / filename).read_text(encoding="utf-8"))

    profiles = read("profiles.json")
    fields = read("role_labels.json")
    def data_panel(rows):
        return {
            name: (roles, {r["job_id"]: r[name] for r in rows}) for name, roles in DATA_GOALS.items()
        }
    return {
        "general": {
            name: (profile["preferred_roles"], {r["job_id"]: 2 * int(name in r["fields"]) for r in fields})
            for name, profile in profiles.items()
        },
        "data": data_panel(read("data_labels.json")),
        "holdout": data_panel(holdout),
    }


def metrics(scores: dict[str, float], labels: dict[str, int], k: int) -> dict:
    if scores.keys() != labels.keys() or not labels or not max(labels.values()):
        raise ValueError("Require a complete panel with positive judgments")
    ranked = sorted(labels, key=lambda key: (-scores[key], key))[:k]
    grades = [labels[key] for key in ranked]

    def dcg(values):
        return sum((2**grade - 1) / log2(index + 2) for index, grade in enumerate(values))

    ideal = sorted(labels.values(), reverse=True)[:k]
    return {"direct": grades.count(2), "ndcg": round(dcg(grades) / dcg(ideal), 5), "top": ranked}


def minilm(directory: Path, texts: list[str]) -> dict:
    for name, digest in FILES.items():
        with (directory / name).open("rb") as f:
            if file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected file content for {name}")

    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=256)
    tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    model = ort.InferenceSession(str(directory / "model.onnx"), options, providers=["CPUExecutionProvider"])
    vectors = {}
    # Group similar lengths to reduce padding. Mask padding during mean pooling.
    texts = sorted(set(texts), key=lambda text: (len(text), text))
    for start in range(0, len(texts), 16):
        batch = texts[start:start + 16]
        tokens = tokenizer.encode_batch(batch)
        inputs = {
            name: np.array([getattr(t, attr) for t in tokens], dtype=np.int64)
            for name, attr in (("input_ids", "ids"), ("attention_mask", "attention_mask"),
                               ("token_type_ids", "type_ids"))
        }
        hidden = model.run(None, inputs)[0]
        mask = inputs["attention_mask"][:, :, None]
        pooled = (hidden * mask).sum(axis=1) / mask.sum(axis=1)
        pooled /= np.linalg.norm(pooled, axis=1, keepdims=True)
        vectors.update(zip(batch, pooled, strict=True))
    return vectors


def evaluate(jobs: list[dict], model_dir: Path | None = None, *, holdout_only: bool = False) -> dict:
    holdout = json.loads((FIXTURES / "data_holdout.json").read_text(encoding="utf-8-sig"))
    benchmarks = panels(holdout)
    if holdout_only:
        benchmarks = {"holdout": benchmarks["holdout"]}
    labels = {key for panel in benchmarks.values() for _, grades in panel.values() for key in grades}
    available = {job["job_id"]: job for job in jobs + holdout}
    if missing := labels - available.keys():
        raise ValueError(f"Missing {len(missing)} labeled postings. Use the December 16 snapshot.")
    pairs = {key: (available[key]["title"], duties_text(available[key]).strip()) for key in labels}
    texts = [text for pair in pairs.values() for text in pair if text]
    texts += [role for panel in benchmarks.values() for roles, _ in panel.values() for role in roles]
    vectors = minilm(model_dir, texts) if model_dir else {}
    report = {}
    for panel_name, panel in benchmarks.items():
        k = 3 if panel_name == "general" else 5
        report[panel_name] = {"k": k, "goals": {}}
        for field, (roles, grades) in panel.items():
            targets = tuple(map(goal, roles))
            scores = {"esa": {}, "rules_esa": {}}
            if vectors:
                scores.update(minilm={}, rules_minilm={})
            for key in grades:
                title, duties = pairs[key]
                result = align(targets, title, duties, "", shared=0)
                score = result.score or 0.
                scores["esa"][key] = result.similarity or 0.
                scores["rules_esa"][key] = score
                if vectors:
                    # Same title/duties ratio as the local encoder. No candidate
                    # features or eligibility here, just occupational relevance.
                    vec = 2 * vectors[title] + vectors.get(duties, 0)
                    norm = float(vec @ vec) ** .5
                    similarity = max(float(vec @ vectors[r]) / norm for r in roles)
                    scores["minilm"][key] = similarity
                    scores["rules_minilm"][key] = .7 * score + .3 * max(0., similarity)
            report[panel_name]["goals"][field] = {
                name: metrics(values, grades, k) for name, values in scores.items()
            }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs-dir", type=Path, default=ROOT / "data/acquired/jobs")
    parser.add_argument("--model-dir", type=Path, help="Also test a local MiniLM ONNX model and tokenizer.")
    parser.add_argument("--holdout-only", action="store_true", help="Use only the bundled fictional jobs.")
    args = parser.parse_args()
    jobs = [] if args.holdout_only else load_all_job_postings(args.jobs_dir, now=AS_OF)
    print(json.dumps(evaluate(jobs, args.model_dir, holdout_only=args.holdout_only), indent=2))

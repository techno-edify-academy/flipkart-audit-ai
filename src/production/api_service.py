"""
FastAPI web service exposing the document classifier and RAG policy
assistant as HTTP endpoints - this is what gets containerised and deployed
to ECS Fargate (see Part 7.12 of the deployment guide).

Endpoints:
  GET  /health                    - health check (used by the load balancer)
  POST /classify-clause           - {"text": "..."} -> predicted category
  POST /ask-policy                - {"question": "..."} -> grounded answer

Local run (no Docker needed):
    pip install -r requirements-prod.txt
    uvicorn src.production.api_service:app --reload --port 8000

Then in another terminal:
    curl http://localhost:8000/health
    curl -X POST http://localhost:8000/ask-policy \\
         -H "Content-Type: application/json" \\
         -d '{"question": "What is the settlement cycle for disputed transactions?"}'
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Flipkart Audit AI - Document & Policy Service")

_classifier_cache = {}
_policy_docs_cache = None


class ClauseRequest(BaseModel):
    text: str


class PolicyQuestion(BaseModel):
    question: str


def _get_classifier():
    """Loads (and caches) the TF-IDF + LogisticRegression clause classifier."""
    if "vectorizer" not in _classifier_cache:
        import pandas as pd
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression

        df = pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "..", "data", "audit_clauses.csv"))
        vectorizer = TfidfVectorizer(max_features=500, ngram_range=(1, 2))
        X = vectorizer.fit_transform(df["text"])
        clf = LogisticRegression(max_iter=1000)
        clf.fit(X, df["category"])
        _classifier_cache["vectorizer"] = vectorizer
        _classifier_cache["model"] = clf
    return _classifier_cache["vectorizer"], _classifier_cache["model"]


def _get_policy_docs():
    global _policy_docs_cache
    if _policy_docs_cache is None:
        path = os.path.join(os.path.dirname(__file__), "..", "..", "data", "policy_documents.json")
        with open(path) as f:
            _policy_docs_cache = json.load(f)
    return _policy_docs_cache


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/classify-clause")
def classify_clause(req: ClauseRequest):
    if not req.text.strip():
        raise HTTPException(status_code=400, detail="text must not be empty")
    vectorizer, model = _get_classifier()
    vec = vectorizer.transform([req.text])
    category = model.predict(vec)[0]
    confidence = float(model.predict_proba(vec).max())
    return {"category": category, "confidence": round(confidence, 4)}


@app.post("/ask-policy")
def ask_policy(req: PolicyQuestion):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="question must not be empty")
    from llm_rag import answer_query
    docs = _get_policy_docs()
    result = answer_query(req.question, docs)
    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

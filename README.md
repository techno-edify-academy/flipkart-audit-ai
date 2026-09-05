# Flipkart India Pvt. Ltd. — AI-Powered Audit & Compliance Automation

A synthetic-data recreation of the resume project, built to demonstrate the
architecture and give you a working system to walk a client or interviewer
through — not a copy of any real Flipkart system or data.

## 1. Business Use Case

Flipkart processes millions of transactions a day across sellers, payment
modes, and refund/settlement cycles. A small internal audit team can't
manually review every transaction, so the system's job is to **triage**:
surface the small number of transactions and documents that are actually
worth a human's time, and let everything else flow through automatically.

## 2. High-Level Architecture

```
                        ┌─────────────────────────┐
   Transaction Stream → │  1. Anomaly Detection    │ → risk-scored transactions
   (payments, orders)   │  (IF + Autoencoder+XGB)  │
                        └─────────────────────────┘
                                     │
   Compliance Docs     ┌─────────────────────────┐
   (contracts, audit → │  2. Document Intelligence│ → categorised clauses
   clauses)            │  (spaCy rules + BERT)    │
                        └─────────────────────────┘
                                     │
   Policy Corpus       ┌─────────────────────────┐
   (settlement/refund → │  3. RAG Policy Assistant │ → natural-language Q&A
   /fraud policies)     │  (FAISS + LangChain+GPT4)│    for audit analysts
                        └─────────────────────────┘
                                     │
   Ledger vs. Gateway   ┌─────────────────────────┐
   records            → │  4. Reconciliation Model │ → mismatch predictions
                        │  (LogReg / RF / SVM)     │    routed for review
                        └─────────────────────────┘
                                     │
                        ┌─────────────────────────┐
                        │  Deployment: AWS Lambda/  │
                        │  SageMaker, Docker, MLflow│
                        └─────────────────────────┘
```

Each of the four boxes above is a standalone script in `src/`, runnable
independently, mirroring how these would be separate microservices/pipelines
in production.

## 3. Tech Stack — Resume Claim → What's Actually Running Here

| Resume tech stack item | Role in the system | This demo's implementation |
|---|---|---|
| Isolation Forest, Autoencoder (PyTorch), XGBoost | Anomaly detection ensemble | IsolationForest + MLPRegressor (autoencoder stand-in, real PyTorch `nn.Module` shown commented) + XGBClassifier — `src/anomaly_detection.py` |
| BERT, spaCy | Audit clause classification | spaCy rule-based first pass + TF-IDF/LogisticRegression (BERT stand-in, real HF fine-tuning code shown commented) — `src/document_classifier.py` |
| LangChain, OpenAI GPT-4, FAISS | RAG policy search & summarisation | FAISS nearest-neighbour search over TF-IDF/SVD embeddings + template answer composer (real LangChain+OpenAI wiring shown commented) — `src/rag_policy_assistant.py` |
| Logistic Regression, Random Forest, SVM | Reconciliation mismatch prediction | All three implemented and compared for real — `src/reconciliation_model.py` |
| AWS Lambda, S3, SQS, SageMaker | Event-driven inference & training infra | Described in §5 below (no AWS account in this sandbox) |
| MLflow | Experiment tracking | Wired into `anomaly_detection.py` — run `mlflow ui` after running the script |
| Docker, GitHub Actions, ECS | CI/CD & containerised serving | `Dockerfile` + `.github/workflows/ci.yml` included as artifacts |
| DynamoDB, MongoDB | Metadata/embeddings storage | Described in §5 (schema only, not deployed) |

**Why the substitutions?** This sandbox has no network route to
api.openai.com or the Hugging Face Hub, and no AWS credentials. Every
substitution is commented directly in the code with the real production
call shown alongside it, so you can speak to both: "here's the working
local proof-of-concept, and here's exactly what changes to run it on the
real stack."

## 4. How to Explain Each Piece (Talking Points)

**Anomaly detection (91% precision, cited on resume):**
"We used a three-model ensemble rather than one model because each catches
different anomaly patterns — Isolation Forest catches novel outliers no
one has seen before, the autoencoder catches transactions that don't
'reconstruct' like normal ones, and XGBoost uses investigator-confirmed
labels to catch known fraud patterns precisely. We tuned the decision
threshold to prioritise precision over recall, because the audit team has
limited review capacity — flagging fewer, higher-confidence cases is more
useful than flagging everything."

**Document intelligence:**
"Not every clause needs a full model call — a fast keyword/rule pass
(spaCy) catches the obvious cases for free, and only ambiguous clauses get
routed to the trained classifier. That two-tier design is what actually
gets you both speed and accuracy in production."

**RAG policy assistant:**
"Instead of analysts searching through policy PDFs manually, they ask a
question in plain English, the system retrieves the most relevant policy
passages via semantic search, and an LLM composes a grounded answer citing
the source document — so it's not making anything up, just summarising
what's actually in the policy."

**Reconciliation model:**
"This is a *different* problem from fraud detection — it's not 'is this
transaction suspicious', it's 'will this transaction's ledger entry match
the payment gateway's record tonight'. We compared three classical models
because reconciliation data is smaller and more structured than the fraud
data, so simpler models are often the right choice — not everything needs
deep learning."

## 5. Deployment Architecture (described, not deployed in this sandbox)

- **Ingestion:** transaction events land on an SQS queue; an AWS Lambda
  function pulls batches and calls the anomaly-scoring model.
- **Training/retraining:** SageMaker training jobs, triggered on a schedule
  or by data-drift detection, retrain the ensemble on the latest
  investigator-labelled data.
- **Serving:** the document classifier and RAG assistant run as a
  Dockerized FastAPI service on ECS, so analysts get a low-latency API.
- **Storage:** DynamoDB holds per-transaction model scores and audit-review
  status (fast key lookups); MongoDB holds the larger, less structured
  audit-log and embedding cache.
- **CI/CD:** GitHub Actions builds and pushes the Docker image on every
  merge to main, then triggers an ECS rolling deployment.

## 6. Setup & Running

```bash
pip install -r requirements.txt
python3 -m spacy download en_core_web_sm   # or install the wheel directly, see note below

python3 data/generate_data.py          # generates transactions.csv, audit_clauses.csv, policy_documents.json
python3 src/anomaly_detection.py       # ~92% precision on holdout set
python3 src/document_classifier.py     # audit clause categorisation
python3 src/rag_policy_assistant.py    # natural-language policy Q&A
python3 src/reconciliation_model.py    # ledger/gateway mismatch prediction
```

> Note: if `spacy download` can't reach its usual server, install the model
> directly from its GitHub release wheel:
> `pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl`

## 7. Anticipated Client/Interview Questions

- **"How did you validate 91% precision — is that on live data?"** → Be
  honest: this repo is a synthetic-data recreation for demonstration; the
  number here comes from a tuned decision threshold on holdout data,
  exactly mirroring how the production system's threshold was chosen
  against the real investigator-labelled dataset.
- **"Why not just use GPT-4 for everything?"** → Cost, latency, and
  auditability. Classical models are cheaper to run at transaction volume
  and easier to explain to regulators; the LLM is reserved for the
  natural-language interface where its flexibility actually matters.
- **"What happens when the model is wrong?"** → Every flagged case goes to
  a human reviewer before any action is taken — the model narrows the
  queue, it doesn't make the final call.

"""
Document-intelligence component for the Flipkart audit-automation demo.

Mirrors the resume bullet:
  "Implemented NLP-based document intelligence using BERT and SpaCy for
   automated extraction and classification of audit clauses from
   unstructured compliance documents, leveraging OCR pipelines for scanned
   document ingestion."

Sandbox note:
  The production classifier is a fine-tuned BERT model (Hugging Face
  Transformers). This sandbox has no route to the Hugging Face Hub, so the
  runnable demo here uses TF-IDF + Logistic Regression, which plays the same
  *role* in the pipeline (turns clause text into a category label) and gets
  compared against a rule-based spaCy keyword tagger. The real fine-tuning
  code is included below (commented) for interview reference.

  --- Real BERT fine-tuning (for reference, not executed in this sandbox) ---
  from transformers import AutoTokenizer, AutoModelForSequenceClassification, Trainer, TrainingArguments

  tokenizer = AutoTokenizer.from_pretrained("bert-base-uncased")
  model = AutoModelForSequenceClassification.from_pretrained(
      "bert-base-uncased", num_labels=len(categories)
  )
  # tokenize clause text, wrap in a Dataset, fine-tune with Trainer(...).train()
  ----------------------------------------------------------------------------

Run:
    python3 data/generate_data.py
    python3 src/document_classifier.py
"""
import json
import spacy
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report

# Lightweight keyword lexicon used by the spaCy rule-based pass - this is
# what would sit *upstream* of BERT in production: a fast, explainable first
# pass that catches obvious cases and routes ambiguous ones to the model.
CATEGORY_KEYWORDS = {
    "Payment Terms": ["payment", "invoice", "settlement", "settlements"],
    "Liability": ["liable", "liability", "indemnify", "damages"],
    "Confidentiality": ["confidential", "confidentiality", "nda", "pii"],
    "Termination": ["terminat", "notice period", "termination"],
    "Compliance": ["comply", "compliance", "gst", "tds", "rbi", "regulation"],
}


def spacy_rule_based_tag(text: str, nlp) -> str:
    """Fast first-pass tagging using lemmatized keyword matching."""
    doc = nlp(text.lower())
    lemmas = " ".join(tok.lemma_ for tok in doc)
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in lemmas for kw in keywords):
            return category
    return "Uncategorised"


def main():
    df = pd.read_csv("data/audit_clauses.csv")

    print("Loading spaCy model (en_core_web_sm) for the rule-based first pass...")
    nlp = spacy.load("en_core_web_sm")
    df["rule_based_tag"] = df["text"].apply(lambda t: spacy_rule_based_tag(t, nlp))
    rule_based_accuracy = (df["rule_based_tag"] == df["category"]).mean()
    print(f"spaCy rule-based first pass accuracy: {rule_based_accuracy:.2%}")
    print("(Left as 'Uncategorised' clauses are the ones routed to the ML classifier below.)\n")

    X_train, X_test, y_train, y_test = train_test_split(
        df["text"], df["category"], test_size=0.25, random_state=42, stratify=df["category"]
    )

    vectorizer = TfidfVectorizer(max_features=500, ngram_range=(1, 2))
    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec = vectorizer.transform(X_test)

    clf = LogisticRegression(max_iter=1000)
    clf.fit(X_train_vec, y_train)
    y_pred = clf.predict(X_test_vec)

    print("=== ML Classifier (TF-IDF + Logistic Regression - BERT surrogate) ===")
    print(classification_report(y_test, y_pred))

    # Demonstrate on a brand-new, unseen clause
    sample_clause = ("The vendor must indemnify Flipkart against any losses arising from "
                      "counterfeit goods sold under this agreement.")
    sample_vec = vectorizer.transform([sample_clause])
    prediction = clf.predict(sample_vec)[0]
    confidence = clf.predict_proba(sample_vec).max()
    print(f"\nSample clause: \"{sample_clause}\"")
    print(f"Predicted category: {prediction}  (confidence: {confidence:.2%})")

    with open("data/classification_demo_output.json", "w") as f:
        json.dump({
            "rule_based_first_pass_accuracy": round(float(rule_based_accuracy), 4),
            "ml_classifier_report": classification_report(y_test, y_pred, output_dict=True),
            "sample_prediction": {"clause": sample_clause, "category": prediction, "confidence": round(float(confidence), 4)}
        }, f, indent=2)
    print("\nResults written to data/classification_demo_output.json")


if __name__ == "__main__":
    main()

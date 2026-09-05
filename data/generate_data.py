"""
Synthetic data generator for the Flipkart AI-Powered Audit & Compliance
Automation demo.

Generates three artifacts inside data/:
  1. transactions.csv       - financial transactions with injected anomalies
  2. audit_clauses.csv      - labelled contract/audit clause snippets (for the
                              document-intelligence classifier)
  3. policy_documents.json  - a small compliance policy corpus (for the RAG
                              semantic-search assistant)

All data is synthetic and generated with a fixed seed so results are
reproducible. Nothing here is real Flipkart data.
"""
import json
import random
import numpy as np
import pandas as pd

RNG_SEED = 42
random.seed(RNG_SEED)
np.random.seed(RNG_SEED)

N_TRANSACTIONS = 8000
ANOMALY_RATE = 0.045  # ~4.5% of transactions are irregular

MERCHANT_CATEGORIES = [
    "Electronics", "Fashion", "Grocery", "Home & Furniture",
    "Mobiles", "Books", "Beauty", "Sports"
]
PAYMENT_MODES = ["UPI", "Credit Card", "Debit Card", "Net Banking", "COD", "Wallet"]


def generate_transactions(n=N_TRANSACTIONS):
    customer_ids = [f"CUST{100000 + i}" for i in range(int(n * 0.35))]
    rows = []
    n_anomalies = int(n * ANOMALY_RATE)
    anomaly_idx = set(random.sample(range(n), n_anomalies))

    for i in range(n):
        customer_id = random.choice(customer_ids)
        account_age_days = int(np.random.exponential(scale=400)) + 1
        merchant_category = random.choice(MERCHANT_CATEGORIES)
        payment_mode = random.choice(PAYMENT_MODES)
        hour = int(np.clip(np.random.normal(14, 5), 0, 23))
        is_weekend = random.random() < 0.28

        base_amount = {
            "Electronics": 18000, "Fashion": 1800, "Grocery": 900,
            "Home & Furniture": 12000, "Mobiles": 22000, "Books": 500,
            "Beauty": 1200, "Sports": 2500
        }[merchant_category]
        amount = float(np.random.lognormal(mean=np.log(base_amount), sigma=0.5))

        is_anomaly = 0
        anomaly_type = "none"
        if i in anomaly_idx:
            is_anomaly = 1
            kind = random.choice(["amount_spike", "odd_hour", "velocity", "new_account_high_value"])
            anomaly_type = kind
            if kind == "amount_spike":
                amount *= random.uniform(8, 20)
            elif kind == "odd_hour":
                hour = random.choice([1, 2, 3, 4])
            elif kind == "velocity":
                amount *= random.uniform(1.5, 3)
            elif kind == "new_account_high_value":
                account_age_days = random.randint(1, 5)
                amount *= random.uniform(5, 10)

        rows.append({
            "transaction_id": f"TXN{i:07d}",
            "customer_id": customer_id,
            "account_age_days": account_age_days,
            "merchant_category": merchant_category,
            "payment_mode": payment_mode,
            "amount": round(amount, 2),
            "hour_of_day": hour,
            "is_weekend": int(is_weekend),
            "is_anomaly": is_anomaly,          # ground truth, used ONLY for evaluation
            "anomaly_type": anomaly_type        # ground truth, used ONLY for evaluation
        })

    return pd.DataFrame(rows)


AUDIT_CLAUSE_TEMPLATES = {
    "Payment Terms": [
        "Payment shall be released to the vendor within {n} days of invoice submission, subject to satisfactory delivery confirmation.",
        "All settlements to marketplace sellers must be processed within {n} business days from the date of order completion.",
        "Late payments beyond the agreed {n}-day cycle will attract a penalty interest as per the vendor agreement.",
    ],
    "Liability": [
        "The Company shall not be held liable for indirect or consequential damages arising from delayed fulfilment.",
        "Vendor assumes full liability for product authenticity and shall indemnify the Company against counterfeit claims.",
        "Liability under this clause is capped at the transaction value unless gross negligence is established.",
    ],
    "Confidentiality": [
        "Both parties agree to maintain strict confidentiality of customer PII and transaction data shared under this agreement.",
        "Access to seller financial records is restricted to authorised audit personnel under NDA.",
        "Confidential information disclosed during the audit shall not be shared with any third party without written consent.",
    ],
    "Termination": [
        "This agreement may be terminated with {n} days' written notice by either party without cause.",
        "Immediate termination is permitted in the event of a confirmed compliance violation or fraud.",
        "Upon termination, all outstanding settlements shall be reconciled within {n} days.",
    ],
    "Compliance": [
        "Vendor shall comply with all applicable GST, TDS, and RBI guidelines relevant to e-commerce transactions.",
        "Periodic compliance audits will be conducted to verify adherence to data protection and consumer protection regulations.",
        "Non-compliance with statutory filing requirements may result in suspension of seller privileges.",
    ],
}


def generate_audit_clauses():
    rows = []
    clause_id = 0
    for category, templates in AUDIT_CLAUSE_TEMPLATES.items():
        for template in templates:
            for _ in range(6):  # a few paraphrase-like variants per template
                n = random.choice([7, 15, 30, 45, 60])
                text = template.format(n=n)
                rows.append({"clause_id": f"CL{clause_id:04d}", "text": text, "category": category})
                clause_id += 1
    df = pd.DataFrame(rows).sample(frac=1, random_state=RNG_SEED).reset_index(drop=True)
    return df


POLICY_DOCS = [
    {
        "doc_id": "POL-001",
        "title": "Seller Settlement & Payment Policy",
        "text": "Marketplace settlements are processed on a T+7 cycle. Sellers must submit GST-compliant invoices. "
                 "Disputed settlements are held in escrow pending resolution. Refund adjustments are netted against "
                 "the next settlement cycle. Repeated settlement disputes trigger a manual audit review."
    },
    {
        "doc_id": "POL-002",
        "title": "Vendor Onboarding & KYC Compliance",
        "text": "All vendors must complete KYC verification including PAN, GST, and bank account validation before "
                 "onboarding. High-risk categories (electronics, mobiles) require an additional business "
                 "verification step. Re-verification is mandatory every 12 months."
    },
    {
        "doc_id": "POL-003",
        "title": "Fraud & Anomaly Escalation Procedure",
        "text": "Transactions flagged by the anomaly detection system with a risk score above the configured "
                 "threshold are routed to the Trust & Safety queue. High-value transactions from accounts younger "
                 "than 7 days require secondary verification before payout release."
    },
    {
        "doc_id": "POL-004",
        "title": "Data Privacy & Retention Policy",
        "text": "Customer PII is encrypted at rest and in transit. Transaction logs are retained for 7 years to "
                 "satisfy statutory audit requirements. Access to raw PII is restricted to roles with explicit "
                 "data-access approval."
    },
    {
        "doc_id": "POL-005",
        "title": "Refund & Chargeback Policy",
        "text": "Refunds are auto-approved for undelivered orders after the SLA breach window. Chargebacks "
                 "disputed by the seller are escalated to the audit team with supporting evidence within 5 "
                 "business days."
    },
    {
        "doc_id": "POL-006",
        "title": "Audit Trail & Change Management Policy",
        "text": "Every manual override on a flagged transaction must be logged with the reviewer ID, justification, "
                 "and timestamp. Audit trail records are immutable and reviewed quarterly by internal audit."
    },
]


if __name__ == "__main__":
    tx = generate_transactions()
    tx.to_csv("data/transactions.csv", index=False)
    print(f"transactions.csv written: {len(tx)} rows, {tx['is_anomaly'].sum()} flagged anomalies")

    clauses = generate_audit_clauses()
    clauses.to_csv("data/audit_clauses.csv", index=False)
    print(f"audit_clauses.csv written: {len(clauses)} rows across {clauses['category'].nunique()} categories")

    with open("data/policy_documents.json", "w") as f:
        json.dump(POLICY_DOCS, f, indent=2)
    print(f"policy_documents.json written: {len(POLICY_DOCS)} documents")

"""
AWS Lambda entry point for the anomaly-detection service.

Trigger: an SQS queue (see Part 7.11 of the deployment guide) delivers one
batch of transaction events per invocation. For each transaction, this
function:
  1. Loads the trained ensemble model artifacts from S3 (cached across warm
     invocations in /tmp so it's only downloaded once per container).
  2. Scores the transaction.
  3. Writes the result to DynamoDB.
  4. If the transaction is flagged, the result is also returned in the
     response (useful for testing) and would trigger a downstream
     notification in a full production setup (e.g. an SNS topic to alert
     the audit team - left as an exercise / extension).

Environment variables (set these on the Lambda function itself - see the
deployment guide, Part 7.11):
  MODEL_BUCKET        - S3 bucket holding the trained model artifacts
  MODEL_KEY_PREFIX     - S3 key prefix, e.g. "models/anomaly-detection/latest/"
  DYNAMODB_TABLE       - name of the DynamoDB table to write scores to

Local test (no AWS needed - uses a fake in-memory model and a mock event):
    python3 src/production/lambda_handler.py
"""
import os
import json
import pickle
import tempfile

MODEL_BUCKET = os.environ.get("MODEL_BUCKET", "")
MODEL_KEY_PREFIX = os.environ.get("MODEL_KEY_PREFIX", "models/anomaly-detection/latest/")
DYNAMODB_TABLE = os.environ.get("DYNAMODB_TABLE", "flipkart-audit-transaction-scores")

_cached_artifacts = {}  # module-level cache, persists across warm Lambda invocations


def _load_artifacts():
    """Downloads model + preprocessor from S3 once per warm container, caches in /tmp."""
    if _cached_artifacts:
        return _cached_artifacts

    import boto3
    s3 = boto3.client("s3")
    local_dir = tempfile.mkdtemp()

    for name in ["xgb_model.pkl", "preprocessor.pkl", "threshold.json", "feature_config.json"]:
        local_path = os.path.join(local_dir, name)
        s3.download_file(MODEL_BUCKET, MODEL_KEY_PREFIX + name, local_path)

    with open(os.path.join(local_dir, "xgb_model.pkl"), "rb") as f:
        _cached_artifacts["model"] = pickle.load(f)
    with open(os.path.join(local_dir, "preprocessor.pkl"), "rb") as f:
        _cached_artifacts["preprocessor"] = pickle.load(f)
    with open(os.path.join(local_dir, "threshold.json")) as f:
        _cached_artifacts["threshold"] = json.load(f)["threshold"]
    with open(os.path.join(local_dir, "feature_config.json")) as f:
        _cached_artifacts["feature_config"] = json.load(f)

    return _cached_artifacts


def _engineer_features(txn: dict, feature_config: dict) -> dict:
    """
    Reproduces EXACTLY the same feature engineering used in
    sagemaker_train.py, using the category-median lookup table saved at
    training time (a single incoming transaction has no dataset of its own
    to compute a median from).
    """
    txn = dict(txn)
    category_medians = feature_config["category_median_amount"]
    median_for_category = category_medians.get(
        txn["merchant_category"], feature_config["overall_median_amount"]
    )
    txn["amount_vs_category_median"] = txn["amount"] / median_for_category
    txn["is_new_account"] = int(txn["account_age_days"] <= 7)
    txn["is_odd_hour"] = int(txn["hour_of_day"] in [0, 1, 2, 3, 4])
    return txn


def _score_transaction(txn: dict, artifacts: dict) -> dict:
    import pandas as pd
    import numpy as np

    txn = _engineer_features(txn, artifacts["feature_config"])
    df = pd.DataFrame([txn])
    numeric = ["amount", "account_age_days", "hour_of_day", "is_weekend",
               "amount_vs_category_median", "is_new_account", "is_odd_hour"]
    categorical = ["merchant_category", "payment_mode"]

    X = artifacts["preprocessor"].transform(df[numeric + categorical])
    X = np.asarray(X.todense()) if hasattr(X, "todense") else np.asarray(X)

    proba = float(artifacts["model"].predict_proba(X)[0, 1])
    flagged = proba >= artifacts["threshold"]

    return {
        "transaction_id": txn["transaction_id"],
        "risk_score": round(proba, 4),
        "flagged": bool(flagged),
    }


def _write_to_dynamodb(result: dict):
    import boto3
    table = boto3.resource("dynamodb").Table(DYNAMODB_TABLE)
    table.put_item(Item=result)


def lambda_handler(event, context=None):
    """
    Expected event shape (from an SQS trigger, one record per queued
    transaction; SQS may batch several records into one invocation):

    {
      "Records": [
        {"body": "{\\"transaction_id\\": \\"TXN0000001\\", \\"amount\\": 45230.0, ...}"},
        ...
      ]
    }
    """
    artifacts = _load_artifacts()
    results = []

    for record in event.get("Records", []):
        txn = json.loads(record["body"])
        result = _score_transaction(txn, artifacts)
        _write_to_dynamodb(result)
        results.append(result)

    return {"statusCode": 200, "body": json.dumps({"scored": len(results), "results": results})}


if __name__ == "__main__":
    # ---- Local self-test: no AWS calls, uses an in-process fake model ----
    print("Local self-test (no AWS credentials needed)")
    print("Training a tiny throwaway model on synthetic data to exercise the scoring logic...\n")

    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    os.chdir(os.path.join(os.path.dirname(__file__), "..", ".."))

    import pandas as pd
    from sklearn.preprocessing import StandardScaler, OneHotEncoder
    from sklearn.compose import ColumnTransformer
    from xgboost import XGBClassifier
    import numpy as np

    df = pd.read_csv("data/transactions.csv")
    category_median = df.groupby("merchant_category")["amount"].median()
    df["amount_vs_category_median"] = df.apply(
        lambda r: r["amount"] / category_median[r["merchant_category"]], axis=1
    )
    df["is_new_account"] = (df["account_age_days"] <= 7).astype(int)
    df["is_odd_hour"] = df["hour_of_day"].isin([0, 1, 2, 3, 4]).astype(int)

    numeric = ["amount", "account_age_days", "hour_of_day", "is_weekend",
               "amount_vs_category_median", "is_new_account", "is_odd_hour"]
    categorical = ["merchant_category", "payment_mode"]
    preprocessor = ColumnTransformer([
        ("num", StandardScaler(), numeric),
        ("cat", OneHotEncoder(handle_unknown="ignore"), categorical),
    ])
    X = preprocessor.fit_transform(df[numeric + categorical])
    X = np.asarray(X.todense()) if hasattr(X, "todense") else np.asarray(X)
    model = XGBClassifier(n_estimators=50, max_depth=3, eval_metric="logloss")
    model.fit(X, df["is_anomaly"])

    fake_feature_config = {
        "category_median_amount": category_median.to_dict(),
        "overall_median_amount": float(df["amount"].median()),
    }
    fake_artifacts = {"model": model, "preprocessor": preprocessor, "threshold": 0.5,
                       "feature_config": fake_feature_config}

    sample_txn = df.iloc[0][["transaction_id", "customer_id", "amount", "account_age_days",
                              "hour_of_day", "is_weekend", "merchant_category", "payment_mode"]].to_dict()
    sample_txn["transaction_id"] = "TXN_LOCAL_TEST"
    result = _score_transaction(sample_txn, fake_artifacts)
    print("Scored transaction:", result)
    print("\n(In real AWS: this same function reads the model from S3 and writes")
    print(" this result to DynamoDB - see lambda_handler() above.)")

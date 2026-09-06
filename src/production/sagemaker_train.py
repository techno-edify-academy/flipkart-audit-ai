"""
SageMaker training entrypoint - trains the anomaly-detection ensemble
(preprocessor + XGBoost + decision threshold) and saves artifacts in the
layout the Lambda handler (src/production/lambda_handler.py) expects to
download from S3.

This follows SageMaker "script mode" conventions: SageMaker copies your
training data into the container at the path in SM_CHANNEL_TRAIN, runs this
script, and then uploads whatever you write to SM_MODEL_DIR back to S3
automatically. You do not call this script directly - the SageMaker SDK
does (see Part 7.9 of the deployment guide, infra/09_train_on_sagemaker.py).

Local test (simulates what SageMaker does, without needing AWS):
    python3 src/production/sagemaker_train.py --train data --model-dir ./model_output
"""
import argparse
import json
import os
import pickle
import tempfile

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.model_selection import train_test_split
from sklearn.metrics import precision_score, recall_score
from xgboost import XGBClassifier

NUMERIC_FEATURES = ["amount", "account_age_days", "hour_of_day", "is_weekend"]
CATEGORICAL_FEATURES = ["merchant_category", "payment_mode"]


def parse_args():
    parser = argparse.ArgumentParser()
    # SageMaker sets these as environment variables automatically inside the
    # training container; the defaults let you run the exact same script
    # locally for testing. tempfile.gettempdir() resolves to the right
    # place on any OS (Linux/Mac: /tmp, Windows: something like
    # C:\\Users\\you\\AppData\\Local\\Temp) - a literal "/tmp" default would
    # crash on Windows, which has no such folder.
    parser.add_argument("--train", type=str, default=os.environ.get("SM_CHANNEL_TRAIN", "data"))
    parser.add_argument("--model-dir", type=str,
                         default=os.environ.get("SM_MODEL_DIR", os.path.join(tempfile.gettempdir(), "model_output")))
    parser.add_argument("--n-estimators", type=int, default=150)
    parser.add_argument("--max-depth", type=int, default=4)
    parser.add_argument("--precision-target-quantile", type=float, default=0.981)
    return parser.parse_args()


def main():
    args = parse_args()
    os.makedirs(args.model_dir, exist_ok=True)

    df = pd.read_csv(os.path.join(args.train, "transactions.csv"))

    category_median = df.groupby("merchant_category")["amount"].median()
    df["amount_vs_category_median"] = df.apply(
        lambda r: r["amount"] / category_median[r["merchant_category"]], axis=1
    )
    df["is_new_account"] = (df["account_age_days"] <= 7).astype(int)
    df["is_odd_hour"] = df["hour_of_day"].isin([0, 1, 2, 3, 4]).astype(int)

    numeric = NUMERIC_FEATURES + ["amount_vs_category_median", "is_new_account", "is_odd_hour"]
    preprocessor = ColumnTransformer([
        ("num", StandardScaler(), numeric),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
    ])
    X = preprocessor.fit_transform(df[numeric + CATEGORICAL_FEATURES])
    X = np.asarray(X.todense()) if hasattr(X, "todense") else np.asarray(X)
    y = df["is_anomaly"].values

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.3, random_state=42, stratify=y)

    model = XGBClassifier(
        n_estimators=args.n_estimators, max_depth=args.max_depth,
        learning_rate=0.1, eval_metric="logloss", random_state=42
    )
    model.fit(X_train, y_train)

    proba_test = model.predict_proba(X_test)[:, 1]
    threshold = float(np.quantile(proba_test, args.precision_target_quantile))
    pred_test = (proba_test >= threshold).astype(int)

    precision = precision_score(y_test, pred_test)
    recall = recall_score(y_test, pred_test)
    print(f"Validation precision: {precision:.3f}  recall: {recall:.3f}  threshold: {threshold:.3f}")

    # --- Save artifacts in exactly the layout lambda_handler.py expects ---
    with open(os.path.join(args.model_dir, "xgb_model.pkl"), "wb") as f:
        pickle.dump(model, f)
    with open(os.path.join(args.model_dir, "preprocessor.pkl"), "wb") as f:
        pickle.dump(preprocessor, f)
    with open(os.path.join(args.model_dir, "threshold.json"), "w") as f:
        json.dump({"threshold": threshold, "validation_precision": precision, "validation_recall": recall}, f, indent=2)

    # The engineered features (amount_vs_category_median, is_new_account,
    # is_odd_hour) depend on the per-category median amount computed over
    # the FULL training set. A single incoming transaction at inference
    # time doesn't have that context, so we persist the lookup table here
    # and the Lambda handler re-loads it to compute identical features -
    # otherwise you get train/serve skew (the #1 cause of "works in
    # training, wrong in production" bugs).
    with open(os.path.join(args.model_dir, "feature_config.json"), "w") as f:
        json.dump({
            "category_median_amount": category_median.to_dict(),
            "overall_median_amount": float(df["amount"].median()),  # fallback for unseen categories
        }, f, indent=2)

    print(f"Artifacts written to {args.model_dir}: xgb_model.pkl, preprocessor.pkl, threshold.json, feature_config.json")


if __name__ == "__main__":
    main()

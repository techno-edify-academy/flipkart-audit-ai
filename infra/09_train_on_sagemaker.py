"""
Launches a real SageMaker training job that runs src/production/sagemaker_train.py
on managed AWS infrastructure, then uploads the resulting model artifacts to S3
in the layout the Lambda handler expects.

Run this from your local machine (not inside a container) after:
  1. infra/00_config.sh through infra/04_create_sqs_queue.sh have been run
  2. pip install sagemaker boto3 (in addition to requirements-prod.txt)

Usage:
    python3 infra/07_train_on_sagemaker.py
"""
import os
import subprocess
import boto3
import sagemaker
from sagemaker.sklearn.estimator import SKLearn

# Read the same config the shell scripts use, so everything stays in sync.
config = subprocess.run(
    ["bash", "-c", "source infra/00_config.sh && env"],
    capture_output=True, text=True, cwd=os.path.dirname(os.path.dirname(__file__))
).stdout
env = dict(line.split("=", 1) for line in config.splitlines() if "=" in line)

AWS_REGION = env["AWS_REGION"]
AWS_ACCOUNT_ID = env["AWS_ACCOUNT_ID"]
S3_BUCKET = env["S3_BUCKET"]
SAGEMAKER_ROLE_NAME = env["SAGEMAKER_ROLE_NAME"]

role_arn = f"arn:aws:iam::{AWS_ACCOUNT_ID}:role/{SAGEMAKER_ROLE_NAME}"

session = sagemaker.Session(boto3.Session(region_name=AWS_REGION))

print(f"Launching SageMaker training job in {AWS_REGION} using role {role_arn}...")
print("This provisions a real (billed) training instance - see Part 7.9 of the guide")
print("for the expected cost. It typically finishes in 3-6 minutes for this dataset.\n")

estimator = SKLearn(
    entry_point="sagemaker_train.py",
    source_dir="src/production",
    role=role_arn,
    instance_type="ml.m5.large",   # small, inexpensive general-purpose instance
    instance_count=1,
    framework_version="1.2-1",
    py_version="py3",
    hyperparameters={
        "n-estimators": 150,
        "max-depth": 4,
        "precision-target-quantile": 0.981,
    },
    output_path=f"s3://{S3_BUCKET}/models/anomaly-detection/",
    sagemaker_session=session,
    dependencies=["requirements.txt"],  # xgboost isn't in the base sklearn image, listed here
)

train_input = f"s3://{S3_BUCKET}/training-data/"
estimator.fit({"train": train_input})

print(f"\nTraining complete. Model artifacts (as model.tar.gz) are in:")
print(f"  {estimator.model_data}")
print("\nNext: run infra/08_deploy_lambda.sh, which unpacks this into the exact")
print("S3 layout (models/anomaly-detection/latest/xgb_model.pkl etc.) the Lambda")
print("function expects.")

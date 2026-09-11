FROM python:3.11-slim

WORKDIR /app

# See Dockerfile.prod / Dockerfile.lambda in this same repo for why this is
# here: pip normally installs pre-built wheels for the compiled packages in
# requirements.txt (numpy, pandas, scikit-learn, xgboost, faiss-cpu), but
# this "slim" base image ships with no C/C++ compiler, so a pip fallback to
# compiling from source would otherwise fail outright.
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN python -m spacy download en_core_web_sm || \
    pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl

COPY data/ ./data/
COPY src/ ./src/

# Example: containerised inference entrypoint for the anomaly-detection service
CMD ["python3", "src/anomaly_detection.py"]

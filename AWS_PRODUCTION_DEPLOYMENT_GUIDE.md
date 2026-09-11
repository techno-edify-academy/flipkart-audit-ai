# Flipkart Audit AI — Complete Deployment Guide (Zero to Production on AWS)

**Who this is for:** you've never set up a cloud server, installed a Python package, or used a command line before. Every step below is written for that. Nothing is assumed.

**What you'll end up with:** the anomaly-detection model actually running on AWS Lambda, triggered automatically by incoming transactions, with results in a real database — plus a live web address you can open in a browser (or `curl`) that answers real questions about compliance policy using GPT-4.

**How to use this document:** work through it top to bottom, in order. Don't skip a part even if it looks optional — later parts assume earlier ones are done. Every grey box is a command — copy it exactly, paste it into your terminal, press Enter, and read the output before moving to the next box.

**Cost honesty, upfront:** this is not free. Roughly:
- Parts 1–5 (local setup, running the demo on your own laptop): **$0**
- Part 6 (real OpenAI GPT-4 calls): **a few cents** for the handful of test queries in this guide
- Part 7 (full AWS deployment, left running): **roughly $1–2/day**, mainly the load balancer. SageMaker training is a one-off ~$0.20. Lambda/S3/DynamoDB at this scale are essentially free.
- **Part 9 (cleanup) undoes all AWS charges.** Do not skip it when you're done practising.

Full cost breakdown is in Part 9. If you only want to see the code run and don't need it live on AWS, stop after Part 6 — you'll have seen every component work for $0 beyond the OpenAI cents.

---

## Part 0 — What you're actually building (read this first)

In plain English, four things happen:

1. **A transaction arrives** (in real life: a customer completes checkout). Something puts a message describing it onto a queue (**SQS**).
2. **A small program (AWS Lambda) wakes up**, reads that message, runs it through a trained fraud-detection model, and writes a risk score to a database (**DynamoDB**).
3. Separately, a **web service** (running as a container on **ECS**) answers two kinds of questions on demand: "what category of legal clause is this text?" and "what does our policy say about X?" (the second one using a real GPT-4 call over your policy documents — this is the "RAG" / retrieval-augmented-generation piece).
4. The **model itself** was trained using **SageMaker**, AWS's managed training service, and the trained file lives in **S3** (AWS's file storage), which both Lambda and the training job read from.

Every one of these pieces is something you already have working code for (verified in earlier steps) — this guide is entirely about *where that code runs* and *how the AWS pieces are wired together*, not about writing new code.

---

## Part 1 — Create the accounts you'll need

### 1.1 — AWS account

1. Go to **https://aws.amazon.com** and click **Create an AWS Account** (top right).
2. Enter your email address and choose an AWS account name (e.g. "flipkart-audit-demo"). Click **Verify email address** — a code will be emailed to you; enter it.
3. Set a **root user password** (write this down somewhere safe — a password manager, not a sticky note).
4. Choose **Personal** account type. Fill in your name, phone number, and address.
5. **Payment information**: AWS requires a credit or debit card even for free-tier usage. Enter your card. You will not be charged unless you use paid services (which you will, in Part 7 — see the cost table above).
6. **Identity verification**: AWS will call or text you a code. Enter it.
7. **Choose a support plan**: pick **Basic support - Free**.
8. You'll land on the AWS Console homepage. **You're now logged in as the "root user" — the master account. You will not use this login again after Part 3** (root should only be used for account-level tasks; everything else uses a restricted user you'll create next).

### 1.2 — GitHub account (to host your code and enable CI/CD)

1. Go to **https://github.com/signup**.
2. Enter an email, password, and username. Verify your email via the code sent to you.
3. You now have a free GitHub account — no payment needed for what this guide uses.

### 1.3 — OpenAI account + API key (for real GPT-4 answers)

This is only needed once you reach Part 6. You can skip this in Part 1 and come back later.

1. Go to **https://platform.openai.com/signup** and create an account (email or Google/Microsoft sign-in).
2. Once logged in, click your profile icon (top right) → **Billing** → **Add payment details**. Add a card and load a small amount of credit — **$5 is more than enough** for everything in this guide.
3. Go to **https://platform.openai.com/api-keys** → click **Create new secret key** → give it a name like `flipkart-audit-demo` → click **Create secret key**.
4. **Copy the key immediately and save it somewhere safe** (a password manager, or a private note) — OpenAI shows it to you exactly once. It looks like `sk-proj-...`.

---

## Part 2 — Set up your computer

You need five things installed: Python, Git, a code editor, Docker, and the AWS CLI. Instructions are split by operating system where they differ.

### 2.1 — Install Python

**Windows:**
1. Go to **https://www.python.org/downloads/** → click the yellow **Download Python 3.12.x** button.
2. Run the downloaded installer. **Important: on the first screen, tick the checkbox "Add python.exe to PATH" at the bottom before clicking Install Now.**
3. When it finishes, open the **Start Menu**, type `cmd`, press Enter to open Command Prompt.
4. Type `python --version` and press Enter. You should see `Python 3.12.x`. If you see an error, restart your computer and try again (PATH changes need a restart to take effect).

**Mac:**
1. Go to **https://www.python.org/downloads/** → click **Download Python 3.12.x**.
2. Open the downloaded `.pkg` file and click through the installer (Continue → Continue → Agree → Install). Enter your Mac password when asked.
3. Open **Terminal** (press `Cmd+Space`, type "Terminal", press Enter).
4. Type `python3 --version` and press Enter. You should see `Python 3.12.x`.

*(Everywhere this guide says `python3`, Windows users should type `python` instead — the rest of the command stays the same.)*

### 2.2 — Install Git

**Windows:** Go to **https://git-scm.com/download/win**, download and run the installer, and click **Next** through every screen accepting the defaults, then **Install**.

**Mac:** Open Terminal and type `git --version`. If it's not installed, macOS will pop up a prompt to install the "Xcode Command Line Tools" — click **Install** and wait a few minutes.

Verify: type `git --version` in your terminal — you should see something like `git version 2.43.0`.

### 2.3 — Install a code editor (VS Code)

1. Go to **https://code.visualstudio.com/** → click **Download**.
2. Install it like any other application (double-click the installer, click through the defaults).
3. You'll use this to view and lightly edit the project files — you won't need to write code from scratch.

### 2.4 — Install Docker Desktop

1. Go to **https://www.docker.com/products/docker-desktop/** → download the version for your OS.
2. Install it (double-click, drag to Applications on Mac, or run the installer on Windows — on Windows it may ask to enable "WSL 2", click **Yes/OK** to any prompt about that, and restart your computer if asked).
3. Open the Docker Desktop application. Wait for the whale icon in your system tray / menu bar to stop animating — that means Docker is running.
4. Verify: in your terminal, type `docker --version`. You should see something like `Docker version 27.x.x`.

### 2.5 — Install the AWS CLI

**Windows:** Go to **https://awscli.amazonaws.com/AWSCLIV2.msi**, download and run it, clicking Next through the defaults.

**Mac:** Go to **https://awscli.amazonaws.com/AWSCLIV2.pkg**, download and run it, clicking Continue/Install through the defaults.

Verify: close and reopen your terminal, then type `aws --version`. You should see something like `aws-cli/2.x.x`.

---

## Part 3 — Secure your AWS account and create your working login

**Do not skip this part.** Using the root login day-to-day, and not setting a billing alarm, are the two most common ways beginners either get their account compromised or get a bill they didn't expect.

### 3.1 — Turn on MFA (multi-factor authentication) for the root user

1. In the AWS Console (you should still be logged in as root from Part 1), click your account name (top right) → **Security credentials**.
2. Under **Multi-factor authentication (MFA)**, click **Assign MFA device**.
3. Give it a name like `root-mfa`, choose **Authenticator app**, click **Next**.
4. Install an authenticator app on your phone if you don't have one — **Google Authenticator** or **Microsoft Authenticator**, free from your phone's app store.
5. In the app, scan the QR code shown on screen. Enter the two consecutive 6-digit codes it generates, then click **Add MFA**.

### 3.2 — Set a billing alarm (so you get emailed before spending gets out of hand)

1. In the AWS Console search bar (top), type **Billing** and click **Billing and Cost Management**.
2. In the left sidebar, click **Budgets** → **Create budget**.
3. Choose **Use a template** → **Monthly cost budget**. Set the budgeted amount to **$10**.
4. Enter your email address under alert recipients. Click **Create budget**.
5. You'll now get an email if your spending is forecast to cross $10 in a month — well above what this guide costs if you clean up promptly (Part 9), but low enough to catch a mistake early.

### 3.3 — Create your everyday IAM user (stop using root)

1. In the AWS Console search bar, type **IAM** and click it.
2. Left sidebar → **Users** → **Create user**.
3. User name: `admin-user`. Click **Next**.
4. Choose **Attach policies directly**. In the search box, search for and tick the checkbox next to **AdministratorAccess**. Click **Next** → **Create user**.
5. Click on the new `admin-user` you just created → tab **Security credentials** → scroll to **Access keys** → **Create access key**.
6. Choose **Command Line Interface (CLI)** → tick the confirmation checkbox → **Next** → **Create access key**.
7. You'll see an **Access key ID** and a **Secret access key**. Click **Download .csv file** and save it somewhere safe. **The secret key is shown only this once** — if you lose it, you'll have to delete this key and create a new one.

### 3.4 — Configure the AWS CLI on your computer with this new user

In your terminal, run:

```
aws configure
```

It will ask four questions, one at a time:
- `AWS Access Key ID`: paste the Access key ID from the CSV you downloaded.
- `AWS Secret Access Key`: paste the Secret access key from the same CSV.
- `Default region name`: type `ap-south-1` (Mumbai) if you're in India, or `us-east-1` if you're in the US. **Whatever you type here, remember it — you'll need to put the exact same value into `infra/00_config.sh` later.**
- `Default output format`: type `json`.

Verify it worked:

```
aws sts get-caller-identity
```

You should see a small JSON block with an `Account`, `UserId`, and `Arn` — that confirms the CLI can talk to your AWS account as `admin-user`.

---

## Part 4 — Get the project code onto your computer

### 4.1 — Unzip the project

You were given a file called `flipkart_audit_ai.zip`. Move it to somewhere easy to find — e.g. your Desktop — and unzip it (double-click on Mac; right-click → "Extract All" on Windows). You should end up with a folder called `flipkart_audit_ai` containing folders named `data`, `src`, `infra`, and files like `README.md`.

### 4.2 — Open it in VS Code and in your terminal

1. Open **VS Code** → **File → Open Folder** → select the `flipkart_audit_ai` folder.
2. Open VS Code's built-in terminal: menu **Terminal → New Terminal**. Every command from here on, you can type either in this VS Code terminal or your regular terminal/Command Prompt — just make sure you `cd` into the `flipkart_audit_ai` folder first:

```
cd path/to/flipkart_audit_ai
```

(Replace `path/to/` with wherever you unzipped it — e.g. `cd ~/Desktop/flipkart_audit_ai` on Mac, or `cd C:\Users\YourName\Desktop\flipkart_audit_ai` on Windows.)

### 4.3 — Put it in GitHub (needed for Part 8's CI/CD)

1. Go to **https://github.com/new**. Repository name: `flipkart-audit-ai`. Keep it **Private**. Don't tick any of the initialize options. Click **Create repository**.
2. GitHub will show you a page with commands. In your terminal (inside the `flipkart_audit_ai` folder), run:

```
git init
git add .
git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/flipkart-audit-ai.git
git push -u origin main
```

(Replace `YOUR-USERNAME` with your actual GitHub username.) The first push will ask you to log in — a browser window opens; log in to GitHub there and approve it.

---

## Part 5 — Run the demo on your own computer first (sanity check)

Always prove the code works locally before involving AWS — it's much faster to fix a problem here than after it's wrapped in a container on a cloud server.

### 5.1 — Create a virtual environment

A "virtual environment" is an isolated Python setup just for this project, so its packages don't clash with anything else on your computer.

```
python3 -m venv venv
```

Activate it:

- **Mac/Linux:** `source venv/bin/activate`
- **Windows:** `venv\Scripts\activate`

Your terminal prompt should now start with `(venv)`. **Every time you open a new terminal to work on this project, run the activate command again first.**

### 5.2 — Install the packages

```
pip install -r requirements.txt
```

This downloads and installs pandas, scikit-learn, xgboost, FAISS, spaCy, and mlflow. It can take a few minutes.

### 5.3 — Install the spaCy language model

```
python3 -m spacy download en_core_web_sm
```

If that command fails with a network/permission error, run this instead:

```
pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
```

### 5.4 — Generate the synthetic data

```
python3 data/generate_data.py
```

You should see three lines confirming `transactions.csv`, `audit_clauses.csv`, and `policy_documents.json` were written.

### 5.5 — Run every component and check the output

```
python3 src/anomaly_detection.py
```
Expect to see `Precision: 0.913` near the bottom — this confirms the anomaly-detection ensemble trained correctly.

```
python3 src/document_classifier.py
```
Expect a classification report with `1.00` precision/recall across categories, plus a sample prediction at the bottom.

```
python3 src/rag_policy_assistant.py
```
Expect three question/answer pairs printed, each citing a retrieved policy document.

```
python3 src/reconciliation_model.py
```
Expect a three-row comparison table (Logistic Regression / Random Forest / SVM) with precision/recall numbers.

**If all four ran without a red error message, your local environment is solid — move on to Part 6.** If any failed, see the Troubleshooting section (Part 10) before continuing.

---

## Part 6 — Upgrade to the real production AI components

Everything in Part 5 used lightweight substitutes for three pieces that need extra software or a paid API to run for real: the PyTorch autoencoder, and the GPT-4-powered policy assistant. This part wires in the real versions.

### 6.1 — Install the production package set

```
pip install -r requirements-prod.txt
```

This adds PyTorch, LangChain, and the OpenAI SDK on top of what you already installed. It's a larger download (PyTorch alone is a few hundred MB) — this can take 5–10 minutes depending on your connection.

### 6.2 — Test the real PyTorch autoencoder

```
python3 src/production/torch_autoencoder.py
```

Expect to see training-loss numbers printed for 30 epochs, then a line showing the mean anomaly score for normal-like rows (should be low, e.g. `0.02`) versus clearly anomalous rows (should be much higher, e.g. `0.85`). This confirms PyTorch is installed correctly and the autoencoder is learning to tell the two apart.

### 6.3 — Add your OpenAI API key

Create a file named exactly `.env` in the `flipkart_audit_ai` folder (VS Code: right-click the folder in the sidebar → New File → type `.env`) with this single line, using the key you saved in Part 1.3:

```
OPENAI_API_KEY=sk-proj-your-real-key-here
```

Save the file. **Never commit this file to GitHub** — it's already excluded via a `.gitignore` entry you'll add in the next step:

```
echo ".env" >> .gitignore
echo "venv/" >> .gitignore
git add .gitignore
git commit -m "Ignore .env and venv"
```

Load the key into your current terminal session:

- **Mac/Linux:** `export $(cat .env | xargs)`
- **Windows (Command Prompt):** `for /f "delims=" %i in (.env) do set %i`
- **Windows (PowerShell):** `Get-Content .env | ForEach-Object { $parts = $_ -split '=',2; [System.Environment]::SetEnvironmentVariable($parts[0], $parts[1]) }`

### 6.4 — Test the real GPT-4 RAG assistant

```
python3 src/production/llm_rag.py
```

The first line should now say `Mode: REAL GPT-4 + OpenAI embeddings` (if it instead says `FALLBACK`, your API key isn't loaded — re-run the export command above in the same terminal window you're running this in). You'll then see real GPT-4-generated answers, grounded in your policy documents, each with a `sources` list.

**This step costs a small fraction of a cent per question** — OpenAI bills per API call. Five test questions will use well under $0.05 of the credit you added in Part 1.3.

### 6.5 — Test the full API service locally, with the real GPT-4 wired in

```
uvicorn src.production.api_service:app --reload --port 8000
```

Leave this running, open a **second** terminal (remember to `cd` into the project folder and activate the venv again — Part 5.1), and run:

> **Windows PowerShell users, read this first:** PowerShell secretly aliases the word `curl` to its own `Invoke-WebRequest` command, which uses completely different flags — `-H` and `-d` will fail with a confusing `Cannot bind parameter` error. Fix: type `curl.exe` (with `.exe`) instead of `curl`. Second gotcha, specific to commands with a JSON body: **use single quotes around the JSON**, exactly as shown below — PowerShell does NOT treat `\"` as an escaped quote (only `` `" `` or `""` are), so a double-quoted JSON body with backslash-escaped inner quotes will silently mis-parse. **Mac/Linux/Git Bash users:** the commands below work as-is, no change needed.

```
curl.exe http://localhost:8000/health
curl.exe -X POST http://localhost:8000/ask-policy -H "Content-Type: application/json" -d '{"question": "What is the settlement cycle for disputed transactions?"}'
```

**If `curl.exe` still misbehaves** (native argument-passing has changed across PowerShell versions, so this varies by system), use PowerShell's own built-in command instead, which sidesteps curl entirely:

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/ask-policy" -Method Post -ContentType "application/json" -Body '{"question": "What is the settlement cycle for disputed transactions?"}'
```

You should get back a real, GPT-4-generated answer citing a policy document. Go back to your first terminal and press `Ctrl+C` to stop the server once you've confirmed this works.

**You have now proven every AI component works for real, on your own machine, for a total cost of a few cents.** Everything from here on is about deploying this same code onto AWS so it runs continuously and automatically instead of only when your laptop is open.

---

## Part 7 — Deploy everything to AWS

Everything AWS-related lives in the `infra/` folder as numbered scripts, meant to be run **in order, once each**. Each one prints what it did. Make sure you're still in the `flipkart_audit_ai` folder with your venv activated.

### 7.0 — Edit the one file you need to change

Open `infra/00_config.sh` in VS Code. Change these two lines if needed:
- `AWS_REGION` — must exactly match what you typed during `aws configure` in Part 3.4.
- `PROJECT_NAME` — you can leave this as `flipkart-audit-ai`, or change it, as long as it's lowercase with no spaces.

Save the file. You won't need to touch any other `infra/` file.

**Mac/Linux:** you can keep using the same terminal you've been using. Make the scripts runnable:
```
chmod +x infra/*.sh
```

**Windows:** don't try to run `.sh` scripts from PowerShell (even prefixed with `bash`) — many Windows machines have a second, broken `bash.exe` bundled with Windows itself (`C:\Windows\System32\bash.exe`, a stub that tries to launch WSL) that can shadow Git Bash's real one on PATH, causing a `execvpe(/bin/bash) failed` error. Avoid the ambiguity entirely: open the **dedicated Git Bash application** instead — press the Windows key, type `Git Bash`, and open it as its own terminal window (installed automatically alongside Git in Part 2.2). In that window, `cd` to your project using Unix-style path syntax (forward slashes, drive letter lowercased in `/c/...`) — for example, if your folder is `C:\Users\Lenovo\Downloads\files (1)\flipkart_audit_ai`, run:
```bash
cd "/c/Users/Lenovo/Downloads/files (1)/flipkart_audit_ai"
chmod +x infra/*.sh
```
**Every command in the rest of Part 7 below should be run inside this Git Bash window**, exactly as written (no `bash` prefix needed — you're already in a bash shell). Part 7.9 needs your Python venv active — Git Bash can do that too (see the reminder there), so there's no need to switch back to PowerShell at any point in Part 7.

### 7.1 — Create IAM roles (permissions for AWS services to act on your behalf)

```
cd infra
./01_create_iam_roles.sh
```

Creates four roles: one each for Lambda, SageMaker, and ECS (two ECS roles — one for what the container is *allowed to do*, one for what AWS needs to *launch* it). Takes a few seconds.

### 7.2 — Create the S3 bucket and upload training data

```
./02_create_s3_buckets.sh
```

Creates a private, versioned S3 bucket and uploads your three data files into it.

### 7.3 — Create the DynamoDB table

```
./03_create_dynamodb_table.sh
```

This table will hold one row per scored transaction. "Pay per request" billing means you pay only for what you actually read/write — effectively free at this scale.

### 7.4 — Create the SQS queue

```
./04_create_sqs_queue.sh
```

Creates the main queue plus a dead-letter queue (a safety net for messages that fail processing repeatedly).

### 7.5 — Create the two ECR repositories and log Docker in

```
./05_create_ecr_repos.sh
```

**Make sure Docker Desktop is open and running before this step** (Part 2.4) — you'll get a connection error otherwise.

### 7.6 — Build and push the Lambda image

```
./06_build_and_push_lambda_image.sh
```

This builds a Docker image containing your scoring code and pushes it to AWS. First run takes several minutes — downloading base image layers, then installing a small C compiler toolchain (needed as a fallback in case pip can't find a pre-built wheel for a package and has to compile it) — later runs are much faster since Docker caches these layers.

### 7.7 — Build and push the API service image

```
./07_build_and_push_api_image.sh
```

Same idea, for the FastAPI document-classifier/RAG service that will run on ECS. This one takes noticeably longer the first time — it's installing the full production dependency set (including PyTorch and LangChain).

### 7.8 — Store your OpenAI key in AWS

```
./08_create_secrets.sh sk-proj-your-real-openai-key-here
```

Use the same key from Part 1.3. This stores it in AWS Secrets Manager, encrypted — it's never written into your Docker image or visible in the Lambda/ECS console.

*(If you'd rather not connect billing yet, you can pass any placeholder string instead. The `/ask-policy` endpoint just won't return real GPT-4 answers on AWS until you update the secret with a real key later — everything else deploys and works either way.)*

### 7.9 — Train the model on SageMaker

Make sure your Python venv from Part 5.1 is active in this window:
- **Mac/Linux:** `source venv/bin/activate`
- **Windows, in the Git Bash window:** `source venv/Scripts/activate` (note: `Scripts`, not `bin` — Windows venvs use a different folder name even under Git Bash)

Install the extra local package this step needs:
```
pip install sagemaker
```

Then, from the project's **root folder** (not `infra/` — go up one level first):
```
cd ..
python3 infra/09_train_on_sagemaker.py
```

(Windows: use `python` instead of `python3`, same as everywhere else in this guide.)

This provisions a real (billed) `ml.m5.large` training instance, runs `sagemaker_train.py` on it, and shuts the instance down automatically when training finishes — typically 3–6 minutes total, costing roughly $0.02. Watch the output: you're looking for `Validation precision: 0.9...` followed by a `Training complete` message with an S3 path.

### 7.10 — Unpack the trained model into place

```
cd infra
./10_unpack_model_artifacts.sh
```

SageMaker bundles its output as one `model.tar.gz` file; this unpacks it into the individual files your Lambda function expects to find.

### 7.11 — Deploy the Lambda function

```
./11_deploy_lambda.sh
```

Creates the Lambda function from the container image you pushed in 7.6, points it at the model artifacts in S3 and the DynamoDB table, and wires the SQS queue as its trigger.

### 7.12 — Deploy the API service to ECS

```
./12_create_ecs_service.sh
```

This is the longest-running step (several minutes): it creates a load balancer, a target group, an ECS cluster, and a Fargate service, then prints a public URL at the end, e.g.:
```
Your public API URL will be:  http://flipkart-audit-ai-alb-123456789.ap-south-1.elb.amazonaws.com
```
**Save that URL** — you'll use it in Part 8. It takes 2–3 minutes after the script finishes for the service to pass its first health check; if you test immediately and get a connection error, wait a minute and try again.

You have now deployed every piece described in your resume's tech stack for this project, for real, on AWS.

---

## Part 8 — Test the whole thing end to end

### 8.1 — Test the live API service

Using the URL printed at the end of Part 7.12 (**Windows: `curl.exe` not `curl`, and single-quoted JSON bodies — see the note in Part 6.5**):

```
curl.exe http://YOUR-ALB-URL/health
curl.exe -X POST http://YOUR-ALB-URL/classify-clause -H "Content-Type: application/json" -d '{"text": "The vendor must indemnify the company against counterfeit claims."}'
curl.exe -X POST http://YOUR-ALB-URL/ask-policy -H "Content-Type: application/json" -d '{"question": "How long is customer transaction data retained?"}'
```

You can also just paste `http://YOUR-ALB-URL/health` into a normal web browser.

### 8.2 — Test the Lambda anomaly-scoring pipeline

This is the part triggered by a message landing on the SQS queue, so to test it, send a fake transaction message. **Windows PowerShell:** use `Get-Content infra/.queue_url` instead of `$(cat ...)` for reading the saved queue URL, shown below; **Mac/Linux/Git Bash:** use the `$(cat ...)` form.

```
# Mac/Linux/Git Bash:
aws sqs send-message --queue-url $(cat infra/.queue_url) --message-body '{"transaction_id": "TXN_TEST_001", "amount": 95000, "account_age_days": 2, "hour_of_day": 3, "is_weekend": 0, "merchant_category": "Electronics", "payment_mode": "UPI"}' --region YOUR_REGION

# Windows PowerShell:
aws sqs send-message --queue-url (Get-Content infra/.queue_url) --message-body '{"transaction_id": "TXN_TEST_001", "amount": 95000, "account_age_days": 2, "hour_of_day": 3, "is_weekend": 0, "merchant_category": "Electronics", "payment_mode": "UPI"}' --region YOUR_REGION
```

(Replace `YOUR_REGION` with what you set in `infra/00_config.sh`.) This transaction is deliberately suspicious — a large amount, on a 2-day-old account, at 3am — so it should get flagged.

Wait about 10 seconds for Lambda to process it, then check DynamoDB:

```
aws dynamodb get-item --table-name flipkart-audit-ai-transaction-scores --key '{"transaction_id": {"S": "TXN_TEST_001"}}' --region YOUR_REGION
```

You should see the item back with a `risk_score` and `flagged` field. You can also watch it happen live: AWS Console → search **CloudWatch** → **Log groups** → `/aws/lambda/flipkart-audit-ai-anomaly-scorer` → click the most recent log stream to see the function's execution logs.

**If you see the scored result, every piece of the architecture described in your resume is now running for real, on AWS, exactly as you'd explain it to a client.**

---

## Part 9 — Set up CI/CD with GitHub Actions (optional but resume-relevant)

Your repo already includes `.github/workflows/ci.yml`, which currently just runs the Python scripts as a smoke test on every push. To make it actually deploy to AWS automatically:

1. In GitHub, go to your repo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**. Add two secrets: `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`, using the same values from the CSV you downloaded in Part 3.3.

   *(For a real production setup, you'd create a second, more restricted IAM user just for CI/CD rather than reusing your admin user — worth mentioning if a client or interviewer asks about it, even if this demo keeps it simple.)*

2. Extend `.github/workflows/ci.yml` to add build-and-push steps using the `aws-actions/amazon-ecr-login` and `docker/build-push-action` GitHub Actions, then call `aws lambda update-function-code` and `aws ecs update-service --force-new-deployment` — the same commands your `infra/06`, `infra/07`, and `infra/11`/`infra/12` scripts already run locally, just triggered by a `git push` instead of by you.

This is left as a deliberate extension rather than a script to run blindly: CI/CD pipeline design (when to deploy, whether to run tests first, how to roll back) is exactly the kind of judgment call worth being able to talk through in an interview, rather than something to treat as a fixed recipe.

---

## Part 10 — Cost breakdown and cleanup (read this before you close your laptop)

### What's actually costing money while this is deployed

| Resource | Approx. cost |
|---|---|
| Application Load Balancer (Part 7.12) | ~$0.023/hour ≈ **$0.55/day** |
| ECS Fargate task (512 CPU / 1024 MB, always on) | ~$0.02/hour ≈ **$0.48/day** |
| SageMaker training job (Part 7.9) | **~$0.02 one-off** (instance only runs for the training duration) |
| Lambda invocations | Free tier covers 1M requests/month — **effectively $0** at demo scale |
| DynamoDB, SQS, S3, Secrets Manager | Pay-per-use, a few cents/month at this scale |
| **Total if left running** | **roughly $1–1.50/day**, mainly the load balancer + Fargate task |

None of this is dangerous, but it adds up if forgotten for weeks, and there's no reason to pay for it between practice sessions.

### Tear it all down

```
cd infra
./13_cleanup_everything.sh
```

Type `yes` when prompted. It deletes, in order: the ECS service and cluster, the load balancer and target group, the security group, the Lambda function, both SQS queues, the DynamoDB table, both ECR repositories (and every image in them), the S3 bucket (and everything in it), the Secrets Manager secret, and all four IAM roles.

**Check the AWS Billing Console a day or two later** (https://console.aws.amazon.com/billing/home → **Bills**) to confirm charges have stopped — this is good practice generally, not just for this project.

### To run it all again later (e.g. before a client call)

Just re-run Parts 7.1 through 7.12 in order — every script checks whether its resource already exists, so it's safe to run again, and this whole redeploy typically takes 15–20 minutes end to end.

---

## Part 11 — Troubleshooting

**`WSL ... ERROR: CreateProcessCommon:818: execvpe(/bin/bash) failed` when running an infra script on Windows**
You ran `bash infra/...` from PowerShell, and PowerShell resolved `bash` to Windows' own broken WSL stub instead of Git Bash's real one. Don't invoke `bash` from PowerShell at all — open the dedicated **Git Bash** application (Windows key → type "Git Bash") and run the script from inside that window instead, with no `bash` prefix (e.g. `./01_create_iam_roles.sh`). See Part 7.0.

**`Unable to load paramfile file:///tmp/tmp.xxxxxx/....json: [Errno 2] No such file or directory` when running an infra script in Git Bash**
This is a Git-Bash-on-Windows-specific quirk in how paths get passed to the AWS CLI (which is a native Windows program, not a Git-Bash-aware one) — the scripts in this repo already account for it, so if you're seeing this, you're most likely running an older copy. Re-download the latest `flipkart_audit_ai.zip` and re-run the step. (For the curious: it happens because `aws.exe` doesn't understand Git Bash's virtual `/tmp` path, and Git Bash's automatic path translation only fixes up an argument that itself starts with `/` — it doesn't reach inside a `file://...` string to translate the path embedded there.)

**`aws: command not found` / `'aws' is not recognized`**
The AWS CLI isn't installed, or your terminal was opened before installation finished. Close and reopen your terminal (or restart your computer on Windows), then retry Part 2.5's verification step.

**`Unable to locate credentials`**
Run `aws configure` again (Part 3.4) — your access key wasn't saved correctly, or you're in a different terminal/user profile than where you configured it.

**Docker errors like `Cannot connect to the Docker daemon`**
Docker Desktop isn't running. Open the Docker Desktop application and wait for the whale icon to stop animating before retrying.

**`ERROR: could not determine your AWS account ID` from `00_config.sh`**
Same root cause as the credentials error above — run `aws sts get-caller-identity` on its own first; if that fails, fix `aws configure` before touching any `infra/` script.

**SageMaker training job fails with an S3 permissions error**
Usually means `infra/01_create_iam_roles.sh` didn't complete, or `infra/02_create_s3_buckets.sh` wasn't run before `infra/09`. Re-run both in order.

**ECS service stuck with 0 running tasks / tasks keep stopping**
Check **AWS Console → ECS → Clusters → your cluster → Tasks → click the stopped task → "Stopped reason"**. The two most common causes at this stage: (1) the Secrets Manager secret from Part 7.8 doesn't exist — re-run `08_create_secrets.sh`; (2) the container is crashing on startup — check **CloudWatch → Log groups → `/ecs/flipkart-audit-ai-api`** for the actual Python error.

**`/ask-policy` returns an OpenAI authentication error on AWS but worked locally**
The key stored in Secrets Manager (Part 7.8) is a placeholder or has expired. Re-run `./08_create_secrets.sh sk-proj-your-real-key`, then force a fresh deployment: `aws ecs update-service --cluster flipkart-audit-ai-cluster --service flipkart-audit-ai-api-service --force-new-deployment --region YOUR_REGION`.

**Docker build fails during `pip install` with `Unknown compiler(s)`, `NumPy requires GCC >= 9.3`, or `error: metadata-generation-failed` (Part 7.6 or 7.7)**
pip couldn't find a pre-built wheel for one of the packages (usually numpy) on that exact platform and tried to compile it from source. Either the base image had no C compiler at all, or (for `Dockerfile.lambda` specifically) had one too old for what modern numpy requires — Amazon Linux 2's stock GCC is 7.3.1, well below numpy's minimum of 9.3. This repo's Dockerfiles already account for both: the Lambda image runs on the newer Amazon Linux 2023 (via the `python:3.12` base image), which ships a modern enough glibc/compiler that this doesn't come up, and the other two Dockerfiles install a build toolchain as a fallback. If you're hitting either error, you're most likely running an older copy — re-download the latest `flipkart_audit_ai.zip` and re-run the build.

**`spacy` model download fails**
Your network is blocking the default download command. Use the direct wheel-install fallback command shown in Part 5.3.

**Everything seems to work but you're not sure if you're being charged**
AWS Console → search **Billing** → **Bills** shows real-time (well, ~24-hour-delayed) cost broken down by service. Check it any time you're unsure.

**You've tried the fix above and you're still stuck**
Copy the exact error message and search for it alongside "AWS" — for AWS-specific errors, the AWS documentation and re:Post community (https://repost.aws) are more reliable than general search results, since AWS error messages and service behavior change fairly often.

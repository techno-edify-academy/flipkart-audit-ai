"""
Real RAG (Retrieval-Augmented Generation) pipeline using LangChain, OpenAI
embeddings, GPT-4, and a FAISS vector store.

This REPLACES the TF-IDF/SVD embeddings + template-answer function used in
src/rag_policy_assistant.py. Same pipeline shape (embed docs -> index in
FAISS -> retrieve top-k -> generate grounded answer) - this is the real
implementation the resume bullet refers to.

Requires:
  - OPENAI_API_KEY environment variable set to a valid key with billing
    enabled (see Part 6 of the deployment guide).
  - pip install -r requirements-prod.txt

If OPENAI_API_KEY is not set, this module automatically falls back to the
sandbox-safe extractive method so the rest of the pipeline keeps working
during local development without a key.

Run:
    export OPENAI_API_KEY="sk-..."
    python3 src/production/llm_rag.py
"""
import os
import json

USE_REAL_LLM = bool(os.environ.get("OPENAI_API_KEY"))

if USE_REAL_LLM:
    from langchain_openai import OpenAIEmbeddings, ChatOpenAI
    from langchain_community.vectorstores import FAISS as LC_FAISS
    from langchain.chains import RetrievalQA
    from langchain_core.prompts import PromptTemplate


PROMPT_TEMPLATE = """You are a compliance policy assistant for an e-commerce audit team.
Answer ONLY using the context below. If the answer isn't in the context, say you don't know.
Always cite the document title you drew the answer from.

CONTEXT:
{context}

QUESTION: {question}

ANSWER:"""


def build_real_rag_chain(policy_docs: list[dict]):
    """Builds a LangChain RetrievalQA chain backed by a real FAISS + OpenAI embeddings index."""
    texts = [d["text"] for d in policy_docs]
    metadatas = [{"doc_id": d["doc_id"], "title": d["title"]} for d in policy_docs]

    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    vectorstore = LC_FAISS.from_texts(texts, embeddings, metadatas=metadatas)

    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    prompt = PromptTemplate(template=PROMPT_TEMPLATE, input_variables=["context", "question"])

    qa_chain = RetrievalQA.from_chain_type(
        llm=llm,
        retriever=vectorstore.as_retriever(search_kwargs={"k": 2}),
        chain_type_kwargs={"prompt": prompt},
        return_source_documents=True,
    )
    return qa_chain


def answer_query(query: str, policy_docs: list[dict]) -> dict:
    if USE_REAL_LLM:
        chain = build_real_rag_chain(policy_docs)
        result = chain.invoke({"query": query})
        sources = [d.metadata["title"] for d in result["source_documents"]]
        return {"answer": result["result"], "sources": sources, "mode": "real-gpt4"}

    # Fallback used automatically when no OPENAI_API_KEY is set (e.g. this sandbox,
    # or a laptop during development before billing is configured).
    from rag_policy_assistant import build_embeddings, embed_query, call_llm
    import faiss
    import numpy as np

    texts = [d["text"] for d in policy_docs]
    embeddings, vectorizer, svd = build_embeddings(texts)
    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)
    q_vec = embed_query(query, vectorizer, svd)
    _, indices = index.search(q_vec, k=2)
    retrieved = [policy_docs[i] for i in indices[0]]
    response = call_llm(query, retrieved)
    return {"answer": response["answer"], "sources": [d["title"] for d in retrieved], "mode": "fallback-extractive"}


if __name__ == "__main__":
    with open("data/policy_documents.json") as f:
        docs = json.load(f)

    print(f"Mode: {'REAL GPT-4 + OpenAI embeddings' if USE_REAL_LLM else 'FALLBACK (no OPENAI_API_KEY set)'}\n")

    for query in [
        "What is the settlement cycle for disputed transactions?",
        "How long is customer transaction data retained?",
    ]:
        result = answer_query(query, docs)
        print(f"Q: {query}")
        print(f"A: {result['answer']}")
        print(f"   sources: {result['sources']}  (mode: {result['mode']})\n")

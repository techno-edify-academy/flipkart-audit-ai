"""
Real RAG (Retrieval-Augmented Generation) pipeline using LangChain, OpenAI
embeddings, GPT-4, and a FAISS vector store.

This REPLACES the TF-IDF/SVD embeddings + template-answer function used in
src/rag_policy_assistant.py. Same pipeline shape (embed docs -> index in
FAISS -> retrieve top-k -> generate grounded answer) - this is the real
implementation the resume bullet refers to.

Built with LangChain's modern LCEL ("LangChain Expression Language")
composition style (retriever | prompt | llm, piped together), not the older
langchain.chains.RetrievalQA class - that class was removed from the
langchain package in LangChain 1.0 (mid-2025). If you're reading this in a
future LangChain version and something here has changed again: that's
normal for this ecosystem, not a sign this code is wrong - LangChain's API
has broken backward compatibility several times. Check
https://python.langchain.com/docs/versions/ for what changed.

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
    from langchain_core.prompts import PromptTemplate
    from langchain_core.runnables import RunnablePassthrough
    from langchain_core.output_parsers import StrOutputParser


PROMPT_TEMPLATE = """You are a compliance policy assistant for an e-commerce audit team.
Answer ONLY using the context below. If the answer isn't in the context, say you don't know.
Always cite the document title you drew the answer from.

CONTEXT:
{context}

QUESTION: {question}

ANSWER:"""


def _format_docs(docs) -> str:
    return "\n".join(f"- [{d.metadata['title']}] {d.page_content}" for d in docs)


def build_real_rag_chain(policy_docs: list[dict]):
    """
    Builds an LCEL RAG chain backed by a real FAISS + OpenAI embeddings
    index. Returns (chain, retriever) - the retriever is returned
    separately so callers can also fetch which documents were used as
    sources (the chain itself only returns the final answer text).
    """
    texts = [d["text"] for d in policy_docs]
    metadatas = [{"doc_id": d["doc_id"], "title": d["title"]} for d in policy_docs]

    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    vectorstore = LC_FAISS.from_texts(texts, embeddings, metadatas=metadatas)
    retriever = vectorstore.as_retriever(search_kwargs={"k": 2})

    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    prompt = PromptTemplate(template=PROMPT_TEMPLATE, input_variables=["context", "question"])

    chain = (
        {"context": retriever | _format_docs, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )
    return chain, retriever


def answer_query(query: str, policy_docs: list[dict]) -> dict:
    if USE_REAL_LLM:
        chain, retriever = build_real_rag_chain(policy_docs)
        answer = chain.invoke(query)
        sources = [d.metadata["title"] for d in retriever.invoke(query)]
        return {"answer": answer, "sources": sources, "mode": "real-gpt4"}

    # Fallback used automatically when no OPENAI_API_KEY is set (e.g. this sandbox,
    # or a laptop during development before billing is configured).
    # rag_policy_assistant.py lives one directory up (src/), not next to this
    # file (src/production/) - add it to sys.path so the import resolves
    # regardless of which directory this script is run from.
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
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

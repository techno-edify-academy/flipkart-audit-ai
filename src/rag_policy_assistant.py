"""
RAG (Retrieval-Augmented Generation) policy assistant for the Flipkart
audit-automation demo.

Mirrors the resume bullets:
  "Built a RAG system using LangChain and OpenAI GPT-4 to enable natural
   language querying of compliance policies; integrated FAISS vector store
   for semantic search over 50,000+ policy documents."
  "Deployed LLM-based prompt engineering workflows for automated
   summarisation of audit findings, reducing analyst review time by 60%."

Sandbox note:
  This sandbox has no network route to api.openai.com or the Hugging Face
  Hub, so two substitutions are made below and clearly marked:
    1. Embeddings: TF-IDF vectors (reduced with SVD) stand in for OpenAI /
       sentence-transformer embeddings. The retrieval mechanics (FAISS
       nearest-neighbour search) are identical either way.
    2. Generation: `call_llm()` is a template-based extractive summarizer
       standing in for a real GPT-4 call. Swap in the real call (shown
       commented below) once you have an API key.

  --- Real LangChain + OpenAI wiring (for reference, not executed here) ---
  from langchain_openai import OpenAIEmbeddings, ChatOpenAI
  from langchain_community.vectorstores import FAISS as LC_FAISS
  from langchain.chains import RetrievalQA

  embeddings = OpenAIEmbeddings()
  vectorstore = LC_FAISS.from_texts(doc_texts, embeddings)
  llm = ChatOpenAI(model="gpt-4", temperature=0)
  qa_chain = RetrievalQA.from_chain_type(llm=llm, retriever=vectorstore.as_retriever())
  answer = qa_chain.run("What is the settlement cycle for disputed transactions?")
  ----------------------------------------------------------------------------

Run:
    python3 data/generate_data.py
    python3 src/rag_policy_assistant.py
"""
import json
import numpy as np
import faiss
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD


EMBED_DIM = 64


def build_embeddings(texts):
    """TF-IDF -> SVD as a lightweight, locally-computed embedding stand-in."""
    vectorizer = TfidfVectorizer(stop_words="english")
    tfidf = vectorizer.fit_transform(texts)
    svd = TruncatedSVD(n_components=min(EMBED_DIM, tfidf.shape[1] - 1), random_state=42)
    embeddings = svd.fit_transform(tfidf).astype("float32")
    # normalise so inner-product search behaves like cosine similarity
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norms[norms == 0] = 1
    embeddings = embeddings / norms
    return embeddings, vectorizer, svd


def embed_query(query, vectorizer, svd):
    vec = svd.transform(vectorizer.transform([query])).astype("float32")
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec


def call_llm(query, retrieved_chunks):
    """
    Stand-in for a GPT-4 call: an extractive template that composes an
    answer from the top-k retrieved chunks. Swap this function's body for a
    real `openai.chat.completions.create(...)` or
    `ChatOpenAI().invoke(...)` call in production - the rest of the RAG
    pipeline (retrieval, prompt assembly) does not need to change.
    """
    context = "\n".join(f"- [{c['title']}] {c['text']}" for c in retrieved_chunks)
    top = retrieved_chunks[0]
    answer = (
        f"Based on the most relevant policy document (\"{top['title']}\"): "
        f"{top['text'].split('.')[0]}."
    )
    return {
        "answer": answer,
        "prompt_sent_to_llm": (
            "SYSTEM: You are a compliance policy assistant. Answer only using the "
            "provided context. Cite the document title.\n\n"
            f"CONTEXT:\n{context}\n\nQUESTION: {query}"
        )
    }


def main():
    with open("data/policy_documents.json") as f:
        docs = json.load(f)

    texts = [d["text"] for d in docs]
    embeddings, vectorizer, svd = build_embeddings(texts)

    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)

    queries = [
        "What is the settlement cycle for disputed transactions?",
        "How long is customer transaction data retained?",
        "What happens when a transaction is flagged as high risk?",
    ]

    results_log = []
    for query in queries:
        q_vec = embed_query(query, vectorizer, svd)
        scores, indices = index.search(q_vec, k=2)
        retrieved = [docs[i] for i in indices[0]]

        response = call_llm(query, retrieved)

        print(f"Q: {query}")
        print(f"   Retrieved: {[d['doc_id'] + ' - ' + d['title'] for d in retrieved]}")
        print(f"   A: {response['answer']}\n")

        results_log.append({
            "query": query,
            "retrieved_doc_ids": [d["doc_id"] for d in retrieved],
            "similarity_scores": [round(float(s), 4) for s in scores[0]],
            "answer": response["answer"],
        })

    with open("data/rag_demo_output.json", "w") as f:
        json.dump(results_log, f, indent=2)
    print("Results written to data/rag_demo_output.json")


if __name__ == "__main__":
    main()

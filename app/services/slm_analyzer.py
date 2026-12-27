"""
slm_analyzer.py

Small Language Model (SLM) analyzer and Explainable AI (XAI) service for RegOps AI.
Uses google/flan-t5-small for local reasoning (rationale, complexity, checklist)
and BAAI/bge-base-en-v1.5 embeddings for mathematical sentence attribution.
"""
import os
import re
import numpy as np
import httpx
from app.embeddings.embedder import get_model

# Ollama settings
OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
OLLAMA_MODEL = "gemma2:2b"

# Lazy loaded SLM components
_tokenizer = None
_model = None
_slm_loaded = False


def query_ollama(prompt: str, max_length: int = 250) -> str | None:
    try:
        # Run a quick check with short timeout to query Ollama locally
        response = httpx.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "num_predict": max_length,
                    "temperature": 0.3
                }
            },
            timeout=10.0
        )
        if response.status_code == 200:
            return response.json().get("response", "").strip()
    except Exception as e:
        # Silently fail and fall back to local HuggingFace or templates
        pass
    return None


def query_api_llm(prompt: str, max_length: int = 250) -> tuple[str, str] | None:
    """Queries Cloud-based APIs (Gemini or Groq) unless LOCAL_ONLY=true is set."""
    if os.environ.get("LOCAL_ONLY", "false").strip().lower() == "true":
        return None
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    groq_key = os.environ.get("GROQ_API_KEY", "").strip()

    # 1. Try Gemini API first (Google's gemini-1.5-flash model)
    if gemini_key and gemini_key not in ("mock_key", "your_gemini_api_key_here"):
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={gemini_key}"
            headers = {"Content-Type": "application/json"}
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "maxOutputTokens": max_length,
                    "temperature": 0.3
                }
            }
            response = httpx.post(url, headers=headers, json=payload, timeout=15.0)
            if response.status_code == 200:
                data = response.json()
                candidates = data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    if parts:
                        text = parts[0].get("text", "").strip()
                        if text:
                            return text, "cloud:gemini-1.5-flash"
        except Exception as e:
            print(f"[API LLM WARNING] Gemini API call failed: {e}")

    # 2. Try Groq API as backup
    if groq_key and groq_key not in ("mock_key", "your_groq_api_key_here"):
        try:
            groq_model = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
            url = "https://api.groq.com/openai/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {groq_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": groq_model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_length,
                "temperature": 0.3
            }
            response = httpx.post(url, headers=headers, json=payload, timeout=15.0)
            if response.status_code == 200:
                data = response.json()
                choices = data.get("choices", [])
                if choices:
                    text = choices[0].get("message", {}).get("content", "").strip()
                    if text:
                        return text, f"cloud:groq:{groq_model}"
        except Exception as e:
            print(f"[API LLM WARNING] Groq API call failed: {e}")

    return None


def load_slm():
    global _tokenizer, _model, _slm_loaded
    if _slm_loaded:
        return True
    try:
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        model_name = "google/flan-t5-small"
        print(f"[SLM] Loading local small language model: {model_name}...")
        _tokenizer = AutoTokenizer.from_pretrained(model_name)
        _model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
        _slm_loaded = True
        print("[SLM] Small Language Model loaded successfully.")
        return True
    except Exception as e:
        print(f"[SLM WARNING] Could not load local SLM: {e}. Using intelligent templates fallback.")
        return False


def analyze_text_with_provider(prompt: str, max_length: int = 150) -> tuple[str, str]:
    """Run generation and return (text, provider_label) for transparent data-residency reporting."""
    # 1. Try Cloud-based LLM API (Gemini / Groq) unless LOCAL_ONLY=true
    api_res = query_api_llm(prompt, max_length)
    if api_res:
        text, provider = api_res
        print(f"[SLM] Generated response using {provider}")
        return text, provider

    # 2. Try Ollama (local)
    ollama_res = query_ollama(prompt, max_length)
    if ollama_res:
        provider = f"local:ollama:{OLLAMA_MODEL}"
        print(f"[SLM] Generated response using {provider}")
        return ollama_res, provider

    # 3. Fallback to local Transformers (FLAN-T5-small)
    if not load_slm():
        return "", "heuristic-fallback"
    try:
        inputs = _tokenizer(prompt, return_tensors="pt")
        outputs = _model.generate(**inputs, max_new_tokens=max_length, temperature=0.3)
        return _tokenizer.decode(outputs[0], skip_special_tokens=True), "local:flan-t5-small"
    except Exception as e:
        print(f"[SLM ERROR] Inference failed: {e}")
        return "", "heuristic-fallback"


def analyze_text(prompt: str, max_length: int = 150) -> str:
    text, _ = analyze_text_with_provider(prompt, max_length)
    return text


def get_explainable_attribution(clause_text: str, obligation_text: str) -> dict:
    """
    Explainable AI (XAI): Splits the raw clause into individual sentences,
    computes embedding-based similarity against the obligation, and identifies
    the exact triggering sentence in the regulatory document.
    """
    # Split text into sentences
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', clause_text) if s.strip()]
    if not sentences:
        return {
            "trigger_sentence": clause_text,
            "score": 1.0,
            "sentence_index": 0,
            "sentences": [{"text": clause_text, "score": 1.0}]
        }

    try:
        # Embed sentences using loaded SentenceTransformer model
        embedder = get_model()
        clause_embeddings = embedder.encode(sentences)
        ob_embedding = embedder.encode([obligation_text])[0]

        # Calculate cosine similarities
        dots = np.dot(clause_embeddings, ob_embedding)
        norms = np.linalg.norm(clause_embeddings, axis=1) * np.linalg.norm(ob_embedding)
        similarities = dots / (norms + 1e-9)

        best_idx = int(np.argmax(similarities))
        return {
            "trigger_sentence": sentences[best_idx],
            "score": float(similarities[best_idx]),
            "sentence_index": best_idx,
            "sentences": [
                {"text": s, "score": max(0.0, float(sim))}
                for s, sim in zip(sentences, similarities)
            ]
        }
    except Exception as e:
        print(f"[XAI ERROR] Attribution computation failed: {e}")
        return {
            "trigger_sentence": clause_text,
            "score": 0.5,
            "sentence_index": 0,
            "sentences": [{"text": clause_text, "score": 0.5}]
        }


def run_slm_analysis(clause_text: str, obligation_text: str) -> dict:
    """
    Runs local SLM and semantic attribution on the given obligation and clause.
    Guarantees response by falling back to rule-based template outcomes on error.
    """
    # 1. Run XAI Sentence Attribution
    attribution = get_explainable_attribution(clause_text, obligation_text)

    # Pre-checks for fallbacks
    frequency = "one-time"
    for freq in ["daily", "weekly", "monthly", "quarterly", "half-yearly", "annual"]:
        if freq in obligation_text.lower():
            frequency = freq
            break

    # Rationale Prompt
    rationale_prompt = (
        f"Answer the query based on context.\n"
        f"Context: {clause_text}\n"
        f"Obligation: {obligation_text}\n"
        f"Query: Why is this obligation required for compliance? Summarize in one short sentence."
    )
    rationale, provider = analyze_text_with_provider(rationale_prompt, max_length=80)

    # Complexity Prompt
    complexity_prompt = (
        f"Evaluate implementation difficulty for this obligation: {obligation_text}\n"
        f"Output format: [Complexity level] because [brief explanation]\n"
        f"Query: Give the rating as Low, Medium or High and why."
    )
    complexity_full, _ = analyze_text_with_provider(complexity_prompt, max_length=60)

    # Checklist Prompt
    checklist_prompt = (
        f"Obligation: {obligation_text}\n"
        f"Query: List 3 short, concrete operational actions required to fulfill this obligation. Formatted as: 1. Action, 2. Action, 3. Action."
    )
    checklist_text, _ = analyze_text_with_provider(checklist_prompt, max_length=120)

    # Fallbacks if SLM isn't installed or failed
    if not rationale:
        rationale = f"This obligation ensures compliance with SEBI's mandate regarding: {obligation_text[:80]}..."
    
    complexity = "Medium"
    complexity_explanation = complexity_full
    if not complexity_full:
        # Rule-based heuristic
        if frequency in ["daily", "monthly"]:
            complexity = "Medium"
            complexity_explanation = "Medium because the frequency requires ongoing regular operational tracking and audit trails."
        elif frequency in ["quarterly", "half-yearly", "annual"]:
            complexity = "High"
            complexity_explanation = "High because it involves complex reports, structural audit reports, and multi-department sign-offs."
        else:
            complexity = "Low"
            complexity_explanation = "Low because it is a standard one-time policy implementation or appointment task."
    else:
        if "low" in complexity_full.lower():
            complexity = "Low"
        elif "high" in complexity_full.lower():
            complexity = "High"

    steps = []
    if checklist_text:
        # Split by number list patterns (e.g. 1. or 1) or 1-)
        parts = [p.strip() for p in re.split(r'(?:\r?\n)?\d+[\.\)-]\s*', checklist_text) if p.strip()]
        # If the first part ends with a colon or looks like an introduction, discard it
        if parts:
            first = parts[0].lower()
            if parts[0].endswith(":") or "here are" in first or "checklist" in first or len(parts[0]) > 120:
                parts = parts[1:]
            steps = parts

    if not steps or len(steps) < 2:
        # Dynamic fallback checklist based on task details
        steps = [
            f"Establish standard operating procedures (SOP) for {frequency} fulfillment.",
            f"Configure system-wide monitoring controls and collect required {frequency} evidence.",
            f"Review files and submit evidence to the compliance officer for regulatory audit logging."
        ]

    return {
        "rationale": rationale,
        "complexity": complexity,
        "complexity_explanation": complexity_explanation,
        "key_actions": steps[:3],
        "attribution": attribution,
        "provider": provider,
    }


def query_copilot(query: str) -> dict:
    """
    RAG (Retrieval-Augmented Generation) engine: Embeds the user query,
    retrieves matching chunks from Qdrant, and runs gemma2:2b via Ollama
    to generate an answer complete with source citations.
    """
    from app.embeddings.embedder import embed_texts
    from app.embeddings.qdrant_client import get_client, search as qdrant_search

    # 1. Embed user query text
    try:
        query_vector = embed_texts([query])[0]
    except Exception as e:
        print(f"[COPILOT ERROR] Query embedding failed: {e}")
        return {
            "answer": "Failed to process query embeddings locally. Please ensure the embeddings model is loaded.",
            "sources": []
        }

    # 2. Search Qdrant vector database
    results = []
    has_circulars = True
    try:
        client = get_client()
        collections = [c.name for c in client.get_collections().collections]
        if "circular_clauses" in collections:
            results = qdrant_search(client, query_vector, limit=3)
        else:
            has_circulars = False
    except Exception as e:
        print(f"[COPILOT ERROR] Qdrant search failed: {e}")
        has_circulars = False

    # 3. Build text context and citations list
    if not has_circulars or not results:
        return {
            "answer": "No SEBI circulars have been uploaded or processed yet. Please go to the 'Upload' tab, upload a circular PDF, and wait for analysis extraction to complete before querying the copilot.",
            "sources": []
        }

    context_text = ""
    sources = []
    for idx, r in enumerate(results):
        txt = r.get("text", "")
        score = r.get("score", 0.0)
        payload = r.get("payload", {})
        circular_id = payload.get("circular_id", "SEBI Circular")
        
        context_text += f"Source [{idx+1}] ({circular_id}): {txt}\n\n"
        sources.append({
            "index": idx + 1,
            "text": txt,
            "score": float(score),
            "circular_id": circular_id
        })

    if not context_text:
        context_text = "No relevant SEBI circular context found in database."

    # 4. Construct instruction-tuned prompt for Gemma 2
    prompt = (
        "You are 'RegOps Copilot', a helpful AI compliance assistant specializing in SEBI regulations.\n"
        "Answer the user query based strictly on the provided Context. Be professional, direct, and refer to sources (e.g. Source [1]) if relevant. Keep it short (max 2-3 sentences).\n\n"
        f"Context:\n{context_text}\n"
        f"Query: {query}\n"
        "Answer:"
    )

    # 5. Run inference with transparent provider metadata
    answer, provider = analyze_text_with_provider(prompt, max_length=250)
    if not answer:
        answer = "I was unable to compile a model response. Configure GEMINI_API_KEY/GROQ_API_KEY or start Ollama locally."

    return {
        "answer": answer,
        "sources": sources,
        "provider": provider,
        "local_only": os.environ.get("LOCAL_ONLY", "false").strip().lower() == "true",
    }

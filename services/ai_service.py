"""
NoteVault Groq AI Service
Powers intelligent academic features:
1. Note Summarization (Executive summary, core concepts, formulas)
2. Interactive Study Flashcards Generation
3. Key Topic Extraction
4. Academic Syllabus & Note Verification (Content relevance check)
"""

import json
import os
import re
import pymupdf as fitz
from dotenv import load_dotenv

load_dotenv()

GROQ_DEFAULT_MODEL = "llama-3.3-70b-versatile"
FAST_GROQ_MODEL = "llama-3.1-8b-instant"


def get_groq_client():
    """Retrieve an authenticated Groq client if API key is present."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key.strip() == "":
        return None
    try:
        from groq import Groq
        return Groq(api_key=api_key.strip())
    except Exception:
        return None


def extract_text_from_pdf(pdf_full_path, max_pages=10, max_chars=8000):
    """Safely extract readable text from a PDF file using PyMuPDF."""
    if not os.path.exists(pdf_full_path):
        return ""

    try:
        doc = fitz.open(pdf_full_path)
        extracted = []
        pages_to_read = min(len(doc), max_pages)

        for page_idx in range(pages_to_read):
            page_text = doc[page_idx].get_text("text")
            if page_text:
                extracted.append(page_text)

        full_text = "\n".join(extracted).strip()
        doc.close()

        # Clean excess whitespace
        cleaned = re.sub(r"\s+", " ", full_text)
        return cleaned[:max_chars]
    except Exception as exc:
        print(f"Error extracting PDF text: {exc}")
        return ""


def summarize_note_with_groq(pdf_text, note_title):
    """Generate a high-yield academic summary using Groq."""
    client = get_groq_client()
    if not client:
        return {
            "success": False,
            "error": "Groq API key is not configured. Add GROQ_API_KEY to your .env file to enable AI summaries.",
        }

    if not pdf_text or len(pdf_text) < 50:
        return {
            "success": False,
            "error": "The PDF does not contain sufficient extractable text for AI summarization.",
        }

    prompt = f"""You are a senior engineering professor at Rajarajeshwari College of Engineering (RRCE).
Analyze these academic notes titled '{note_title}'.
Provide a structured, student-friendly revision guide in markdown:

### 📌 Overview
(2-3 sentences explaining what this document teaches)

### 🔑 Key Concepts & Definitions
(4-6 essential concepts in clear bullet points)

### 📐 Important Formulas / Principles / Algorithms
(Highlight any formulas, equations, or key algorithms discussed)

### 💡 Exam Tips & Key Takeaways
(2-3 practical exam focus points for RRCE students)

Document Text:
\"\"\"{pdf_text}\"\"\"
"""

    try:
        response = client.chat.completions.create(
            model=GROQ_DEFAULT_MODEL,
            messages=[
                {"role": "system", "content": "You are an expert engineering academic mentor specializing in VTU/RRCE curriculum."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=900,
        )

        summary_text = response.choices[0].message.content
        return {
            "success": True,
            "summary": summary_text,
            "model_used": GROQ_DEFAULT_MODEL,
        }
    except Exception as exc:
        return {"success": False, "error": f"Groq AI error: {str(exc)}"}


def generate_flashcards_with_groq(pdf_text, note_title, count=6):
    """Generate study flashcards (Question & Answer pairs) in JSON format."""
    client = get_groq_client()
    if not client:
        return {
            "success": False,
            "error": "Groq API key is not configured. Add GROQ_API_KEY to your .env file to enable AI flashcards.",
        }

    if not pdf_text or len(pdf_text) < 50:
        return {
            "success": False,
            "error": "The PDF does not contain sufficient extractable text to generate flashcards.",
        }

    prompt = f"""You are an educational AI assistant for engineering students.
Based on the following notes titled '{note_title}', create {count} high-yield revision flashcards.
Each flashcard must have a concise 'question' and a clear, accurate 'answer'.

Return ONLY valid JSON format with a list of objects, without any other markdown fences or commentary:
[
  {{"question": "What is ...?", "answer": "..."}},
  {{"question": "How does ... work?", "answer": "..."}}
]

Document Text:
\"\"\"{pdf_text}\"\"\"
"""

    try:
        response = client.chat.completions.create(
            model=FAST_GROQ_MODEL,
            messages=[
                {"role": "system", "content": "You are a JSON-only generating assistant for engineering flashcards."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=800,
        )

        raw_content = response.choices[0].message.content.strip()
        # Clean markdown code blocks if wrapped
        if raw_content.startswith("```"):
            raw_content = re.sub(r"^```(?:json)?", "", raw_content)
            raw_content = re.sub(r"```$", "", raw_content).strip()

        flashcards = json.loads(raw_content)
        return {
            "success": True,
            "flashcards": flashcards,
            "count": len(flashcards),
        }
    except Exception as exc:
        return {"success": False, "error": f"Failed to generate flashcards: {str(exc)}"}


def verify_note_with_groq(pdf_text, note_title, subject_name, module_title):
    """Verify if the uploaded PDF matches the claimed subject and module syllabus."""
    client = get_groq_client()
    if not client:
        return {
            "success": False,
            "error": "Groq API key not configured.",
        }

    prompt = f"""You are an academic curriculum reviewer for RRCE Engineering.
A student uploaded a document with the following metadata:
- Claimed Subject: {subject_name}
- Claimed Module: {module_title}
- Claimed Title: {note_title}

Inspect the first extract of the document text and evaluate if it actually corresponds to the claimed topic.

Respond ONLY with valid JSON:
{{
  "is_relevant": true or false,
  "confidence_score": integer between 0 and 100,
  "verdict": "Verified Match" or "Partially Relevant" or "Mismatch",
  "reason": "1-2 sentence explanation of your evaluation."
}}

Document Text Sample:
\"\"\"{pdf_text[:3000]}\"\"\"
"""

    try:
        response = client.chat.completions.create(
            model=FAST_GROQ_MODEL,
            messages=[
                {"role": "system", "content": "You are a curriculum verification AI that responds only in strict JSON."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=300,
        )

        raw_content = response.choices[0].message.content.strip()
        if raw_content.startswith("```"):
            raw_content = re.sub(r"^```(?:json)?", "", raw_content)
            raw_content = re.sub(r"```$", "", raw_content).strip()

        verification_result = json.loads(raw_content)
        return {
            "success": True,
            "verification": verification_result,
        }
    except Exception as exc:
        return {"success": False, "error": f"Verification failed: {str(exc)}"}

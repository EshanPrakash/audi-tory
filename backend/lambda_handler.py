import json
import base64
import tempfile
import os
from pipeline import run_pipeline, recommend_settings, extract_text_from_pdf, PODCAST_TONE_INSTRUCTIONS

VALID_VOICES = {'Matthew', 'Joanna', 'Ruth', 'Stephen'}
MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_TEXT_CHARS = 50_000


def handler(event, context):
    try:
        body = json.loads(event.get("body", "{}"))

        action = body.get("action", "generate")
        style = body.get("style", "concepts")
        length = body.get("length", "short")
        voice = body.get("voice", "Matthew")
        tone = body.get("tone", "personable")

        notes = _extract_notes(body)

        if action == "recommend":
            return _response(200, recommend_settings(notes))

        if voice not in VALID_VOICES:
            return _response(400, {"error": f"Invalid voice. Choose from: {sorted(VALID_VOICES)}"})
        if style == "podcast" and tone not in PODCAST_TONE_INSTRUCTIONS:
            return _response(400, {"error": f"Invalid tone. Choose from: {sorted(PODCAST_TONE_INSTRUCTIONS)}"})

        result = run_pipeline(notes, style, length, voice, tone)
        return _response(200, {"url": result["url"], "script": result["script"]})

    except ValueError as e:
        return _response(400, {"error": str(e)})
    except Exception as e:
        print(f"Internal error: {e}")
        return _response(500, {"error": "An error occurred. Please try again."})


def _extract_notes(body: dict) -> str:
    """Pulls plain-text notes out of the request body, decoding + extracting a PDF if one was sent."""
    pdf_b64 = body.get("pdf")
    notes = body.get("notes")

    if pdf_b64:
        try:
            pdf_bytes = base64.b64decode(pdf_b64)
        except Exception:
            raise ValueError("Invalid base64 PDF data.")
        if len(pdf_bytes) > MAX_PDF_BYTES:
            raise ValueError("PDF must be under 5MB.")
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(pdf_bytes)
            tmp_path = tmp.name
        try:
            notes = extract_text_from_pdf(tmp_path)
        finally:
            os.remove(tmp_path)
        if len(notes) > MAX_TEXT_CHARS:
            raise ValueError(f"PDF contains too much text (>{MAX_TEXT_CHARS} chars). Use a shorter document.")
        return notes

    if notes:
        if len(notes) > MAX_TEXT_CHARS:
            raise ValueError(f"Notes must be under {MAX_TEXT_CHARS} characters.")
        return notes

    raise ValueError("Provide either 'pdf' (base64) or 'notes' (text).")


def _response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body),
    }

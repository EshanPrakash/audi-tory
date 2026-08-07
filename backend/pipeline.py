from dotenv import load_dotenv
import os
import json
import time
import boto3

load_dotenv()

AWS_REGION = os.getenv("AWS_REGION")
BUCKET = os.getenv("S3_BUCKET")
MODEL_ID = os.getenv("BEDROCK_MODEL_ID")

s3 = boto3.client("s3", region_name=AWS_REGION)
bedrock = boto3.client("bedrock-runtime", region_name=AWS_REGION)
polly = boto3.client("polly", region_name=AWS_REGION)

PODCAST_CONTENT_DISCIPLINE = (
    "Expand only on what's needed to explain the material clearly, using context, examples, and analogies "
    "grounded in the notes. Do not add tangential meta-commentary, editorializing asides, or filler remarks "
    "that go beyond explaining the content itself — tone should change the phrasing and register, not the "
    "substance or scope of what's covered."
)

PODCAST_TONE_INSTRUCTIONS = {
    "personable": (
        "Transform these notes into a natural, conversational podcast script. "
        "Write as if one person is casually explaining the topic to a friend. "
        f"Add flow between points and make it engaging. {PODCAST_CONTENT_DISCIPLINE}"
    ),
    "dry": (
        "Transform these notes into a natural, flowing narrated script, like a polished educational podcast "
        "segment. Present the material in a precise, well-paced tone. Avoid personification and dramatic "
        "metaphor — prefer neutral, technical phrasing (say 'gravitational collapse becomes irreversible', "
        "not 'gravity claims victory'). Do not address the listener directly — avoid 'you', 'we', 'let's', "
        "rhetorical questions aimed at the audience, or casual filler like 'so basically' or 'you know'. "
        f"Add flow between points, but keep delivery restrained and informative. {PODCAST_CONTENT_DISCIPLINE}"
    ),
}

STYLE_INSTRUCTIONS = {
    "podcast": PODCAST_TONE_INSTRUCTIONS["personable"],
    "readback": (
        "Read back these notes clearly and faithfully. "
        "Do not add extra commentary or expand beyond what is written. "
        "Preserve the original meaning and order of the notes."
    ),
    "concepts": (
        "Identify the core concepts in these notes and explain each one in depth. "
        "Start with 'These notes cover the following core concepts:' and then go through each concept by name, "
        "followed by a thorough explanation of what it is, how it works, and why it matters. "
        "Do not cover anything outside of the core concepts, but for each concept go as deep as needed."
    ),
}

LENGTH_INSTRUCTIONS = {
    "short": "Write approximately 200 words. Cover only the most essential points.",
    "medium": (
        "Write approximately 800 words. "
        "Do not just restate the notes — actively expand on them. "
        "Add context, real-world examples, and analogies to reach the word count."
    ),
    "long": (
        "Write approximately 1800 words. "
        "Go deep. Elaborate extensively on every point, add examples, counterpoints, historical context, and analogies. "
        "Use the notes as a starting point, not a ceiling — the output should be significantly longer than the input."
    ),
    "extra_long": (
        "Write approximately 3000 words. "
        "This is for dense source material — go further than a standard deep dive. Elaborate extensively on every point, "
        "add examples, counterpoints, historical context, analogies, and nuance. "
        "Use the notes as a springboard, not a ceiling — the output should be substantially longer and richer than the input."
    ),
}

CONCEPTS_LENGTH_INSTRUCTIONS = {
    "short": "Always start by listing all the concepts upfront as instructed. Then for each concept, write one to two sentences — just the essential definition, nothing more.",
    "medium": "Always start by listing all the concepts upfront as instructed. Then for each concept, write a detailed paragraph covering what it is, how it works, and why it matters.",
    "long": "Always start by listing all the concepts upfront as instructed. Then for each concept, go as deep as the concept demands — multiple paragraphs if the concept warrants it.",
    "extra_long": "Always start by listing all the concepts upfront as instructed. Then for each concept, go into exhaustive depth — several detailed paragraphs covering nuance, historical context, examples, and edge cases, as warranted by the material.",
}

MAX_TOKENS_MAP = {
    "short": 400,
    "medium": 1200,
    "long": 2500,
    "extra_long": 4000,
}


def extract_text_from_pdf(pdf_path: str) -> str:
    import pypdf
    with open(pdf_path, "rb") as f:
        reader = pypdf.PdfReader(f)
        pages = [page.extract_text() or "" for page in reader.pages]
    text = "\n".join(pages).strip()
    if not text:
        raise ValueError("No extractable text found in PDF.")
    return text


def generate_script(notes: str, style: str, length: str, tone: str = "personable") -> str:
    if style not in STYLE_INSTRUCTIONS:
        raise ValueError(f"Invalid style '{style}'. Choose from: {list(STYLE_INSTRUCTIONS)}")
    if length not in LENGTH_INSTRUCTIONS:
        raise ValueError(f"Invalid length '{length}'. Choose from: {list(LENGTH_INSTRUCTIONS)}")
    if style == "podcast" and tone not in PODCAST_TONE_INSTRUCTIONS:
        raise ValueError(f"Invalid tone '{tone}'. Choose from: {list(PODCAST_TONE_INSTRUCTIONS)}")

    if style == "readback":
        length_instruction = ""
    elif style == "concepts":
        length_instruction = CONCEPTS_LENGTH_INSTRUCTIONS[length]
    else:
        length_instruction = LENGTH_INSTRUCTIONS[length]

    style_instruction = PODCAST_TONE_INSTRUCTIONS[tone] if style == "podcast" else STYLE_INSTRUCTIONS[style]

    prompt = f"""{style_instruction} {length_instruction}

STRICT RULES:
- Output ONLY the words to be spoken, nothing else.
- No section labels, headers, or stage directions (no "INTRO:", "HOST:", "OUTRO:", "[pause]", etc.).
- No meta-commentary, no descriptions of tone, no formatting — just pure spoken sentences.
- Do not start with "Welcome" or "Hello everyone" — just dive into the content.

Notes:
{notes}"""

    max_tokens = MAX_TOKENS_MAP["medium"] if style == "readback" else MAX_TOKENS_MAP[length]

    try:
        response = bedrock.invoke_model(
            modelId=MODEL_ID,
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}]
            })
        )
        return json.loads(response["body"].read())["content"][0]["text"]
    except bedrock.exceptions.ModelNotReadyException as e:
        raise RuntimeError(f"Bedrock model not ready: {e}")
    except bedrock.exceptions.ThrottlingException as e:
        raise RuntimeError(f"Bedrock request throttled: {e}")
    except bedrock.exceptions.ModelErrorException as e:
        raise RuntimeError(f"Bedrock model error: {e}")
    except Exception as e:
        raise RuntimeError(f"Bedrock call failed: {e}")


RECOMMEND_MAX_CHARS = 6000  # only need a representative sample to classify style/length

RECOMMEND_PROMPT_TEMPLATE = """You are helping a student pick settings for turning study notes into narrated audio.

Choose the best fit from these options:
- style: "concepts" (identifies and explains several distinct named ideas/terms individually — best when notes cover multiple discrete concepts), "podcast" (conversational rewrite — best for narrative, historical, or casual material), or "readback" (reads notes back faithfully with no expansion — best when the notes are already clear, well-written prose that shouldn't be changed)
- length: "short" (~200 words, for brief or already-dense notes), "medium" (~800 words, standard notes), "long" (~1800 words, sparse notes needing elaboration), or "extra_long" (~3000 words, very dense or long source material)

Notes:
{notes}

Respond with ONLY a JSON object, no other text, no markdown formatting: {{"style": "...", "length": "...", "reason": "one short sentence (under 20 words) explaining the pick"}}"""


def recommend_settings(notes: str) -> dict:
    """Uses Bedrock to suggest a style + length for the given notes. Returns {"style", "length", "reason"}."""
    sample = notes[:RECOMMEND_MAX_CHARS]
    prompt = RECOMMEND_PROMPT_TEMPLATE.format(notes=sample)

    try:
        response = bedrock.invoke_model(
            modelId=MODEL_ID,
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 150,
                "messages": [{"role": "user", "content": prompt}]
            })
        )
        text = json.loads(response["body"].read())["content"][0]["text"].strip()
    except Exception as e:
        raise RuntimeError(f"Bedrock call failed: {e}")

    text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()

    try:
        suggestion = json.loads(text)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Could not parse recommendation from model output: {e}")

    if suggestion.get("style") not in STYLE_INSTRUCTIONS or suggestion.get("length") not in LENGTH_INSTRUCTIONS:
        raise RuntimeError(f"Model returned an invalid recommendation: {suggestion}")

    return suggestion


def synthesize_audio(script: str, voice: str) -> str:
    """starts an async Polly task, polls until done, returns the S3 key of the MP3"""
    task = polly.start_speech_synthesis_task(
        Text=script,
        OutputFormat="mp3",
        VoiceId=voice,
        Engine="neural",
        OutputS3BucketName=BUCKET,
        OutputS3KeyPrefix="pipeline_output",
    )
    task_id = task["SynthesisTask"]["TaskId"]
    print(f"Polly task started: {task_id}")

    max_polls = 40
    for poll in range(max_polls):
        result = polly.get_speech_synthesis_task(TaskId=task_id)["SynthesisTask"]
        status = result["TaskStatus"]
        print(f"Polly status: {status}")
        if status == "completed":
            output_uri = result["OutputUri"]
            s3_key = output_uri.split(f"{BUCKET}/")[1]
            return s3_key
        if status == "failed":
            raise RuntimeError("Polly task failed")
        if poll == max_polls - 1:
            raise RuntimeError("Polly task timed out after 2 minutes")
        time.sleep(3)


def get_download_url(s3_key: str, expires_in: int = 3600) -> str:
    """returns a presigned S3 URL, valid for 1 hour by default"""
    return s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": BUCKET, "Key": s3_key},
        ExpiresIn=expires_in,
    )


def run_pipeline(notes: str, style: str, length: str, voice: str, tone: str = "personable", max_chars: int = None) -> dict:
    """full pipeline: notes -> script -> audio -> presigned download URL. Returns {"url", "script"}."""
    if max_chars and len(notes) > max_chars:
        raise ValueError(f"Notes exceed {max_chars} character limit.")
    print("Generating script...")
    script = generate_script(notes, style, length, tone)
    print(f"Script generated ({len(script)} chars)")

    print("Synthesizing audio...")
    s3_key = synthesize_audio(script, voice)
    print(f"Audio stored at s3://{BUCKET}/{s3_key}")

    url = get_download_url(s3_key)
    return {"url": url, "script": script}


def run_pipeline_from_pdf(pdf_path: str, style: str, length: str, voice: str, tone: str = "personable", max_chars: int = None) -> dict:
    """same as run_pipeline but starts from a PDF file"""
    print(f"Extracting text from {pdf_path}...")
    notes = extract_text_from_pdf(pdf_path)
    print(f"Extracted {len(notes)} chars from PDF")
    if max_chars and len(notes) > max_chars:
        raise ValueError(f"PDF contains too much text (>{max_chars} chars). Use a shorter document.")
    return run_pipeline(notes, style, length, voice, tone)

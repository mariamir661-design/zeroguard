from __future__ import annotations

import os
import re

from app.core.config import get_settings
from app.models.schemas import AttentionResponse, CounterfactualResponse, LLMRemediationResponse
from app.services.ml_pipeline import predict_ml
from app.services.remediation import build_remediation
from app.services.features import extract_features


def generate_counterfactual(code: str, language: str) -> CounterfactualResponse:
    original = predict_ml(code, language)
    original_score = float(original["risk_score"]) if original else 0.0
    patched = code
    edits: list[str] = []
    replacements = [
        (r"\beval\s*\((.*?)\)", r"safe_parse(\1)", "Replace eval with safe_parse placeholder."),
        (r"\bos\.system\s*\((.*?)\)", r"subprocess.run([allowed_command], check=True, shell=False)", "Replace os.system with shell-free subprocess."),
        (r"\bstrcpy\s*\((.*?),(.*?)\)", r"snprintf(\1, sizeof(\1), \"%s\", \2)", "Replace strcpy with bounded snprintf."),
        (r"\bgets\s*\((.*?)\)", r"fgets(\1, sizeof(\1), stdin)", "Replace gets with fgets."),
        (r"password\s*=\s*['\"][^'\"]+['\"]", "password = os.environ['PASSWORD']", "Move hardcoded password to environment."),
        (r"api_key\s*=\s*['\"][^'\"]+['\"]", "api_key = os.environ['API_KEY']", "Move hardcoded API key to environment."),
    ]
    for pattern, repl, description in replacements:
        new_code, count = re.subn(pattern, repl, patched, flags=re.IGNORECASE)
        if count:
            patched = new_code
            edits.append(description)

    patched_prediction = predict_ml(patched, language)
    patched_score = float(patched_prediction["risk_score"]) if patched_prediction else max(0.0, original_score - 0.25)
    return CounterfactualResponse(
        original_score=round(original_score, 4),
        counterfactual_score=round(patched_score, 4),
        changed_label=(original_score >= 0.5 and patched_score < 0.5),
        edits=edits or ["No automatic minimal edit was found for the detected pattern."],
        patched_code=patched,
    )


def llm_remediation(code: str, language: str, provider: str = "template") -> LLMRemediationResponse:
    features = extract_features(code, language)
    remediation = build_remediation(features)
    if provider == "gemini":
        settings = get_settings()
        api_key = settings.gemini_api_key or settings.google_api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not api_key:
            return LLMRemediationResponse(
                provider="gemini",
                summary=remediation.summary,
                patch_template=remediation.patch_template,
                secure_pattern=remediation.secure_pattern,
                status="GEMINI_API_KEY is not set; returned template remediation.",
            )
        try:
            from google import genai

            client = genai.Client(api_key=api_key)
            prompt = (
                "You are a secure-code assistant for a university AI vulnerability detector. "
                "Generate concise remediation for the submitted code. "
                "Return: 1) vulnerability summary, 2) exact fix strategy, 3) secure code or patch idea. "
                "Do not invent CVEs. Keep it practical and specific.\n\n"
                f"Language: {language}\nCode:\n{code[:5000]}"
            )
            response = client.models.generate_content(
                model=settings.gemini_model or os.getenv("GEMINI_MODEL", "gemini-2.0-flash"),
                contents=prompt,
            )
            text = getattr(response, "text", None) or str(response)
            return LLMRemediationResponse(
                provider="gemini",
                summary=text.strip(),
                patch_template=None,
                secure_pattern=None,
                status="generated",
            )
        except Exception as exc:
            return LLMRemediationResponse(
                provider="gemini",
                summary=remediation.summary,
                patch_template=remediation.patch_template,
                secure_pattern=remediation.secure_pattern,
                status=f"Gemini generation failed: {exc}",
            )

    if provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            return LLMRemediationResponse(
                provider="openai",
                summary=remediation.summary,
                patch_template=remediation.patch_template,
                secure_pattern=remediation.secure_pattern,
                status="OPENAI_API_KEY is not set; returned template remediation.",
            )
        try:
            from openai import OpenAI

            client = OpenAI(api_key=api_key)
            prompt = (
                "Generate concise secure remediation for this code. Include summary and patch idea.\n"
                f"Language: {language}\nCode:\n{code[:4000]}"
            )
            response = client.responses.create(model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"), input=prompt)
            text = response.output_text
            return LLMRemediationResponse(
                provider="openai",
                summary=text,
                patch_template=None,
                secure_pattern=None,
                status="generated",
            )
        except Exception as exc:
            return LLMRemediationResponse(
                provider="openai",
                summary=remediation.summary,
                patch_template=remediation.patch_template,
                secure_pattern=remediation.secure_pattern,
                status=f"OpenAI generation failed: {exc}",
            )

    return LLMRemediationResponse(
        provider="template",
        summary=remediation.summary,
        patch_template=remediation.patch_template,
        secure_pattern=remediation.secure_pattern,
        status="generated from local remediation templates",
    )


def transformer_attention(code: str) -> AttentionResponse:
    try:
        from transformers import AutoModel, AutoTokenizer
        import torch
    except Exception as exc:
        return AttentionResponse(model="CodeBERT", status=f"transformer packages unavailable: {exc}")

    model_name = os.getenv("CODEBERT_MODEL", "microsoft/codebert-base")
    try:
        tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True)
        model = AutoModel.from_pretrained(model_name, output_attentions=True, local_files_only=True)
    except Exception as exc:
        return AttentionResponse(
            model=model_name,
            status="weights unavailable",
            notes=[f"Install/download {model_name} weights locally to enable attention visualization: {exc}"],
        )

    inputs = tokenizer(code, return_tensors="pt", truncation=True, max_length=128)
    with torch.no_grad():
        outputs = model(**inputs)
    attention = outputs.attentions[-1].mean(dim=(0, 1, 2)).detach().cpu().numpy()
    tokens = tokenizer.convert_ids_to_tokens(inputs["input_ids"][0])
    values = attention[: len(tokens)]
    total = float(values.sum()) or 1.0
    return AttentionResponse(
        model=model_name,
        status="generated",
        tokens=tokens,
        attention=[round(float(value / total), 6) for value in values],
    )

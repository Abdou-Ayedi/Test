"""Generate integration test specifications with a local Ollama model.

Pipeline:
    prompt.txt + source code + schema.json  ->  LLM  ->  JSON  ->  validation

Each run is saved in ai/runs/ (raw response, timings, tokens, validation
errors) so that eval/evaluate.py can measure the quality of the generation.
The last valid output is written to ai/generated_specs.json, the input of
ai/export_tests.py.

Usage:
    python ai/generate.py                 # 1 run
    python ai/generate.py --runs 5        # 5 runs (variability of the model)
    python ai/generate.py --temperature 0.7 --model qwen2.5-coder:1.5b
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spec_checks import case_errors  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROMPT_PATH = ROOT / "ai" / "prompt.txt"
SCHEMA_PATH = ROOT / "ai" / "schema.json"
SOURCE_FILES = [ROOT / "src" / "payment.py", ROOT / "src" / "orders.py"]
RUNS_DIR = ROOT / "ai" / "runs"
OUTPUT_PATH = ROOT / "ai" / "generated_specs.json"

DEFAULT_MODEL = "qwen2.5-coder:1.5b"
DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Load local Ollama settings from .env without overwriting the environment."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def build_messages(schema: dict) -> list[dict]:
    sources = "\n\n".join(
        f"# File: src/{path.name}\n{path.read_text(encoding='utf-8')}"
        for path in SOURCE_FILES
    )
    user = (
        f"{PROMPT_PATH.read_text(encoding='utf-8')}\n"
        f"Source code:\n```python\n{sources}\n```\n\n"
        f"JSON Schema of the \"tests\" array:\n```json\n{json.dumps(schema, indent=2)}\n```"
    )
    return [
        {"role": "system", "content": "You only answer with valid JSON."},
        {"role": "user", "content": user},
    ]


def validate(payload, schema: dict) -> tuple[list, list[str], int]:
    """Return (cases, errors, number of individually valid cases)."""
    if not isinstance(payload, dict) or not isinstance(payload.get("tests"), list):
        return [], ['top-level object must contain a "tests" array'], 0

    cases = payload["tests"]
    validator = Draft202012Validator(schema)
    errors = [
        f"tests/{'/'.join(map(str, e.absolute_path))}: {e.message}"
        for e in validator.iter_errors(cases)
    ]
    item_validator = Draft202012Validator(schema["items"])
    valid_cases = 0
    for case in cases:
        if item_validator.is_valid(case):
            semantic = case_errors(case)
            errors.extend(semantic)
            valid_cases += not semantic

    names = [c.get("name") for c in cases if isinstance(c, dict)]
    duplicates = {n for n in names if names.count(n) > 1}
    if duplicates:
        errors.append(f"duplicate test names: {sorted(duplicates)}")
    invalid_ids = [n for n in names if isinstance(n, str) and not n.isidentifier()]
    if invalid_ids:
        errors.append(f"names are not Python identifiers: {invalid_ids}")
    return cases, errors, valid_cases


def call_llm(
    model: str,
    messages: list[dict],
    temperature: float,
    base_url: str = DEFAULT_OLLAMA_HOST,
) -> tuple[str, float, dict[str, int | None]]:
    start = time.perf_counter()
    request = Request(
        f"{base_url.rstrip('/')}/api/chat",
        data=json.dumps({
            "model": model,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {"temperature": temperature},
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=600) as response:
            payload = json.load(response)
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"Ollama returned HTTP {exc.code}: {detail or exc.reason}"
        ) from exc
    except URLError as exc:
        raise RuntimeError(
            f"Cannot connect to Ollama at {base_url}: {exc.reason}. "
            "Start Ollama and verify OLLAMA_HOST."
        ) from exc

    latency = time.perf_counter() - start
    message = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise RuntimeError("Ollama response did not contain message.content.")
    tokens = {
        "prompt": payload.get("prompt_eval_count"),
        "completion": payload.get("eval_count"),
    }
    return message["content"], latency, tokens


def generate_once(
    model: str,
    schema: dict,
    temperature: float,
    max_retries: int,
    base_url: str = DEFAULT_OLLAMA_HOST,
) -> dict:
    """One generation, with up to `max_retries` self-correction attempts."""
    messages = build_messages(schema)
    attempts = []
    for attempt in range(1, max_retries + 2):
        raw, latency, tokens = call_llm(model, messages, temperature, base_url)
        try:
            payload = json.loads(raw)
            cases, errors, valid_cases = validate(payload, schema)
        except json.JSONDecodeError as exc:
            cases, errors, valid_cases = [], [f"invalid JSON: {exc}"], 0

        attempts.append({
            "attempt": attempt,
            "latency_seconds": round(latency, 3),
            "tokens": tokens,
            "raw_response": raw,
            "cases_count": len(cases),
            "valid_cases": valid_cases,
            "errors": errors,
        })
        if not errors:
            return {"valid": True, "cases": cases, "attempts": attempts}

        # Feed the validation errors back to the model (self-correction).
        messages = messages + [
            {"role": "assistant", "content": raw},
            {"role": "user", "content": "Your output is invalid:\n- "
             + "\n- ".join(errors[:20])
             + '\nReturn the corrected JSON object {"tests": [...]} only.'},
        ]
    return {"valid": False, "cases": cases, "attempts": attempts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--model", default=None, help=f"default: $OLLAMA_MODEL or {DEFAULT_MODEL}")
    parser.add_argument("--base-url", default=None,
                        help=f"default: $OLLAMA_HOST or {DEFAULT_OLLAMA_HOST}")
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--max-retries", type=int, default=1,
                        help="self-correction attempts after an invalid output")
    args = parser.parse_args()

    load_dotenv()
    model = args.model or os.environ.get("OLLAMA_MODEL", DEFAULT_MODEL)
    base_url = args.base_url or os.environ.get("OLLAMA_HOST", DEFAULT_OLLAMA_HOST)
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    last_valid = None
    for i in range(1, args.runs + 1):
        result = generate_once(model, schema, args.temperature, args.max_retries, base_url)
        record = {
            "model": model,
            "temperature": args.temperature,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            **result,
        }
        run_path = RUNS_DIR / f"{stamp}_run{i:02d}.json"
        run_path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")

        last = result["attempts"][-1]
        status = "VALID" if result["valid"] else "INVALID"
        print(f"run {i}/{args.runs}: {status} - {last['cases_count']} cases, "
              f"{len(result['attempts'])} attempt(s), {last['latency_seconds']}s -> {run_path.name}")
        for error in last["errors"][:5]:
            print(f"    ! {error}")
        if result["valid"]:
            last_valid = result["cases"]

    if last_valid is None:
        print("No valid generation: ai/generated_specs.json not updated.", file=sys.stderr)
        return 2
    OUTPUT_PATH.write_text(json.dumps(last_valid, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(last_valid)} specs to {OUTPUT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

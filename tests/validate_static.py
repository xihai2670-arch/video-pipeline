"""Fast, offline validation for the video pipeline source and configuration."""
from pathlib import Path
import ast
import sys
import yaml

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    errors = []
    for path in sorted((ROOT / "src").glob("*.py")):
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError as exc:
            errors.append(f"Python syntax: {path.relative_to(ROOT)}: {exc}")

    for path in [ROOT / "config" / "prompt_templates.yaml",
                 ROOT / "config" / "tts_voices.yaml",
                 ROOT / "config" / "character_bible.yaml",
                 ROOT / ".github" / "workflows" / "daily.yml",
                 ROOT / ".github" / "workflows" / "daily-node24.yml"]:
        try:
            yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"YAML syntax: {path.relative_to(ROOT)}: {exc}")

    prompt = yaml.safe_load((ROOT / "config" / "prompt_templates.yaml").read_text(encoding="utf-8"))
    prompt_text = str(prompt.get("script_generation", {}))
    if "110-130" not in prompt_text:
        errors.append("Prompt must specify 110-130 Chinese characters for a 30-second video")
    if "450-550" in prompt_text:
        errors.append("Obsolete 450-550 narration target remains in prompt")

    workflow = (ROOT / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
    if "path: output/" not in workflow:
        errors.append("GitHub Actions artifact path must be output/")

    assets_source = (ROOT / "src" / "generate_assets.py").read_text(encoding="utf-8")
    main_source = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
    if "_local_video_from_image" in assets_source:
        errors.append("Static-image FFmpeg video fallback must not exist")
    if "真实 AI 图生视频必需" not in main_source:
        errors.append("HF_TOKEN must be mandatory for real AI image-to-video")
    character = yaml.safe_load((ROOT / "config" / "character_bible.yaml").read_text(encoding="utf-8"))
    couple = character.get("main_characters", {})
    if not couple.get("identity_lock") or not couple.get("husband", {}).get("id") or not couple.get("wife", {}).get("id"):
        errors.append("Character bible must define separate locked husband and wife identities")
    if couple.get("husband", {}).get("id") == couple.get("wife", {}).get("id"):
        errors.append("Husband and wife must have distinct character IDs")

    if errors:
        print("VALIDATION FAILED")
        for error in errors:
            print("-", error)
        return 1

    print("Static validation passed: Python syntax, YAML parsing, narration prompt, artifact path.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

import re
from pathlib import Path

def render_prompt(template_path: Path, variables: dict) -> str:
    prompt = template_path.read_text(encoding="utf-8")

    def replacer(match):
        key = match.group(1)
        if key not in variables:
            raise KeyError(f"Missing variable: {key}")
        return str(variables[key])

    return re.sub(r"\$\$(\w+)\$\$", replacer, prompt)

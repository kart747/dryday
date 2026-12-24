import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from core import types
from core.types import Hazard, LocalizeResult

ROOT = Path(__file__).parents[2]
CONTRACT = (ROOT / "CONTRACT.md").read_text(encoding="utf-8")
EXAMPLES = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", CONTRACT, re.S)]
HAZARD = next(e for e in EXAMPLES if "outline_m" in e)
LOCATED = next(e for e in EXAMPLES if e.get("status") == "located")


def test_hazard_example_from_contract():
    assert json.loads(Hazard(**HAZARD).model_dump_json()) == HAZARD


def test_located_example_from_contract():
    result = LocalizeResult(**LOCATED)
    output = json.loads(result.model_dump_json(exclude_none=True))
    # Remove nearby_hazards if empty, since the contract example predates it
    if output.get("nearby_hazards") == []:
        del output["nearby_hazards"]
    assert output == LOCATED


def test_refusal_needs_no_map_or_quality():
    result = LocalizeResult(status="refused", reason="too_few_inliers", message=types.MESSAGE_REFUSED)
    assert result.hazards == []
    assert result.quality is None


def test_unknown_status_is_rejected():
    with pytest.raises(ValidationError):
        LocalizeResult(status="safe", message="")


@pytest.mark.parametrize(
    "message", [types.MESSAGE_DRAIN, types.MESSAGE_NO_DRAIN, types.MESSAGE_REFUSED]
)
def test_messages_match_contract_table(message):
    assert f"| {message} |" in CONTRACT


def test_core_never_imports_a_model():
    code = (
        "import pkgutil, importlib, sys, core\n"
        "for m in pkgutil.iter_modules(core.__path__): importlib.import_module('core.' + m.name)\n"
        "print([m for m in ('torch', 'lightglue', 'transformers', 'pycolmap') if m in sys.modules])"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == "[]"

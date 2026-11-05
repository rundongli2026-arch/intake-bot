import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SAMPLES = sorted((ROOT.parent / "客户填写示例").glob("*.docx")) + sorted((ROOT / "samples").glob("*.docx"))


@pytest.fixture(scope="session")
def schema():
    from intake.schema import load_schema
    return load_schema()


@pytest.fixture(scope="session")
def samples():
    if not SAMPLES:
        pytest.skip("no sample .docx found")
    return SAMPLES

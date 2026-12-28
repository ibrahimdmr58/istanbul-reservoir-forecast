"""The Kaggle dataset describes every column and respects the limits of Kaggle."""
import importlib.util
import json
from pathlib import Path

import pandas as pd

SCRIPT = Path(__file__).parents[1] / ".github" / "kaggle" / "publish.py"


def test_dataset_is_complete(tmp_path):
    spec = importlib.util.spec_from_file_location("kaggle_publish", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert script.build(tmp_path, "someone") == "someone/istanbul-reservoir-levels"

    metadata = json.loads((tmp_path / "dataset-metadata.json").read_text("utf-8"))
    assert 6 <= len(metadata["title"]) <= 50 and 20 <= len(metadata["subtitle"]) <= 80
    assert metadata["description"].startswith("# ") and "CC BY 4.0" in metadata["description"]
    assert {t["path"] for t in metadata["resources"]} == {f.name for f in script.TABLES.glob("*.csv")}
    for table in metadata["resources"]:
        fields = table["schema"]["fields"]
        columns = list(pd.read_csv(tmp_path / table["path"], encoding="utf-8", nrows=5))
        assert [f["name"] for f in fields] == columns and all(f["description"] for f in fields)

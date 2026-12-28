"""Publish data/processed as a Kaggle dataset; the owner of the API token becomes its owner.

    pip install "kaggle>=2.2" && python .github/kaggle/publish.py [--details]

The first run creates a public dataset, later runs add a version. With `--details` an existing dataset
gets no new version, but its texts, cover image and sources are sent again; this makes a hidden dataset public.
"""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent
TABLES = HERE.parents[1] / "data" / "processed"
COVER = "dataset-cover-image.png"
LICENCE = "Attribution 4.0 International (CC BY 4.0)"  # the same licence as "CC-BY-4.0" in the metadata


def columns(tables):
    """All columns as text, because Kaggle does not store the descriptions of files and columns it is sent."""
    lines = ["## Columns"]
    for table in tables:
        lines += ["", f"**{table['path']}**", "", "| Column | Description |", "|---|---|"]
        lines += [f"| `{field['name']}` | {field['description']} |" for field in table["schema"]["fields"]]
    return "\n".join(lines)


def build(folder, owner):
    """Write the files to upload and return the name of the dataset."""
    metadata = json.loads((HERE / "dataset-metadata.json").read_text("utf-8"))
    metadata["id"] = metadata["id"].replace("OWNER", owner)
    # The same description as on Hugging Face, without the settings above it.
    description = (TABLES / "README.md").read_text("utf-8").split("---\n", 2)[2].strip()
    metadata["description"] = f"{description}\n\n{columns(metadata['resources'])}"
    for table in metadata["resources"]:
        # Without the byte order mark, which Kaggle would show as part of the first column name.
        text = (TABLES / table["path"]).read_text("utf-8-sig")
        (folder / table["path"]).write_text(text, "utf-8", newline="\n")
    shutil.copy(HERE / COVER, folder)
    (folder / "dataset-metadata.json").write_text(json.dumps(metadata, ensure_ascii=False), "utf-8")
    return metadata["id"]


def send_details(api, dataset, folder):
    """Send the texts, and what an upload leaves out: the cover image, the sources and the frequency."""
    file = folder / "dataset-metadata.json"
    metadata = json.loads(file.read_text("utf-8"))
    # Kaggle accepts only the short name in an upload and only the full name here.
    metadata["licenses"] = [{"name": LICENCE}]
    file.write_text(json.dumps(metadata, ensure_ascii=False), "utf-8")
    api.dataset_metadata_update(dataset, str(folder))


def status(api, dataset):
    """The state of the dataset, or None if it does not exist (Kaggle answers 403 or 404)."""
    from requests import HTTPError
    try:
        return api.dataset_status(dataset)
    except HTTPError as error:
        if error.response is not None and error.response.status_code in (403, 404):
            return None
        raise


def main():
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    owner = api.get_config_value("username")
    if not owner:
        raise SystemExit("The Kaggle token is missing or not valid")
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        dataset = build(folder, owner)
        if status(api, dataset) is None:
            api.dataset_create_new_cli(str(folder), public=True)
            for _ in range(30):  # the details are lost if they arrive while the upload is processed
                time.sleep(10)
                if status(api, dataset) == "ready":
                    break
            send_details(api, dataset, folder)
        elif "--details" in sys.argv:
            send_details(api, dataset, folder)
        else:
            api.dataset_create_version_cli(str(folder), "Update the data")


if __name__ == "__main__":
    main()

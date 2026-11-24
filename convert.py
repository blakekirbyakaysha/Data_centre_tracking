import json
import os
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent
PROJECTS_CSV = ROOT / "projects.csv"
MIN_COLUMN_COVERAGE = 0.0


def export_data_centres(payload: dict, output_path: Path = PROJECTS_CSV) -> Path:
    projects = [
        project for project in payload.get("projects", [])
        if isinstance(project, dict)
        and str(project.get("technology", "")).strip().casefold() == "data centre"
    ]
    rows = []

    for project in projects:
        row = {
            key: value
            for key, value in project.items()
            if key not in ("fields", "point")
        }

        point = project.get("point")
        if isinstance(point, list) and len(point) >= 2:
            row["longitude"] = point[0]
            row["latitude"] = point[1]

        for field in project.get("fields", []):
            if not isinstance(field, dict):
                continue
            key = field.get("field_key") or field.get("field_name")
            if not key:
                continue
            value = field.get("value")
            if isinstance(value, list):
                value = "; ".join(str(item) for item in value)
            row[key] = value

        rows.append(row)

    frame = pd.DataFrame(rows)
    if not frame.empty and MIN_COLUMN_COVERAGE > 0:
        coverage = frame.apply(
            lambda column: column.map(
                lambda value: not pd.isna(value)
                and (not isinstance(value, str) or bool(value.strip()))
            ).mean()
        )
        frame = frame.loc[:, coverage >= MIN_COLUMN_COVERAGE]

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output_path.with_suffix(output_path.suffix + ".tmp")
    frame.to_csv(temp_path, index=False)
    os.replace(temp_path, output_path)
    return output_path


if __name__ == "__main__":
    snapshot = ROOT / "data" / "renewmap_projects.json"
    payload = json.loads(snapshot.read_text(encoding="utf-8"))
    print(export_data_centres(payload))
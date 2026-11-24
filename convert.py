import json
import pandas as pd

with open(
    r"data\renewmap\snapshots\20261124T005230716453Z.json",
    "r",
    encoding="utf-8"
) as f:
    data = json.load(f)

rows = []

for project in data["projects"]:
    row = {k: v for k, v in project.items() if k not in ["fields", "point"]}

    # Coordinates
    point = project.get("point")
    if point:
        row["longitude"] = point[0]
        row["latitude"] = point[1]

    # Additional fields
    for field in project.get("fields", []):
        value = field.get("value")

        # Convert arrays like ["EIWA Energy"] to a string
        if isinstance(value, list):
            value = "; ".join(str(x) for x in value)

        row[field["field_name"]] = value

    rows.append(row)

df = pd.DataFrame(rows)

# Filter to Data Centre projects
df = df[df["technology"] == "Data Centre"]

# Drop columns that are completely empty after filtering
df = df.dropna(axis=1, how="all")

# Save
df.to_csv("projects.csv", index=False)
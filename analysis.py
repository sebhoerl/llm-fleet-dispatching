# %%

from pathlib import Path
import glob, json, os

import plotly.express as px
import pandas as pd

# %%

#import subprocess as sp
#sp.check_call(["scp", "-r", "slurm:/scratch/projet_explo/horl/llm-fleet-dispatching/work_qwen_2", "work_slurm_qwen_2"])

# %%

df = []

for path in sorted(glob.glob("final_qwen3/history/*")):
    version = int(path.split("/")[-1])
    path = Path(path)

    if not os.path.exists(path / "evaluation.json"):
        continue

    with open(path / "evaluation.json") as f:
        evaluation = json.load(f)

    algorithm_error = evaluation["status"]["algorithm"] is None or evaluation["status"]["algorithm"] > 0
    simulator_error = evaluation["status"]["simulator"] is None or evaluation["status"]["simulator"] > 0

    item = {
        "version": version,
        "runtime": evaluation["runtime"],
        "algorithm_error": algorithm_error,
        "simulator_error": simulator_error,
        "error": algorithm_error or simulator_error
    }

    item.update(evaluation["objective"])

    df.append(item)

df = pd.DataFrame.from_records(df)
df

# %%

px.scatter(df, x = "version", y = "objective", color = "error")

# %%

px.scatter(df, x = "version", y = "runtime", color = "error")

# %%

df_plot = df[~df["error"]]
px.scatter(df_plot, x = "runtime", y = "objective")

# %%

import plotly.graph_objects as go

df_plot = df.rename(columns = {
    "version": "Version",
    "objective": "Objective",
    "error": "Error"
})

df_plot = df_plot.iloc[1:]

figure = px.scatter(
    df_plot, x = "Version", y = "Objective",
    color = "Error"
)

figure.add_scatter(
    x = [0, 100],
    y = [223, 223],
    name = "Euclidean",
    mode = "lines",
    line = { "color": "black", "dash": "dot" }
)

figure.add_scatter(
    x = [0, 100],
    y = [523, 523],
    name = "Insertion",
    mode = "lines",
    line = { "color": "black", "dash": "dash" }
)

df_best = df_plot.copy()
df_best = df_best[~df_best["Error"]]
df_best["best"] = df_best["Objective"].cummax()
df_best = df_best[df_best["Objective"] == df_best["best"]]

figure.add_scatter(
    x = df_best["Version"],
    y = df_best["Objective"],
    name = "Best",
    mode = "lines",
    line = { "color": "blue" }
)

figure.update_layout(
    width = 500 * 1.2,
    height = 300 * 1.2,
    margin=dict(l=20, r=20, t=20, b=20)
)

with open("/home/shoerl/temp/objective.pdf", "wb+") as f:
    f.write(figure.to_image("pdf"))

figure

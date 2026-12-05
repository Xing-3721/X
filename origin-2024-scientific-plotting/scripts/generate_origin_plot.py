#!/usr/bin/env python3
"""Generate a reviewable OriginPro plotting script without launching Origin."""

from __future__ import annotations

import argparse
from pathlib import Path


TEMPLATE = r'''# Generated for Origin 2024. Review paths and columns before local execution.
from pathlib import Path
import originpro as op

DATA_FILE = Path(r"{data_file}")
OUTPUT_PROJECT = Path(r"{output_project}")
EXPORT_FILE = Path(r"{export_file}")
SHEET = {sheet!r}
X_COLUMN = {x_column!r}
Y_COLUMNS = {y_columns!r}
PLOT_TYPE = {plot_type!r}

if not DATA_FILE.exists():
    raise FileNotFoundError(DATA_FILE)
if OUTPUT_PROJECT.exists() or EXPORT_FILE.exists():
    raise FileExistsError("Output exists; choose a new version or authorize overwrite.")

# Running this file may start/connect to Origin and write local files.
# Obtain explicit local authorization before execution.
book = op.new_book('w', lname=DATA_FILE.stem)
ws = book[0]
if DATA_FILE.suffix.lower() in ('.xlsx', '.xls'):
    ws.from_file(str(DATA_FILE), sheet=SHEET)
else:
    ws.from_file(str(DATA_FILE))

headers = [str(ws.get_label(i, 'L')) for i in range(ws.cols)]
try:
    x_idx = headers.index(X_COLUMN)
    y_idx = [headers.index(name) for name in Y_COLUMNS]
except ValueError as exc:
    raise ValueError(f"Column mapping failed. Available columns: {{headers}}") from exc

ws.cols_axis('N')
ws.cols_axis('X', c1=x_idx, c2=x_idx)
for idx in y_idx:
    ws.cols_axis('Y', c1=idx, c2=idx)

template = {{'scatter': 'scatter', 'line': 'line', 'line-symbol': 'line'}}[PLOT_TYPE]
graph = op.new_graph(template=template)
layer = graph[0]
for idx in y_idx:
    plot = layer.add_plot(ws, coly=idx, colx=x_idx, type='s' if PLOT_TYPE == 'scatter' else 'l')
    plot.label = headers[idx]
layer.rescale()
graph.lt_exec('legend -r')

op.save(str(OUTPUT_PROJECT))
graph.save_fig(str(EXPORT_FILE))
op.exit()
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, help="Excel or CSV data path")
    parser.add_argument("--x", required=True, help="Exact X-column long name")
    parser.add_argument("--y", required=True, nargs="+", help="Exact Y-column long names")
    parser.add_argument("--output-script", required=True, help="Generated .py path")
    parser.add_argument("--project", required=True, help="Target .opju path")
    parser.add_argument("--export", required=True, help="Target PDF/EPS/TIFF path")
    parser.add_argument("--sheet", default=0, help="Excel sheet index or name")
    parser.add_argument("--plot-type", choices=("scatter", "line", "line-symbol"), default="line-symbol")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output = Path(args.output_script)
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    content = TEMPLATE.format(
        data_file=str(Path(args.data)),
        output_project=str(Path(args.project)),
        export_file=str(Path(args.export)),
        sheet=args.sheet,
        x_column=args.x,
        y_columns=args.y,
        plot_type=args.plot_type,
    )
    output.write_text(content, encoding="utf-8")
    print(f"Generated reviewable script: {output}")
    print("It has not launched Origin or written the project/export files.")


if __name__ == "__main__":
    main()

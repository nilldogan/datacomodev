"""Tiny SVG line-plot helper so the assignment scripts need no extra packages."""
import html
import math


def line_plot(path, title, x_label, y_label, series, x_ticks, x_scale="linear"):
    width, height = 760, 470
    left, right, top, bottom = 78, 26, 58, 76
    pw, ph = width - left - right, height - top - bottom
    transform = math.log2 if x_scale == "log2" else (lambda value: value)
    tx = [transform(float(value)) for value, _ in x_ticks]
    x_min, x_max = min(tx), max(tx)
    if x_min == x_max:
        x_max += 1
    ys = [float(y) for _, points in series for _, y in points
          if y is not None and math.isfinite(float(y))]
    y_max = max(ys, default=1.0) * 1.12
    y_max = y_max if y_max > 0 else 1.0

    def x_pos(value):
        return left + (transform(float(value)) - x_min) / (x_max - x_min) * pw

    def y_pos(value):
        return top + ph - float(value) / y_max * ph

    colors = ["#1769aa", "#d1495b", "#2a9d8f", "#ed9b40", "#7251b5", "#555555"]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="{width/2}" y="30" text-anchor="middle" font-family="Arial" font-size="19">{html.escape(title)}</text>']
    for i in range(6):
        y = top + ph * i / 5
        value = y_max * (5 - i) / 5
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+pw}" y2="{y:.1f}" stroke="#dddddd"/>')
        parts.append(f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end" font-family="Arial" font-size="11">{value:.3g}</text>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top+ph}" stroke="#333"/>')
    parts.append(f'<line x1="{left}" y1="{top+ph}" x2="{left+pw}" y2="{top+ph}" stroke="#333"/>')
    for value, label in x_ticks:
        x = x_pos(value)
        parts.append(f'<line x1="{x:.1f}" y1="{top+ph}" x2="{x:.1f}" y2="{top+ph+5}" stroke="#333"/>')
        parts.append(f'<text x="{x:.1f}" y="{top+ph+23}" text-anchor="middle" font-family="Arial" font-size="11">{html.escape(str(label))}</text>')
    parts.append(f'<text x="{left+pw/2}" y="{height-15}" text-anchor="middle" font-family="Arial" font-size="13">{html.escape(x_label)}</text>')
    parts.append(f'<text x="18" y="{top+ph/2}" text-anchor="middle" transform="rotate(-90 18 {top+ph/2})" font-family="Arial" font-size="13">{html.escape(y_label)}</text>')
    legend_y = top + 8
    for index, (label, points) in enumerate(series):
        color = colors[index % len(colors)]
        run = []
        for x, y in points:
            if y is None or not math.isfinite(float(y)):
                if len(run) > 1:
                    coords = " ".join(f"{x_pos(a):.1f},{y_pos(b):.1f}" for a, b in run)
                    parts.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2"/>')
                run = []
            else:
                run.append((x, y))
        if len(run) > 1:
            coords = " ".join(f"{x_pos(a):.1f},{y_pos(b):.1f}" for a, b in run)
            parts.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2"/>')
        for x, y in points:
            if y is not None and math.isfinite(float(y)):
                parts.append(f'<circle cx="{x_pos(x):.1f}" cy="{y_pos(y):.1f}" r="3" fill="{color}"/>')
        lx = left + 16 + (index % 3) * 170
        ly = legend_y + (index // 3) * 22
        parts.append(f'<line x1="{lx}" y1="{ly}" x2="{lx+22}" y2="{ly}" stroke="{color}" stroke-width="3"/>')
        parts.append(f'<text x="{lx+28}" y="{ly+4}" font-family="Arial" font-size="11">{html.escape(label)}</text>')
    parts.append('</svg>')
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))

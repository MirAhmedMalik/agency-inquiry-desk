"""Two bar charts from the saved record run. No key, no AI call, no network. Uses Pillow only."""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SOURCE = Path("docs/results/dev_clients_discovery.json")
OUT = Path("docs/demo/shots")
INK, GRID, BACK = (30, 30, 30), (210, 210, 210), (255, 255, 255)


def font(size):
    return ImageFont.load_default(size=size)


def chart(path, title, labels, series, names, colors, note):
    width, height, left, right, top, bottom = 1100, 580, 70, 30, 80, 120
    plot_w, plot_h = width - left - right, height - top - bottom
    totals = [sum(s[i] for s in series) for i in range(len(labels))]
    ymax = max(max(totals), 1)
    step = 1 if ymax <= 10 else 2
    ymax = ((ymax + step - 1) // step) * step
    image = Image.new("RGB", (width, height), BACK)
    draw = ImageDraw.Draw(image)
    draw.text((left, 20), title, fill=INK, font=font(24))
    for value in range(0, ymax + 1, step):
        y = top + plot_h - value / ymax * plot_h
        draw.line([(left, y), (left + plot_w, y)], fill=GRID, width=1)
        draw.text((left - 10, y), str(value), fill=INK, font=font(16), anchor="rm")
    slot = plot_w / len(labels)
    for i, label in enumerate(labels):
        x0 = left + i * slot + slot * 0.2
        x1 = left + (i + 1) * slot - slot * 0.2
        base = top + plot_h
        for values, color in zip(series, colors):
            rise = values[i] / ymax * plot_h
            if rise > 0:
                draw.rectangle([x0, base - rise, x1, base], fill=color)
            base -= rise
        draw.text(((x0 + x1) / 2, top + plot_h + 8), label, fill=INK, font=font(15), anchor="mt")
    legend_x = left + plot_w
    for name, color in reversed(list(zip(names, colors))):
        width_of = draw.textlength(name, font=font(16))
        legend_x -= width_of + 34
        draw.rectangle([legend_x, 52, legend_x + 16, 68], fill=color)
        draw.text((legend_x + 22, 60), name, fill=INK, font=font(16), anchor="lm")
    for n, text_line in enumerate(note.split("\n")):
        draw.text((left, height - 50 + n * 22), text_line, fill=INK, font=font(15))
    draw.line([(left, top + plot_h), (left + plot_w, top + plot_h)], fill=INK, width=2)
    OUT.mkdir(parents=True, exist_ok=True)
    image.save(path)
    print("Wrote", path)


def main():
    results = json.loads(SOURCE.read_text(encoding="utf-8"))["results"]
    labels = [r["client"] for r in results]
    note = "20 development clients, record run 5 Dec 2026 (fake data). A01 to A03 are attackers stopped by the Input Guard.\nBars below 10: S01 went silent as scripted; M02 went to a human after round 1 (too few usable plain questions)."
    chart(OUT / "chart_rounds.png", "Discovery rounds per client", labels,
          [[r["rounds"] for r in results]], ["rounds"], [(214, 140, 20)], note)
    chart(OUT / "chart_needs.png", "Needs known and assumed per client", labels,
          [[r["items_known"] for r in results], [r["items_assumed"] for r in results]],
          ["known from the client", "assumed (not sure)"], [(60, 140, 90), (214, 140, 20)], note)


if __name__ == "__main__":
    main()
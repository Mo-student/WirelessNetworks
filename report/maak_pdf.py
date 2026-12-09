"""Zet VERSLAG.md om naar VERSLAG.pdf (A4).

Gebruik:  uv run --with markdown python maak_pdf.py
Nodig: Brave, Chrome of Edge (headless printen naar PDF).
"""
import pathlib, re, subprocess, sys
import markdown

HIER = pathlib.Path(__file__).resolve().parent
BROWSERS = [
    r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

CSS = """
@page { size: A4; margin: 17mm 18mm 16mm 18mm;
  @bottom-right { content: counter(page); font: 8.5pt Arial, sans-serif; color: #777; } }
html { font: 10pt/1.42 Calibri, Carlito, "Segoe UI", Arial, sans-serif; color: #1d2229; }
body { margin: 0; }
h1 { font-size: 19pt; line-height: 1.15; margin: 0 0 3pt; color: #12324f; }
h1 + p { color: #555; margin: 0 0 8pt; padding-bottom: 6pt; border-bottom: 1.5pt solid #12324f; }
h2 { font-size: 12.5pt; color: #12324f; margin: 13pt 0 4pt; break-after: avoid; }
p { margin: 0 0 6pt; }
ul { margin: 0 0 6pt; padding-left: 16pt; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 8pt; font-size: 9pt; break-inside: avoid; }
th, td { border: 0.6pt solid #c7ced6; padding: 2.5pt 5pt; vertical-align: top; text-align: left; }
th { background: #e8eef5; }
code { font: 8.6pt Consolas, "Courier New", monospace; background: #f1f3f5; padding: 0 2pt; border-radius: 2pt; }
pre { background: #f4f6f8; border: 0.6pt solid #d6dbe0; border-radius: 3pt; padding: 5pt 7pt;
      margin: 3pt 0 8pt; break-inside: avoid; white-space: pre-wrap; }
pre code { background: none; padding: 0; font-size: 8.2pt; line-height: 1.35; }
blockquote { margin: 4pt 0 8pt; padding: 4pt 8pt; background: #fff6d6; border-left: 3pt solid #e0a800; }
blockquote p { margin: 0; }
p.fig { text-align: center; margin: 6pt 0 2pt; break-after: avoid; }
p.fig img { max-width: 100%; }
p.cap { text-align: center; font-size: 8.8pt; color: #555; font-style: italic; margin: 0 0 9pt; }
hr { break-after: page; border: 0; margin: 0; }
a { color: #1a5aa6; text-decoration: none; word-break: break-all; }
"""

# Breedte per figuur (in de PDF)
BREEDTE = {"architectuur.svg": "100%", "pico_breadboard.svg": "62%", "ttn-live-data.png": "100%"}


def main():
    md = (HIER / "VERSLAG.md").read_text(encoding="utf-8")
    md = re.sub(r"^\*(Figuur [^\n]*)\*$", r'<p class="cap">\1</p>', md, flags=re.M)

    def img(m):
        alt, src = m.group(1), m.group(2)
        w = BREEDTE.get(pathlib.Path(src).name, "100%")
        return f'<p class="fig"><img src="{src}" alt="{alt}" style="width:{w}"></p>'

    md = re.sub(r"^!\[([^\]]*)\]\(([^)]+)\)$", img, md, flags=re.M)
    body = markdown.markdown(md, extensions=["tables", "fenced_code"])
    html = f'<!DOCTYPE html><html lang="nl"><head><meta charset="utf-8"><title>Verslag Lab BLE &amp; LoRa</title><style>{CSS}</style></head><body>{body}</body></html>'
    tmp = HIER / "_verslag.html"
    tmp.write_text(html, encoding="utf-8")

    browser = next((b for b in BROWSERS if pathlib.Path(b).exists()), None)
    if not browser:
        sys.exit("Geen Brave/Chrome/Edge gevonden.")
    pdf = HIER / "VERSLAG.pdf"
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", tmp.as_uri()], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    tmp.unlink()
    print("klaar:", pdf)


if __name__ == "__main__":
    main()

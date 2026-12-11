"""Gera os SVGs do README no estilo "console monocromático".

Todo texto é convertido em contornos (as fontes não carregam dentro de <img> no
GitHub). Requer `fonttools`:  pip install fonttools && python scripts/design/build.py
"""

import math
from html import escape
import re
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[2]
FONTS = Path(__file__).resolve().parent / "fonts"
OUT = ROOT / "assets"

# Paleta (tema escuro)
VOID, CARBON = "#080808", "#141414"
PHOSPHOR, DUST, ANALOG, INK = "#f5f3ed", "#cbc8be", "#85837d", "#55534f"
LINE, LINE_SOFT = "#2b2a27", "#1c1c1a"


# ---------------------------------------------------------------- texto em path
class Face:
    def __init__(self, key, font):
        self.key, self.font = key, font
        self.cmap = font.getBestCmap()
        self.gs = font.getGlyphSet()
        self.upm = font["head"].unitsPerEm
        self.hmtx = font["hmtx"]
        self.used = {}

    def glyph(self, ch):
        name = self.cmap.get(ord(ch)) or self.cmap.get(ord("?"))
        if name not in self.used:
            pen = SVGPathPen(self.gs)
            self.gs[name].draw(pen)
            self.used[name] = (f"{self.key}{len(self.used)}", pen.getCommands())
        return name, self.used[name][0]

    def width(self, text, size, track=0.0):
        adv = sum(self.hmtx[self.cmap.get(ord(c)) or self.cmap[ord("?")]][0] for c in text)
        return adv * size / self.upm + track * max(len(text) - 1, 0)


def load(path, key, wght=None):
    f = TTFont(path)
    if wght is not None:
        f = instantiateVariableFont(f, {"wght": wght})
    return Face(key, f)


SG = load(FONTS / "SpaceGrotesk.ttf", "s", 500)
SGL = load(FONTS / "SpaceGrotesk.ttf", "l", 400)
MONO = load(FONTS / "PlexMono.ttf", "m")
MONOB = load(FONTS / "PlexMonoMed.ttf", "b")


class Doc:
    def __init__(self, w, h, title, desc):
        self.w, self.h, self.title, self.desc = w, h, title, desc
        self.body, self.faces, self.css = [], set(), ""

    def add(self, s):
        self.body.append(s)

    def text(self, s, face, size, x, y, fill=PHOSPHOR, track=0.0, anchor="start", cls=""):
        self.faces.add(face)
        if anchor != "start":
            w = face.width(s, size, track)
            x -= w if anchor == "end" else w / 2
        k = size / face.upm
        parts, cx = [], x
        for ch in s:
            name, gid = face.glyph(ch)
            if ch != " ":
                parts.append(f'<use href="#{gid}" x="{cx / k:.0f}"/>')
            cx += face.hmtx[name][0] * k + track
        c = f' class="{cls}"' if cls else ""
        self.add(f'<g{c} fill="{fill}" transform="translate(0 {y:.1f}) scale({k:.5f} {-k:.5f})">{"".join(parts)}</g>')
        return cx - x

    def render(self):
        defs = []
        for f in self.faces:
            for gid, cmd in f.used.values():
                if cmd:
                    defs.append(f'<path id="{gid}" d="{cmd}"/>')
            f.used.clear()
        css = f"<style>{self.css}@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}.motion{{display:none}}}}</style>" if self.css else ""
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" aria-labelledby="t d">\n'
                f'<title id="t">{escape(self.title)}</title>\n<desc id="d">{escape(self.desc)}</desc>\n'
                f'<!-- Texto em contornos: Space Grotesk e IBM Plex Mono (SIL OFL 1.1). -->\n'
                f'{css}<defs>{"".join(defs)}</defs>\n' + "\n".join(self.body) + "\n</svg>\n")

    def save(self, name):
        path = OUT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.render(), encoding="utf-8")
        print(f"{name}: {path.stat().st_size / 1024:.1f} KB")


def ticks(d, x, y, w, h, n=10, color=ANALOG):
    """Marcas de canto, como uma moldura de figura técnica."""
    p = (f"M{x} {y + n}V{y}H{x + n} M{x + w - n} {y}H{x + w}V{y + n} "
         f"M{x + w} {y + h - n}V{y + h}H{x + w - n} M{x + n} {y + h}H{x}V{y + h - n}")
    d.add(f'<path d="{p}" fill="none" stroke="{color}" stroke-width="1.2"/>')


def frame(d, x, y, w, h, fill=None, stroke=LINE):
    f = fill or "none"
    d.add(f'<rect x="{x + .5}" y="{y + .5}" width="{w - 1}" height="{h - 1}" fill="{f}" stroke="{stroke}"/>')


def chip(d, label, x, y, size=11, pad=9, h=26, solid=False):
    w = MONO.width(label, size, 1.1) + pad * 2
    if solid:
        d.add(f'<rect x="{x}" y="{y}" width="{w:.1f}" height="{h}" fill="{PHOSPHOR}"/>')
    else:
        d.add(f'<rect x="{x + .5}" y="{y + .5}" width="{w - 1:.1f}" height="{h - 1}" fill="none" stroke="{INK}"/>')
    d.text(label, MONO, size, x + pad, y + h / 2 + size * .36, VOID if solid else DUST, 1.1)
    return w


def wrap(text, face, size, width):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if face.width(trial, size) > width and cur:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur]


# ------------------------------------------------------------------ monograma
def monogram_paths():
    s = (OUT / "ag-monogram.svg").read_text()
    return re.findall(r'<path d="([^"]+)"', s)


def monogram(d, cx, cy, width, fill=PHOSPHOR):
    # bbox do traçado original (unidades do potrace / 10): x 117..1597, y 97..1400
    k = width / 1480
    h = 1303 * k
    tx, ty = cx - width / 2 - 117 * k, cy - h / 2 - 97 * k
    paths = "".join(f'<path d="{p}"/>' for p in monogram_paths())
    d.add(f'<g fill="{fill}" transform="translate({tx:.2f} {ty:.2f}) scale({k:.5f}) translate(0 1440) scale(.1 -.1)">{paths}</g>')
    return h


# ---------------------------------------------------------------------- header
def header():
    W, H = 1120, 560
    d = Doc(W, H, "Antonio Gabriel — Engenharia de backend e IA aplicada",
            "Cabeçalho monocromático com o monograma AG dentro de uma figura técnica com campo de meio-tom, "
            "o nome Antonio Gabriel, o cargo de engenheiro de backend e IA aplicada e a frase Tecnologia com clareza.")
    d.css = (".blink{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}"
             ".scan{animation:scan 7s cubic-bezier(.45,0,.55,1) infinite}@keyframes scan{0%{transform:translateY(0)}50%{transform:translateY(386px)}100%{transform:translateY(0)}}"
             ".rise{animation:rise 1.1s cubic-bezier(.16,1,.3,1) both}@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}"
             ".spin{transform-origin:856px 282px;animation:spin 60s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}")
    d.add(f'<rect width="{W}" height="{H}" fill="{VOID}"/>')
    # grade de fundo
    grid = "".join(f"M{x} 0V{H}" for x in range(40, W, 40)) + "".join(f"M0 {y}H{W}" for y in range(40, H, 40))
    d.add(f'<path d="{grid}" stroke="{LINE_SOFT}" stroke-width=".6"/>')
    frame(d, 0, 0, W, H, stroke=LINE)

    # barra superior
    d.add(f'<path d="M0 48.5H{W}M0 {H - 40.5}H{W}" stroke="{LINE}"/>')
    d.add(f'<rect x="32" y="19" width="10" height="10" fill="{PHOSPHOR}"/>')
    d.text("AG / SYSTEMS", MONOB, 12, 52, 29, PHOSPHOR, 2)
    d.text("BACKEND · AGENTES · AUTOMAÇÃO", MONO, 11, W / 2, 29, ANALOG, 1.6, "middle")
    d.text("PT-BR  |  JOÃO PESSOA, BR", MONO, 11, W - 32, 29, DUST, 1.6, "end")

    # coluna esquerda
    d.add('<g class="rise">')
    d.text("INDEX // 00 — README", MONO, 12, 48, 118, ANALOG, 1.8)
    d.text("Antonio", SG, 92, 44, 222, PHOSPHOR, -2.5)
    d.text("Gabriel", SG, 92, 44, 312, PHOSPHOR, -2.5)
    d.text("Engenheiro de Backend & IA Aplicada", SGL, 23, 48, 364, DUST, -.2)
    d.add(f'<path d="M48 392.5H96" stroke="{PHOSPHOR}" stroke-width="1.5"/>')
    w = d.text("Tecnologia com clareza.", MONO, 14, 48, 424, PHOSPHOR, .4)
    d.add(f'<rect class="blink" x="{48 + w + 6:.1f}" y="412" width="8" height="15" fill="{PHOSPHOR}"/>')
    x = 48
    for i, label in enumerate(["Backend & APIs", "Agentes de IA", "Automação"], 1):
        d.text(f"0{i} /", MONO, 11, x, 478, ANALOG, 1.2)
        x += 36
        x += d.text(label.upper(), MONO, 11, x, 478, DUST, 1.2) + 30
    d.add("</g>")

    # figura da direita
    fx, fy, fw, fh = 640, 88, 432, 388
    cx, cy = fx + fw / 2, fy + 194
    d.add(f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" fill="{CARBON}"/>')
    frame(d, fx, fy, fw, fh, stroke=LINE)
    ticks(d, fx - 6, fy - 6, fw + 12, fh + 12, 12, ANALOG)

    # campo de meio-tom: interferência de duas ondas, atenuado no centro
    dots, step = [], 11
    for gy in range(fy + 8, fy + fh - 4, step):
        for gx in range(fx + 8, fx + fw - 4, step):
            dx, dy = gx - cx, gy - cy
            r = math.hypot(dx, dy)
            wave = .5 + .5 * math.sin(r / 15 - math.atan2(dy, dx) * 2)
            fade = min(1, max(0, (r - 112) / 70)) * max(0, 1 - r / 290)
            rad = 2.3 * wave * fade
            if rad > .35:
                dots.append(f"M{gx - rad:.1f} {gy}a{rad:.1f} {rad:.1f} 0 1 0 {2 * rad:.1f} 0a{rad:.1f} {rad:.1f} 0 1 0 {-2 * rad:.1f} 0")
    d.add(f'<path d="{"".join(dots)}" fill="{PHOSPHOR}" opacity=".38"/>')

    # retícula
    d.add(f'<g fill="none" stroke="{INK}" stroke-width=".8">'
          f'<circle cx="{cx}" cy="{cy}" r="132"/>'
          f'<path d="M{cx - 160} {cy}H{cx - 142}M{cx + 142} {cy}H{cx + 160}M{cx} {cy - 160}V{cy - 142}M{cx} {cy + 142}V{cy + 160}"/></g>')
    d.add(f'<g class="spin"><circle cx="{cx}" cy="{cy}" r="148" fill="none" stroke="{ANALOG}" stroke-width=".8" stroke-dasharray="2 9"/>'
          f'<rect x="{cx - 3}" y="{cy - 151}" width="6" height="6" fill="{PHOSPHOR}"/></g>')
    monogram(d, cx, cy + 4, 176)

    # varredura
    d.add(f'<g class="motion"><rect class="scan" x="{fx + 1}" y="{fy + 1}" width="{fw - 2}" height="1" fill="{PHOSPHOR}" opacity=".35"/></g>')

    # legendas da figura
    d.text("FIG. 01 — AG MONOGRAM", MONO, 10.5, fx + 16, fy + 24, DUST, 1.4)
    d.text("NODE 0x4147", MONO, 10.5, fx + fw - 16, fy + 24, ANALOG, 1.4, "end")
    d.text("LINKS :: API -> AGENT -> AUTOMATION", MONO, 10.5, fx + 16, fy + fh - 34, ANALOG, 1.2)
    d.text("HANDOFF :: CORE ONLINE", MONO, 10.5, fx + 16, fy + fh - 16, PHOSPHOR, 1.2)
    d.add(f'<rect class="blink" x="{fx + fw - 26}" y="{fy + fh - 26}" width="10" height="10" fill="{PHOSPHOR}"/>')

    # rodapé
    d.text("§ 00", MONO, 11, 32, H - 15, ANALOG, 1.6)
    d.text("+4 ANOS EM PRODUÇÃO  ·  LIZARDTI", MONO, 11, W / 2, H - 15, DUST, 1.6, "middle")
    d.text("SEQ 2412", MONO, 11, W - 32, H - 15, ANALOG, 1.6, "end")
    d.save("profile-header.svg")


# ---------------------------------------------------------- cabeçalhos de seção
def section(num, title, meta, name):
    W, H, p = 900, 76, 24
    d = Doc(W, H, f"§ {num} — {title}", f"Cabeçalho da seção {num}: {title}.")
    d.add(f'<rect width="{W}" height="{H}" fill="{VOID}"/>')
    frame(d, 0, 0, W, H)
    d.add(f'<rect x="0" y="0" width="3" height="{H}" fill="{PHOSPHOR}"/>')
    d.text(f"§ {num}", MONO, 13, p, 46, ANALOG, 1.6)
    d.text(title, SG, 30, p + 62, 48.5, PHOSPHOR, -.6)
    d.text(meta, MONO, 11, W - p, 46, ANALOG, 1.6, "end")
    d.save(f"sections/{name}.svg")


# --------------------------------------------------------------------- stack
STACK = [
    ("A", "BACKEND & DADOS", ["Python", "FastAPI", "NestJS", "PostgreSQL", "Redis", "Supabase", "asyncpg", "Prisma", "Oracle / TOTVS"]),
    ("B", "IA & AGENTES", ["LangGraph", "LangChain", "Jangada AI", "FastMCP", "Anthropic SDK", "OpenRouter", "Unsloth", "LoRA", "Qwen"]),
    ("C", "FRONTEND", ["Next.js", "React", "TypeScript"]),
    ("D", "AUTOMAÇÃO", ["n8n", "Evolution API", "ZPro / WABA"]),
    ("E", "INFRAESTRUTURA", ["Docker", "Linux", "Traefik", "Portainer", "Tailscale"]),
    ("F", "DEV & DOCS", ["Git", "GitHub", "VS Code", "Scalar"]),
]


def stack():
    W, pad, lx = 900, 28, 250
    rows, y = [], 70
    for key, label, items in STACK:
        lines, x = 1, lx
        for it in items:
            w = MONO.width(it.upper(), 11, 1.1) + 18
            if x + w > W - pad:
                lines, x = lines + 1, lx
            x += w + 8
        rows.append((key, label, items, y))
        y += lines * 34 + 22
    H = y + 34
    alt = "; ".join(f"{label.title()}: {', '.join(items)}" for _, label, items in STACK)
    d = Doc(W, H, "Stack técnica", alt)
    d.add(f'<rect width="{W}" height="{H}" fill="{VOID}"/>')
    frame(d, 0, 0, W, H)
    d.text("FIG. 02 — STACK MAP", MONO, 10.5, pad, 32, DUST, 1.4)
    d.text(f"{sum(len(i) for *_, i in STACK)} MÓDULOS · 6 BARRAMENTOS", MONO, 10.5, W - pad, 32, ANALOG, 1.4, "end")
    d.add(f'<path d="M0 48.5H{W}" stroke="{LINE}"/>')
    for n, (key, label, items, ry) in enumerate(rows):
        if n:
            d.add(f'<path d="M{pad} {ry - 11.5}H{W - pad}" stroke="{LINE_SOFT}"/>')
        d.add(f'<rect x="{pad}" y="{ry + 7}" width="8" height="8" fill="{PHOSPHOR if n == 0 else INK}"/>')
        d.text(f"{key} /", MONO, 11, pad + 18, ry + 15.5, ANALOG, 1.2)
        d.text(label, MONOB, 11, pad + 50, ry + 15.5, PHOSPHOR, 1.4)
        x, cy = lx, ry - 2
        for it in items:
            w = MONO.width(it.upper(), 11, 1.1) + 18
            if x + w > W - pad:
                x, cy = lx, cy + 34
            chip(d, it.upper(), x, cy)
            x += w + 8
    d.text("ROM 24.12 :: MONO-BUS CHECK OK", MONO, 10.5, pad, H - 14, ANALOG, 1.2)
    d.save("stack.svg")


# ------------------------------------------------------------------ projetos
PROJECTS = [
    ("SYS_001", "Agente conversacional", "ARQUITETURA · AGENTE + MCP",
     "Canal de mensageria conectado a um agente de IA que consulta sistemas internos em tempo real por meio de um servidor MCP.",
     ["CANAL", "AGENTE", "MCP", "DADOS"], "FastMCP · FastAPI · PostgreSQL · Evolution API"),
    ("SYS_002", "Assistente com tools", "ARQUITETURA · TOOL CALLING",
     "LLM orquestra um conjunto de ferramentas especializadas; cada uma acessa os dados por uma camada repository, isolando o modelo do banco.",
     ["PERGUNTA", "LLM", "TOOLS", "REPOSITORY"], "Anthropic SDK · FastAPI · PostgreSQL"),
    ("SYS_003", "Pipeline de mensageria", "ARQUITETURA · AUTOMAÇÃO",
     "Fila de envios em múltiplos canais com normalização dos dados, tratamento de fuso horário e retentativas automáticas.",
     ["FILA", "NORMALIZA", "ENVIA", "RETENTA"], "n8n · Evolution API · WABA · Redis"),
    ("SYS_004", "Text-to-SQL", "ARQUITETURA · FINE-TUNING",
     "Modelo open-weight ajustado com LoRA para traduzir perguntas em linguagem natural para SQL sobre um esquema de ERP com milhares de tabelas.",
     ["PERGUNTA", "LLM + LORA", "SQL", "ERP"], "Qwen · Unsloth · LoRA · Oracle"),
]


def project(sid, name, kind, desc, flow, stack_line, idx):
    W, H, p = 440, 300, 24
    d = Doc(W, H, f"{sid} — {name}", f"{kind.title()}. {desc} Stack: {stack_line}.")
    d.add(f'<rect width="{W}" height="{H}" fill="{CARBON}"/>')
    frame(d, 0, 0, W, H)
    ticks(d, 4, 4, W - 8, H - 8, 8, INK)
    d.text(sid, MONOB, 11, p, 36, PHOSPHOR, 1.6)
    tag = "EM PRODUÇÃO"
    tw = MONO.width(tag, 10, 1.2) + 26
    d.add(f'<rect x="{W - p - tw:.1f}" y="21.5" width="{tw:.1f}" height="21" fill="none" stroke="{INK}"/>'
          f'<rect class="blink" x="{W - p - tw + 9:.1f}" y="29" width="6" height="6" fill="{PHOSPHOR}" style="animation-delay:{idx * .3}s"/>')
    d.text(tag, MONO, 10, W - p - tw + 20, 35.6, DUST, 1.2)
    d.text(name, SG, 27, p, 86, PHOSPHOR, -.5)
    d.text(kind, MONO, 10.5, p, 110, ANALOG, 1.6)
    for i, line in enumerate(wrap(desc, SGL, 14.5, W - 2 * p)):
        d.text(line, SGL, 14.5, p, 142 + i * 21, DUST)
    # fluxo
    x, fy = p, 218
    for i, step in enumerate(flow):
        w = chip(d, step, x, fy, 9.5, 7, 22, solid=(i == len(flow) - 1))
        x += w
        if i < len(flow) - 1:
            d.add(f'<path d="M{x + 3:.1f} {fy + 11}h10m-3 -3l3 3-3 3" fill="none" stroke="{ANALOG}"/>')
            x += 16
    d.add(f'<path d="M{p} 256.5H{W - p}" stroke="{LINE}"/>')
    d.text("STACK ::", MONO, 10, p, 278, ANALOG, 1.2)
    d.text(stack_line, MONO, 10, p + 64, 278, DUST, .4)
    d.save(f"projects/{sid.lower()}.svg")


# ------------------------------------------------------------------ processo
def process():
    W, H = 900, 250
    steps = [("01", "Entender", "Problema real, perto de quem usa."),
             ("02", "Modelar", "Dados, contratos e limites claros."),
             ("03", "Integrar", "APIs, agentes e MCP em produção."),
             ("04", "Observar", "Medir, ajustar e manter de pé.")]
    d = Doc(W, H, "Como eu construo",
            "Processo em quatro etapas: " + "; ".join(f"{n} {t}: {s}" for n, t, s in steps))
    d.add(f'<rect width="{W}" height="{H}" fill="{VOID}"/>')
    frame(d, 0, 0, W, H)
    d.text("FIG. 03 — BUILD LOOP", MONO, 10.5, 28, 32, DUST, 1.4)
    d.text("SPEC -> CODE -> [TEST] -> SHIP", MONO, 10.5, W - 28, 32, ANALOG, 1.2, "end")
    d.add(f'<path d="M0 48.5H{W}" stroke="{LINE}"/>')
    cw = (W - 56) / 4
    for i, (n, t, s) in enumerate(steps):
        x = 28 + i * cw
        if i:
            d.add(f'<path d="M{x:.1f} 72V196" stroke="{LINE}"/>')
        tx = x + (18 if i else 0)
        d.text(n, MONO, 12, tx, 92, ANALOG, 1.4)
        d.text(t, SG, 24, tx, 130, PHOSPHOR, -.4)
        for j, line in enumerate(wrap(s, SGL, 14, cw - 36)):
            d.text(line, SGL, 14, tx, 160 + j * 20, DUST)
    d.add(f'<path d="M28 220.5H{W - 28}" stroke="{LINE_SOFT}"/>')
    d.add(f'<path d="M{W - 28} 220.5v-6M28 220.5v-6" stroke="{ANALOG}"/>')
    d.add(f'<g class="motion"><rect class="run" x="28" y="219" width="60" height="3" fill="{PHOSPHOR}"/></g>')
    d.css = f".run{{animation:run 6s cubic-bezier(.65,0,.35,1) infinite}}@keyframes run{{0%{{transform:translateX(0)}}50%{{transform:translateX({W - 116}px)}}100%{{transform:translateX(0)}}}}"
    d.save("process.svg")


def contact():
    W, H = 900, 150
    d = Doc(W, H, "Contato", "Tem uma ideia em mente? Vamos conversar.")
    d.css = ".blink{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}"
    d.add(f'<rect width="{W}" height="{H}" fill="{CARBON}"/>')
    frame(d, 0, 0, W, H)
    ticks(d, 6, 6, W - 12, H - 12, 10, INK)
    d.text("TRANSMISSÃO ABERTA", MONO, 10.5, 32, 42, ANALOG, 1.6)
    w = d.text("Tem uma ideia em mente?", SG, 36, 32, 94, PHOSPHOR, -.8)
    d.add(f'<rect class="blink" x="{32 + w + 8:.1f}" y="68" width="14" height="28" fill="{PHOSPHOR}"/>')
    d.text("Vamos conversar ↗".replace("↗", "->"), MONO, 13, 32, 124, DUST, .6)
    monogram(d, W - 92, H / 2, 72, INK)
    d.save("contact.svg")


if __name__ == "__main__":
    header()
    for args in [("01", "Stack", "6 BARRAMENTOS", "01-stack"),
                 ("02", "Arquiteturas em produção", "SYS_001 — SYS_004", "02-projects"),
                 ("03", "Como eu construo", "BUILD LOOP", "03-process"),
                 ("04", "Atividade no GitHub", "TELEMETRY · LIVE", "04-activity"),
                 ("05", "Formação", "LOG", "05-education")]:
        section(*args)
    stack()
    for i, p in enumerate(PROJECTS):
        project(*p, i)
    process()
    contact()

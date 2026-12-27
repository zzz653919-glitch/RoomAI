import io, json, os, pathlib
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, Spacer
from reportlab.graphics.shapes import Drawing, Polygon, Rect, String, Line
from xml.sax.saxutils import escape
from . import layout

FONT = "Helvetica"
for p in (os.getenv("PDF_FONT", ""), "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
          "/Library/Fonts/Arial Unicode.ttf", "C:/Windows/Fonts/arial.ttf"):
    if p and os.path.exists(p):
        pdfmetrics.registerFont(TTFont("Uni", p)); FONT = "Uni"; break

L = {"en": dict(dims="Room dimensions", w="Width", d="Depth", h="Height", item="Furniture", size="W × D × H (m)",
                pos="Position x, z (m)", src="Dimension source", price="Price", plan="Placement plan",
                concept="Design concepts", measured="measured", user="user-provided", estimated="ESTIMATED",
                note="Estimated values are not verified measurements. Check on site before buying or building."),
     "uz": dict(dims="Xona o‘lchamlari", w="Eni", d="Chuqurligi", h="Balandligi", item="Mebel", size="E × Ch × B (m)",
                pos="Joylashuv x, z (m)", src="O‘lcham manbasi", price="Narx", plan="Joylashtirish rejasi",
                concept="Dizayn konsepsiyalari", measured="o‘lchangan", user="foydalanuvchi kiritgan", estimated="TAXMINIY",
                note="Taxminiy qiymatlar tasdiqlangan o‘lchov emas. Sotib olish yoki qurishdan oldin joyida tekshiring."),
     "ru": dict(dims="Размеры комнаты", w="Ширина", d="Глубина", h="Высота", item="Мебель", size="Ш × Г × В (м)",
                pos="Позиция x, z (м)", src="Источник размера", price="Цена", plan="План расстановки",
                concept="Концепции дизайна", measured="измерено", user="указано пользователем", estimated="ОЦЕНКА",
                note="Оценочные значения не являются измерениями. Проверьте на месте перед покупкой.")}

I18N = pathlib.Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n"

def names(lang) -> dict:
    """Same translation files as the web app."""
    f = I18N / f"{lang if lang in L else 'uz'}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

def plan(scene, maxw=460, maxh=380):
    r = scene["room"]; k = min(maxw / r["width"], maxh / r["depth"])
    W, D = r["width"]*k, r["depth"]*k
    d = Drawing(W, D + 4)
    d.add(Rect(0, 0, W, D, fillColor=colors.HexColor("#faf9f7"), strokeColor=colors.HexColor("#333333"), strokeWidth=2))
    pt = lambda x, z: (x*k, D - z*k)
    for n, it in enumerate(scene["items"], 1):
        pts = [c for x, z in layout.poly(it) for c in pt(x, z)]
        d.add(Polygon(pts, fillColor=colors.HexColor(it["color"]), strokeColor=colors.HexColor("#444444"), strokeWidth=.6))
        cx, cz = pt(it["x"], it["z"]); d.add(String(cx - 3, cz - 3, str(n), fontName=FONT, fontSize=8))
    for o in scene["openings"]:
        a, b = o["offset"], o["offset"] + o["width"]; w, dp = r["width"], r["depth"]
        p, q = {"back": ((a, 0), (b, 0)), "front": ((a, dp), (b, dp)),
                "left": ((0, a), (0, b)), "right": ((w, a), (w, b))}[o["wall"]]
        d.add(Line(*pt(*p), *pt(*q), strokeWidth=5,
                   strokeColor=colors.HexColor("#4a90c2" if o["type"] == "window" else "#b5651d")))
    return d

def report(project, concepts, lang="uz") -> bytes:
    t = L.get(lang, L["uz"]); tr = names(lang); ss = getSampleStyleSheet()
    for s in ss.byName.values(): s.fontName = FONT
    P = lambda s, st="BodyText": Paragraph(escape(str(s)), ss[st])
    scene = project["scene"]; r = scene["room"]
    grid = [("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#cccccc")), ("FONTNAME", (0, 0), (-1, -1), FONT),
            ("FONTSIZE", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "TOP")]
    story = [P(project["name"], "Title"), P(project["description"]), P(t["dims"], "Heading2"),
             Table([[t["w"], t["d"], t["h"], t["src"]],
                    [f'{r["width"]:.2f} m', f'{r["depth"]:.2f} m', f'{r["height"]:.2f} m', t[r["source"]]]], style=grid),
             Spacer(1, 8), P(t["note"]), P(t["plan"], "Heading2"), plan(scene), Spacer(1, 8)]
    rows = [["#", t["item"], t["size"], t["pos"], t["src"], t["price"]]]
    for n, i in enumerate(scene["items"], 1):
        rows.append([n, P(tr.get(i["name"], i["name"])), f'{i["w"]:.2f} × {i["d"]:.2f} × {i["h"]:.2f}', f'{i["x"]:.2f}, {i["z"]:.2f}',
                     P(t[i["source"]]), "—" if i["price"] is None else f'{i["price"]:g}'])
    story.append(Table(rows, style=grid, colWidths=[18, 120, 100, 80, 110, 50], repeatRows=1))
    if concepts:
        story.append(P(t["concept"], "Heading2"))
        for c in concepts:
            story.append(P(f'{tr.get(c["data"]["kind"], c["data"]["kind"])} · {tr.get(c["style"], c["style"])} · '
                           f'{", ".join(tr.get(m, m) for m in c["data"]["new_items"]) or "—"}'))
            if c["data"].get("explanation"): story.append(P(c["data"]["explanation"]))
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, title=project["name"]).build(story)
    return buf.getvalue()

"""Design vocabulary and LLM instructions."""
ROOMS = ["Bedroom", "Living room", "Kitchen", "Bathroom", "Office", "Dining room", "Children's room"]
STYLES = ["Modern", "Minimalist", "Scandinavian", "Luxury", "Classic", "Industrial", "Japanese",
          "Japandi", "Loft", "Contemporary", "Futuristic", "Traditional"]

# tool id -> (label, needs a selected area, what to change)
TOOLS = {
    "redesign": ("Full redesign", False, "redesign the whole room"),
    "furniture": ("Replace furniture", True, "replace the selected furniture with a new piece"),
    "walls": ("Wall colour", True, "repaint or re-finish the selected walls"),
    "floor": ("Floor", True, "install a new floor in the selected area"),
    "ceiling": ("Ceiling", True, "redesign the selected ceiling"),
    "window": ("Windows & curtains", True, "redesign the selected window and curtains"),
    "inpaint": ("Edit area", True, "change the selected area as described"),
    "lighting": ("Lighting", False, "redesign the lighting and light fixtures only"),
    "decorate": ("Decorate", False, "add tasteful decor, plants, textiles and art, keeping furniture"),
}

DESIGNER_SYSTEM = """You are an interior designer writing instructions for the SDXL image model.
Reply with ONE JSON object and nothing else:
{"positive": "comma-separated photographic description, max 60 words, English",
 "negative": "things to avoid, max 25 words",
 "summary": "2-3 sentences describing the design for the client",
 "palette": ["#rrggbb"],
 "furniture": ["recommendation"],
 "arrangement": ["placement tip"]}
The client may write in any language; positive and negative must be English.
For an edit of a selected area, positive describes only what should appear inside that area.
Never change walls, windows or doors' positions."""

VISION_SYSTEM = """You analyse a photo of a room. Reply with ONE JSON object and nothing else:
{"room_type": "", "lighting": "", "structure": "walls, windows, doors, ceiling, floor",
 "items": [{"name": "", "box": [x0, y0, x1, y1]}],
 "suggestions": ["furniture arrangement or design suggestion"]}
box coordinates are integers from 0 to 1000 relative to the image width and height.
List at most 12 clearly visible items."""


def designer_request(s: dict) -> str:
    lines = [
        f"Room type: {s['room_type']}",
        f"Style: {s['style']}",
        f"Task: {TOOLS[s['tool']][2]}",
        f"Preferred colours: {', '.join(s.get('colors') or []) or 'designer choice'}",
        f"Furniture style: {s.get('furniture_style') or 'match the room style'}",
        f"Client request: {s.get('description') or 'none'}",
    ]
    if s.get("analysis"):
        lines.append(f"Observed in the photo: {s['analysis']}")
    return "\n".join(lines)


def template_prompt(s: dict) -> dict:
    """Used only when an admin has DISABLED the language model; labelled as such."""
    colors = ", ".join(s.get("colors") or [])
    parts = [f"{s['style']} {s['room_type'].lower()} interior", s.get("description"),
             s.get("furniture_style"), colors and f"colour palette {colors}",
             "photorealistic interior photography, natural light, detailed"]
    return {"positive": ", ".join(p for p in parts if p),
            "negative": "blurry, distorted, warped walls, low quality, text, watermark",
            "summary": "Language model disabled: the image prompt was built from your selections.",
            "palette": s.get("colors") or [], "furniture": [], "arrangement": []}


def clean_plan(plan: dict, settings: dict) -> dict:
    base = template_prompt(settings)
    out = {
        "positive": str(plan.get("positive") or base["positive"])[:600],
        "negative": str(plan.get("negative") or base["negative"])[:300],
        "summary": str(plan.get("summary") or "")[:800],
    }
    for key in ("palette", "furniture", "arrangement"):
        value = plan.get(key)
        out[key] = [str(v)[:200] for v in value[:8]] if isinstance(value, list) else []
    return out


def clean_analysis(raw: dict) -> dict:
    items = []
    for item in (raw.get("items") or [])[:12]:
        try:
            x0, y0, x1, y1 = (min(1000, max(0, float(v))) / 1000 for v in item["box"])
            if x1 > x0 and y1 > y0:
                items.append({"name": str(item["name"])[:60], "box": [x0, y0, x1, y1]})
        except (KeyError, TypeError, ValueError):
            continue
    return {
        "room_type": str(raw.get("room_type", ""))[:80],
        "lighting": str(raw.get("lighting", ""))[:300],
        "structure": str(raw.get("structure", ""))[:400],
        "items": items,
        "suggestions": [str(v)[:300] for v in (raw.get("suggestions") or [])[:8]],
    }

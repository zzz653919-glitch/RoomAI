"""Rule-based concepts: they work without any AI provider and are labelled as rule-based."""
import uuid
from . import layout
from .catalog import CATALOG, BY_KEY

#            walls      floor      fabric     wood       accent     material, lighting key
STYLES = {
 "minimalist":   ("#f4f3f0","#cfc6b8","#d8d5cf","#b9a890","#2f2f2f","linen","soft_hidden"),
 "scandinavian": ("#f2efe9","#d7b98e","#c9c5bb","#c8a57c","#6d8a96","wool","warm_layered"),
 "japandi":      ("#ebe5da","#b89a72","#cbbfae","#7a5c40","#4b5246","oak","paper_low"),
 "modern_classic":("#eae6df","#8e6c4e","#b7aa98","#5b4231","#8a7350","velvet","chandelier"),
 "luxury":       ("#e6e0d6","#4d3b30","#7b6d5f","#3c2a20","#b8975a","velvet","chandelier"),
 "industrial":   ("#bfbcb7","#6f5b4a","#5e5a55","#6b4a32","#2b2b2b","leather","track"),
 "mid_century":  ("#efe8da","#9c6b43","#4f7471","#8a5230","#c9862f","walnut","globe"),
 "boho":         ("#f1e6d6","#b98b60","#c4734f","#9b6b43","#5f7a55","rattan","warm_layered"),
 "mediterranean":("#f6f1e7","#c58c66","#e3d9c6","#9d7655","#2f6f95","linen","lantern"),
 "contemporary": ("#e8e8e6","#a99985","#8b8f93","#75624f","#1f3b4d","fabric","track"),
 "art_deco":     ("#e9dfcf","#3b2f2a","#1f4d46","#4a2f25","#c4a053","velvet","globe"),
 "organic_modern":("#eee8dd","#bfa07b","#d6cbb8","#8d6a48","#77705c","boucle","paper_low"),
}
WOOD = {"table", "cabinet", "shelf", "wardrobe", "bed", "kitchen"}
ESSENTIAL = {
 "living": ["sofa3","coffee_table","tv_stand","rug","floor_lamp","plant","armchair","bookshelf"],
 "bedroom": ["bed_double","nightstand","wardrobe","rug","dresser","floor_lamp","plant"],
 "children": ["bed_single","desk","chair","wardrobe","bookshelf","rug"],
 "office": ["desk","chair","bookshelf","sofa2","floor_lamp","plant"],
 "dining": ["dining_table","chair","chair","chair","chair","dresser","plant"],
 "kitchen": ["kitchen_run","fridge","dining_table","chair","chair"],
 "studio": ["bed_double","sofa2","coffee_table","wardrobe","kitchen_run","rug"],
 "bathroom": ["dresser","plant"],
 "other": ["sofa2","coffee_table","bookshelf","floor_lamp"],
}

def make_item(key, style, existing=False):
    c = BY_KEY[key]; s = STYLES[style]
    color = s[3] if c["category"] in WOOD else s[2]
    if c["category"] in ("decor", "lighting"): color = c["color"] if c["category"] == "decor" else s[4]
    return {"id": uuid.uuid4().hex[:10], "model": key, "name": key, "category": c["category"],
            "w": c["w"], "d": c["d"], "h": c["h"], "x": c["w"]/2, "z": c["d"]/2, "rot": 0,
            "color": color, "material": c["material"], "price": None, "source": "estimated", "existing": existing}

def missing(room_type, items, style):
    have = [i["model"] for i in items]; cats = {i["category"] for i in items}; out = []
    for key in ESSENTIAL.get(room_type, ESSENTIAL["other"]):
        c = BY_KEY[key]["category"]
        if key in have:
            have.remove(key)
        elif not (c in ("sofa", "bed", "wardrobe", "rug") and c in cats):
            out.append(make_item(key, style))
    return out

def concept(kind, scene, room_type, style):
    s = STYLES[style]; base = {**scene, "items": [dict(i) for i in scene["items"]]}
    added = []
    if kind == "hybrid":
        added = missing(room_type, base["items"], style)[:4]
        base["items"] += added
    elif kind == "redesign":
        base["items"] = [make_item(k, style) for k in ESSENTIAL.get(room_type, ESSENTIAL["other"])]
        added = base["items"]
    if kind != "optimize":
        base["wall_color"], base["floor_color"] = s[0], s[1]
        if kind == "hybrid":
            for i in base["items"]:
                if i["category"] == "rug": i["color"] = s[2]
    result = layout.arrangements(base, 1)[0]
    final = result["scene"]
    if kind != "optimize":
        # never keep a proposed *new* piece that did not fit
        drop = {i["id"] for i in added} & set(result["unplaced"])
        final["items"] = [i for i in final["items"] if i["id"] not in drop]
        added = [i for i in added if i["id"] not in drop]
        result["unplaced"] = [u for u in result["unplaced"] if u not in drop]
    prices = [i["price"] for i in final["items"] if not i["existing"]]
    return {"kind": kind, "style": style, "engine": "rules", "scene": final,
            "palette": list(s[:5]) if kind != "optimize" else [scene["wall_color"], scene["floor_color"]],
            "materials": s[5] if kind != "optimize" else None,
            "lighting": s[6] if kind != "optimize" else None,
            "new_items": [i["model"] for i in final["items"] if not i["existing"]],
            "unplaced": result["unplaced"], "issues": layout.validate(final),
            "budget": {"known_total": sum(p for p in prices if p is not None),
                       "unpriced": sum(1 for p in prices if p is None)}}

def concepts(scene, room_type, style):
    return [concept(k, scene, room_type, style) for k in ("optimize", "hybrid", "redesign")]

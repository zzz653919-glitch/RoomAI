# Procedural furniture: each entry is drawn from boxes by the frontend. Sizes in metres.
def m(key, category, w, d, h, color, material, rooms):
    return {"model": key, "category": category, "w": w, "d": d, "h": h, "color": color,
            "material": material, "rooms": rooms.split(), "price": None}

CATALOG = [
    m("sofa3", "sofa", 2.2, 0.95, 0.85, "#8d8a83", "fabric", "living studio"),
    m("sofa2", "sofa", 1.6, 0.9, 0.85, "#a89f91", "fabric", "living studio office"),
    m("bed_double", "bed", 1.7, 2.1, 0.95, "#d9d2c5", "wood", "bedroom studio"),
    m("bed_single", "bed", 1.0, 2.05, 0.9, "#cfd8dc", "wood", "bedroom children"),
    m("coffee_table", "table", 1.1, 0.6, 0.42, "#8a6a4a", "wood", "living studio"),
    m("nightstand", "table", 0.45, 0.4, 0.5, "#8a6a4a", "wood", "bedroom children"),
    m("dining_table", "table", 1.4, 0.85, 0.75, "#a07b55", "wood", "dining kitchen studio"),
    m("desk", "table", 1.3, 0.65, 0.75, "#b89570", "wood", "office children bedroom"),
    m("chair", "chair", 0.48, 0.5, 0.88, "#6f6a62", "wood", "dining office kitchen children"),
    m("armchair", "chair", 0.82, 0.85, 0.85, "#b5835a", "leather", "living bedroom"),
    m("wardrobe", "wardrobe", 1.6, 0.6, 2.2, "#e6e1d8", "laminate", "bedroom children studio"),
    m("tv_stand", "cabinet", 1.6, 0.42, 0.48, "#5c4a3a", "wood", "living studio bedroom"),
    m("dresser", "cabinet", 1.0, 0.48, 0.85, "#c7b198", "wood", "bedroom living dining bathroom"),
    m("bookshelf", "shelf", 0.9, 0.34, 1.9, "#8a6a4a", "wood", "living office children"),
    m("floor_lamp", "lighting", 0.4, 0.4, 1.6, "#2f2f2f", "metal", "living bedroom office studio"),
    m("rug", "rug", 2.2, 1.6, 0.012, "#c9bfae", "wool", "living bedroom children"),
    m("plant", "decor", 0.45, 0.45, 1.1, "#4f7a52", "ceramic", "living bedroom office dining"),
    m("kitchen_run", "kitchen", 2.4, 0.62, 0.9, "#e9e5dd", "laminate", "kitchen studio"),
    m("fridge", "kitchen", 0.7, 0.68, 1.85, "#d5d8da", "metal", "kitchen studio"),
]
BY_KEY = {c["model"]: c for c in CATALOG}

"""Browser scenarios E-H, J. Build the frontend first. Run: python tests/e2e.py [screenshot_dir]"""
import io, json, pathlib, sys
from playwright.sync_api import sync_playwright
from PIL import Image
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_backend import start

shots = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"); shots.mkdir(parents=True, exist_ok=True)
proc, url = start(); errors = []
photo = shots / "room.jpg"; Image.new("RGB", (900, 700), "#b7a58f").save(photo)
def ok(cond, label):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond: errors.append(label)
try:
    with sync_playwright() as p:
        b = p.chromium.launch(); page = b.new_page(viewport={"width": 1400, "height": 950}, accept_downloads=True)
        page.on("pageerror", lambda e: errors.append("pageerror " + str(e)))
        page.goto(url); page.wait_for_selector("h1")
        ok(page.is_visible("[data-testid=demo]"), "demo banner shown"); ok(page.inner_text("h1").startswith("Xonangizni"), "default language is Uzbek")
        page.screenshot(path=shots / "landing.png")
        page.select_option("header select", "en"); page.goto(url + "/#/login")
        page.click("text=Sign up"); page.fill("[name=email]", "e2e@example.com"); page.fill("[name=password]", "password123"); page.click("form button.btn-dark")
        page.wait_for_url("**/dashboard"); page.goto(url + "/#/new")
        page.fill("[name=name]", "My bedroom"); page.click("form button.btn-dark"); page.wait_for_url("**/project/**")
        pid = page.url.split("/")[-1]
        get = lambda: page.request.get(f"{url}/api/projects/{pid}").json()
        saved = lambda: (page.wait_for_timeout(900), page.wait_for_selector("[data-testid=save-status]:text-is('Saved')"))
        page.set_input_files("[data-testid=upload]", str(photo)); page.wait_for_selector("[data-testid=photo]")
        page.click("[data-testid=add-door]"); page.click("[data-testid=add-window]"); saved()
        ok(len(get()["scene"]["openings"]) == 2, "door and window saved")
        page.click("[data-tab=editor]")
        for m in ("sofa3", "coffee_table", "bookshelf", "bed_single"):
            page.select_option("[data-testid=add-item]", m); page.wait_for_timeout(120)
        saved(); ok(len(get()["scene"]["items"]) == 4, "furniture added")
        # E: drag the sofa with the mouse, seen from the top
        page.click("[data-item=bed_single]"); page.click("[data-testid=delete-item]"); saved()
        page.click("[data-item=sofa3]"); page.click("[data-view=top]")
        sofa = lambda: next(i for i in get()["scene"]["items"] if i["model"] == "sofa3")
        start_pos = sofa()
        box = page.locator("[data-testid=stage]").bounding_box()
        room = get()["scene"]["room"]
        def px(x, z):     # same pinhole maths as the renderer's top view
            import math
            R = max(room["width"], room["depth"]); k = min(box["height"], box["width"] * .75) / 2 / math.tan(math.radians(25))
            depth = R * 2.1 - 0.4
            return box["x"] + box["width"] / 2 + (x - room["width"] / 2) / depth * k, box["y"] + box["height"] / 2 + (z - room["depth"] / 2) / depth * k
        page.mouse.move(*px(start_pos["x"], start_pos["z"])); page.mouse.down()
        page.mouse.move(*px(start_pos["x"] + .8, start_pos["z"] + 1.6), steps=12); page.mouse.up(); saved()
        moved = sofa()
        ok(abs(moved["x"] - start_pos["x"]) + abs(moved["z"] - start_pos["z"]) > 0.5, f"E: sofa dragged {start_pos['x'],start_pos['z']} -> {moved['x'],moved['z']}")
        # F/G: every view draws the same scene, and reflects the move
        names = ["front", "left", "right", "top", "corner", "opposite", "perspective", "walk"]
        def views():
            out = {}
            for n in names:
                page.click(f"[data-view={n}]"); page.wait_for_timeout(80); out[n] = page.locator("[data-testid=stage]").screenshot()
            return out
        a = views()
        for n, data in a.items(): (shots / f"view-{n}.png").write_bytes(data)
        ok(len(set(a.values())) == len(names), "G: all camera presets render distinct images")
        page.click("[data-item=sofa3]"); page.click("[data-testid=rotate]"); page.keyboard.press("Tab")
        page.click("[data-item=coffee_table]"); page.click("[data-item=sofa3]"); saved()
        stage = page.locator("[data-testid=stage]"); stage.focus(); page.keyboard.press("ArrowRight"); page.keyboard.press("ArrowRight"); saved()
        b2 = views()
        ok(all(a[n] != b2[n] for n in names if n != "walk"), "F: moved sofa changes every exterior view")
        state = get()["scene"]["items"]
        page.click("[data-view=top]"); stage.focus(); page.keyboard.press("ArrowLeft"); saved(); page.click("button:has-text('Undo')"); saved()
        ok(get()["scene"]["items"] == state, "undo restores exact positions")
        page.click("text=Best camera angles"); page.wait_for_timeout(400)
        page.click("[data-item=sofa3]"); page.click("[data-view=closeup]"); page.click("[data-testid=duplicate]"); page.wait_for_timeout(150)
        page.click("[data-view=perspective]"); page.click("text=Arrangement options"); page.wait_for_selector("[data-testid=use-layout]")
        page.screenshot(path=shots / "editor.png", full_page=True)
        page.click("[data-testid=use-layout] >> nth=0"); saved()
        ok(not get()["issues"], f"arrangement applied without warnings {get()['issues']}")
        # H: reload keeps positions
        before = get()["scene"]; page.reload(); page.wait_for_selector("[data-tab=editor]")
        ok(get()["scene"] == before, "H: positions survive reload")
        page.click("[data-tab=designs]"); page.click("[data-testid=generate]"); page.wait_for_selector("[data-concept=redesign]")
        page.click("[data-concept=redesign]"); page.wait_for_timeout(400); page.screenshot(path=shots / "designs.png", full_page=True)
        page.click("[data-tab=export]")
        page.fill("[name=version]", "v1"); page.click("[data-testid=save-version]"); page.wait_for_selector("[data-testid=restore]")
        for key in ("x-views", "x-compare", "x-plan", "x-csv", "x-pdf"):
            with page.expect_download() as d: page.click(f"[data-testid={key}]")
            f = shots / d.value.suggested_filename; d.value.save_as(f); ok(f.stat().st_size > 200, f"export {f.name}")
        for route in ("dashboard", "library", "inspiration", "settings"):
            page.goto(f"{url}/#/{route}"); page.wait_for_timeout(500); page.screenshot(path=shots / f"{route}.png")
        for lang in ("uz", "ru"):
            page.select_option("header select", lang); page.wait_for_timeout(200)
        page.set_viewport_size({"width": 390, "height": 844})
        for route in ("", "projects", f"project/{pid}"):
            page.goto(f"{url}/#/{route}"); page.wait_for_timeout(700)
            over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
            ok(over <= 1, f"mobile no horizontal overflow /{route} ({over}px)")
        page.click("[data-tab=editor]"); page.wait_for_timeout(400); page.screenshot(path=shots / "mobile.png", full_page=True)
        b.close()
finally:
    proc.kill()
print("ERRORS:", errors)
sys.exit(1 if errors else 0)

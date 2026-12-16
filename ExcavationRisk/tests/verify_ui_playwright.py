import os
import sys
import json
import time
from playwright.sync_api import sync_playwright

BASE_URL = "http://127.0.0.1:8000"
SCREENS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "screens")
os.makedirs(SCREENS_DIR, exist_ok=True)

FORBIDDEN_TERMS = ["assumed", "assumption", "prior", "$", "\\text"]

def boxes_overlap(a, b):
    if not a or not b:
        return False
    if a["width"] <= 0 or a["height"] <= 0 or b["width"] <= 0 or b["height"] <= 0:
        return False
    # Check strict overlap (allow 1px border touching)
    return not (
        a["x"] + a["width"] <= b["x"] + 1
        or b["x"] + b["width"] <= a["x"] + 1
        or a["y"] + a["height"] <= b["y"] + 1
        or b["y"] + b["height"] <= a["y"] + 1
    )

def check_overlaps(page, elements):
    boxes = {}
    for name, sel in elements.items():
        loc = page.locator(sel)
        if loc.count() > 0 and loc.first.is_visible():
            b = loc.first.bounding_box()
            if b and b["width"] > 0 and b["height"] > 0:
                boxes[name] = b

    overlaps = []
    names = list(boxes.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if boxes_overlap(boxes[names[i]], boxes[names[j]]):
                overlaps.append((names[i], names[j]))
    return overlaps

def run_all_verifications():
    results = {
        "viewports": {},
        "route_29106": {},
        "route_2km": {},
        "screenshots": [],
        "all_passed": True,
        "errors": []
    }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # -------------------------------------------------------------
        # 1. Viewport and Layout checks (1440x900 and 1920x1080)
        # -------------------------------------------------------------
        for width, height in [(1440, 900), (1920, 1080)]:
            vp_key = f"{width}x{height}"
            page = browser.new_page(viewport={"width": width, "height": height})
            console_errors = []
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: console_errors.append(str(err)))

            page.goto(BASE_URL, wait_until="networkidle")
            page.wait_for_timeout(1000)

            # Test 2D tab
            ol_2d = check_overlaps(page, {
                "legend": "#stage-legend",
                "tab_bar": "#stage-tab-bar",
                "inspector": "#right-inspector",
                "left_rail": "#left-rail",
            })

            # Test 3D tab (with depth ruler & presets)
            page.click("#tab-btn-3d")
            page.wait_for_timeout(600)
            ol_3d = check_overlaps(page, {
                "legend": "#stage-legend",
                "tab_bar": "#stage-tab-bar",
                "inspector": "#right-inspector",
                "view_buttons": ".three-presets-tr",
                "depth_ruler": "#three-depth-ruler",
            })

            # Test collapsed inspector state
            page.click("#btn-toggle-inspector")
            page.wait_for_timeout(300)
            ol_3d_collapsed = check_overlaps(page, {
                "legend": "#stage-legend",
                "tab_bar": "#stage-tab-bar",
                "inspector": "#right-inspector",
                "view_buttons": ".three-presets-tr",
            })
            page.click("#btn-toggle-inspector") # restore
            page.wait_for_timeout(300)

            # Test Cross-section tab
            page.click("#tab-btn-cross")
            page.wait_for_timeout(600)
            ol_cross = check_overlaps(page, {
                "tab_bar": "#stage-tab-bar",
                "inspector": "#right-inspector",
                "left_rail": "#left-rail",
            })

            # Switch back to 2D
            page.click("#tab-btn-2d")
            page.wait_for_timeout(300)

            body_text = page.evaluate("() => document.body.innerText").lower()
            forbidden_found = [term for term in FORBIDDEN_TERMS if term.lower() in body_text]

            results["viewports"][vp_key] = {
                "console_errors": console_errors,
                "overlaps_2d": ol_2d,
                "overlaps_3d": ol_3d,
                "overlaps_3d_collapsed": ol_3d_collapsed,
                "overlaps_cross": ol_cross,
                "forbidden_found": forbidden_found,
            }

            if console_errors:
                results["all_passed"] = False
                results["errors"].append(f"{vp_key} had console errors: {console_errors}")
            if ol_2d or ol_3d or ol_cross:
                results["all_passed"] = False
                results["errors"].append(f"{vp_key} had overlaps: 2D:{ol_2d}, 3D:{ol_3d}, Cross:{ol_cross}")
            if forbidden_found:
                results["all_passed"] = False
                results["errors"].append(f"{vp_key} contained forbidden terms: {forbidden_found}")

            page.close()

        # -------------------------------------------------------------
        # 2. Functional Test: Sample Route for Pipe 29106
        # -------------------------------------------------------------
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        p29106_errors = []
        page.on("console", lambda msg: p29106_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: p29106_errors.append(str(err)))

        page.goto(BASE_URL, wait_until="networkidle")
        page.wait_for_timeout(1000)

        # Trigger Preset 29106
        page.click("#btn-preset-29106")
        page.wait_for_timeout(1500)

        # Save 2D screenshot
        sc_2d_29106 = os.path.join(SCREENS_DIR, "2d_29106.png")
        page.screenshot(path=sc_2d_29106)
        results["screenshots"].append("2d_29106.png")

        # Inspect scenario data in browser state
        scenario_info = page.evaluate("""() => {
            const res = lastScenarioResult ? lastScenarioResult.results : [];
            const synthNotice = document.getElementById('kpi-notices').innerText;
            const tableRows = Array.from(document.querySelectorAll('#cross-table-body tr')).map(tr => {
                const tds = tr.querySelectorAll('td');
                return {
                    id: parseInt(tds[0]?.innerText.replace('#','') || '0'),
                    utility: tds[1]?.innerText || '',
                    p: parseFloat(tds[2]?.innerText || '0'),
                    risk: parseFloat(tds[3]?.innerText || '0'),
                    kClass: tds[4]?.innerText || ''
                };
            });
            const selCardId = document.getElementById('sel-pipe-id').innerText;
            const selCardFormula = document.getElementById('sel-formula-text').innerText;
            const selCardMargin = document.getElementById('sel-margin-text').innerText;
            return {
                resultCount: res.length,
                results: res.map(r => ({ id: r.id, p: r.p_conflict, c: r.consequence, risk_score: r.risk_score, risk_class: r.risk_class, data_origin: r.data_origin })),
                syntheticNotice: synthNotice,
                tableRows: tableRows,
                selCardId: selCardId,
                selCardFormula: selCardFormula,
                selCardMargin: selCardMargin
            };
        }""")

        # Switch to 3D tab
        page.click("#tab-btn-3d")
        page.wait_for_timeout(1000)
        three_info = page.evaluate("""() => {
            return {
                meshCount: threePipeRecords.length,
                pulseCount: threePulseGroup ? threePulseGroup.children.length : 0,
                pipesIn3D: threePipeRecords.map(r => r.pipe.id)
            };
        }""")
        sc_3d_29106 = os.path.join(SCREENS_DIR, "3d_29106.png")
        page.screenshot(path=sc_3d_29106)
        results["screenshots"].append("3d_29106.png")

        # Switch to Cross-section tab
        page.click("#tab-btn-cross")
        page.wait_for_timeout(1000)
        chart_info = page.evaluate("""() => {
            const chartOpt = crossChartInstance ? crossChartInstance.getOption() : null;
            let seriesCircles = 0;
            if (chartOpt && chartOpt.series) {
                chartOpt.series.forEach(s => {
                    if (s.name === 'Crossing pipes' && s.data) {
                        seriesCircles = s.data.length;
                    }
                });
            }
            return {
                windowInfo: document.getElementById('cross-window-info').innerText,
                circlesCount: seriesCircles,
                allRowsCount: crossAllRows.length
            };
        }""")
        sc_cross_29106 = os.path.join(SCREENS_DIR, "cross_29106.png")
        page.screenshot(path=sc_cross_29106)
        results["screenshots"].append("cross_29106.png")

        # Test Selection Sync on Pipe 29106:
        # A. Click table row for 29106
        page.evaluate("() => selectPipe(29106, 'table')")
        page.wait_for_timeout(300)
        card_from_table = page.evaluate("""() => ({
            id: document.getElementById('sel-pipe-id').innerText,
            formula: document.getElementById('sel-formula-text').innerText,
            margin: document.getElementById('sel-margin-text').innerText
        })""")

        # B. Click 3D mesh
        page.evaluate("() => selectPipe(29106, '3d')")
        page.wait_for_timeout(300)
        card_from_3d = page.evaluate("""() => ({
            id: document.getElementById('sel-pipe-id').innerText,
            formula: document.getElementById('sel-formula-text').innerText,
            margin: document.getElementById('sel-margin-text').innerText
        })""")

        results["route_29106"] = {
            "scenario": scenario_info,
            "three": three_info,
            "chart": chart_info,
            "card_table": card_from_table,
            "card_3d": card_from_3d,
            "console_errors": p29106_errors
        }

        # Assertions for Route 29106:
        # 1. Pipe 29106 present with p approx 0.58, consequence 3, Critical
        p29106_item = next((r for r in scenario_info["results"] if r["id"] == 29106), None)
        if not p29106_item or abs(p29106_item["p"] - 0.58) > 0.05 or p29106_item["c"] != 3:
            results["all_passed"] = False
            results["errors"].append(f"Route 29106 pipe 29106 missing or wrong p/c: {p29106_item}")

        # 2. Synthetic notice MUST NOT appear
        if "synthetic demonstration data" in scenario_info["syntheticNotice"]:
            results["all_passed"] = False
            results["errors"].append(f"Synthetic notice appeared unexpectedly: {scenario_info['syntheticNotice']}")

        # 3. Selected pipe card text check:
        # "risk = probability x consequence = 0.58 x 3 = 1.75 (Critical)"
        # "pipe top is 0.21 m shallower than the limit"
        if "#29106" not in card_from_table["id"]:
            results["all_passed"] = False
            results["errors"].append(f"Card ID expected #29106, got {card_from_table['id']}")
        if "0.58 x 3" not in card_from_table["formula"] or "Critical" not in card_from_table["formula"]:
            results["all_passed"] = False
            results["errors"].append(f"Formula expected '0.58 x 3 = 1.75 (Critical)', got {card_from_table['formula']}")
        if "0.21 m shallower" not in card_from_table["margin"]:
            results["all_passed"] = False
            results["errors"].append(f"Margin expected '0.21 m shallower', got {card_from_table['margin']}")

        # -------------------------------------------------------------
        # 3. Functional Test: ~2 km Route
        # -------------------------------------------------------------
        page.click("#tab-btn-2d")
        page.wait_for_timeout(300)
        page.click("#btn-preset-2km")
        page.wait_for_timeout(1800)

        sc_2d_2km = os.path.join(SCREENS_DIR, "2d_2km.png")
        page.screenshot(path=sc_2d_2km)
        results["screenshots"].append("2d_2km.png")

        route_2km_info = page.evaluate("""() => {
            const count = lastScenarioResult ? lastScenarioResult.results.length : 0;
            const notText = document.getElementById('kpi-notices').innerText;
            const chipAll = document.getElementById('chip-count-all')?.innerText || '0';
            const chipCrit = document.getElementById('chip-count-critical')?.innerText || '0';
            const chipHigh = document.getElementById('chip-count-high')?.innerText || '0';
            return {
                resultCount: count,
                notices: notText,
                chipAll: chipAll,
                chipCrit: chipCrit,
                chipHigh: chipHigh
            };
        }""")

        # Switch to 3D tab for 2km
        page.click("#tab-btn-3d")
        page.wait_for_timeout(1000)
        three_2km = page.evaluate("""() => ({
            pipeCount: threePipeRecords.length,
            badge: document.getElementById('three-pipe-count').innerText
        })""")
        sc_3d_2km = os.path.join(SCREENS_DIR, "3d_2km.png")
        page.screenshot(path=sc_3d_2km)
        results["screenshots"].append("3d_2km.png")

        # Switch to Cross-section tab for 2km
        page.click("#tab-btn-cross")
        page.wait_for_timeout(1000)
        cross_2km = page.evaluate("""() => ({
            densityBadgeVisible: document.getElementById('cross-density-badge').style.display !== 'none',
            densityBadgeText: document.getElementById('cross-density-badge').innerText,
            windowInfo: document.getElementById('cross-window-info').innerText,
            tableRowsCount: document.querySelectorAll('#cross-table-body tr').length
        })""")
        sc_cross_2km = os.path.join(SCREENS_DIR, "cross_2km.png")
        page.screenshot(path=sc_cross_2km)
        results["screenshots"].append("cross_2km.png")

        # Test risk filter chip "High"
        page.click("#risk-chip-high")
        page.wait_for_timeout(400)
        filtered_high = page.evaluate("""() => ({
            activeChip: activeRiskFilter,
            tableRowsCount: document.querySelectorAll('#cross-table-body tr').length,
            tableHasOnlyHigh: Array.from(document.querySelectorAll('#cross-table-body tr td:nth-child(5)')).every(td => td.innerText === 'High')
        })""")

        results["route_2km"] = {
            "scenario": route_2km_info,
            "three": three_2km,
            "cross": cross_2km,
            "filter_high": filtered_high
        }

        # Assertions for 2km route:
        # 1. Crossings > 50
        if route_2km_info["resultCount"] < 50:
            results["all_passed"] = False
            results["errors"].append(f"2km route crossings < 50: got {route_2km_info['resultCount']}")

        # 2. Approximate pipes excluded notice present
        if "approximate" not in route_2km_info["notices"].lower():
            results["all_passed"] = False
            results["errors"].append(f"2km route missing approximate pipes notice: {route_2km_info['notices']}")

        # 3. Density badge visible
        if not cross_2km["densityBadgeVisible"]:
            results["all_passed"] = False
            results["errors"].append("2km route densest cluster badge not visible")

        # 4. Filter chip works
        if not filtered_high["tableHasOnlyHigh"] or filtered_high["tableRowsCount"] == 0:
            results["all_passed"] = False
            results["errors"].append(f"Risk chip filtering failed: {filtered_high}")

        page.close()
        browser.close()

    print(json.dumps(results, indent=2))
    return results

if __name__ == "__main__":
    res = run_all_verifications()
    if not res["all_passed"]:
        sys.exit(1)

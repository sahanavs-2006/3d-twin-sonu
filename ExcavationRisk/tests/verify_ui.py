"""
Playwright verification for ExcavationRisk frontend — Item 5 checks.
Run: python tests/verify_ui.py
Requires: playwright chromium installed
"""
import os, sys, json
from playwright.sync_api import sync_playwright

BASE_URL = "http://127.0.0.1:8000"
SCREENS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "screens")
os.makedirs(SCREENS, exist_ok=True)

FORBIDDEN_TEXT = ["synthetic_demo", "prior_assumed", "Class 3", " assumed"]

def run():
    report = { "passed": [], "failed": [], "screenshots": [] }

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        # ── 5.1 / 5.3 / 5.4 / 5.5: Layout, text, console at 1440x900 and 1920x1080 ──
        for vw, vh in [(1440, 900), (1920, 1080)]:
            page = browser.new_page(viewport={"width": vw, "height": vh})
            errs = []
            page.on("console",   lambda m: errs.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append(str(e)))
            page.goto(BASE_URL, wait_until="networkidle")
            page.wait_for_timeout(1000)

            # Forbidden text
            body = page.evaluate("() => document.body.innerText")
            for tok in FORBIDDEN_TEXT:
                if tok in body:
                    report["failed"].append(f"{vw}x{vh}: forbidden text found: '{tok}'")

            # No console errors on initial load
            if errs:
                report["failed"].append(f"{vw}x{vh}: console errors on load: {errs}")
            else:
                report["passed"].append(f"{vw}x{vh}: no console errors on load")

            # 5.5: tab through 2D/3D/Cross without errors
            page.click("#tab-btn-3d"); page.wait_for_timeout(600)
            if errs:
                report["failed"].append(f"{vw}x{vh}: console errors after 3D tab: {errs[-3:]}")
            else:
                report["passed"].append(f"{vw}x{vh}: no errors on 3D tab")

            page.click("#tab-btn-cross"); page.wait_for_timeout(400)
            page.click("#tab-btn-2d"); page.wait_for_timeout(300)
            page.close()

        # ── Functional: Pipe 29106 route ──
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        ferrs = []
        page.on("console",   lambda m: ferrs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: ferrs.append(str(e)))

        page.goto(BASE_URL, wait_until="networkidle")
        page.wait_for_timeout(800)

        # Trigger preset
        page.click("#btn-preset-29106")
        page.wait_for_timeout(2000)

        sc = os.path.join(SCREENS, "2d_29106.png")
        page.screenshot(path=sc); report["screenshots"].append("2d_29106.png")

        # 5.1: pipe 29106 in results
        has_29106 = page.evaluate("""() => {
            if (!lastScenarioResult) return false;
            return lastScenarioResult.results.some(r => r.id === 29106);
        }""")
        (report["passed"] if has_29106 else report["failed"]).append("pipe 29106 in scenario results")

        # 5.1: no synthetic notice when synthetic layers OFF
        notices_text = page.locator("#kpi-notices").inner_text()
        if "synthetic" not in notices_text.lower():
            report["passed"].append("no synthetic notice for real pipes (route 29106)")
        else:
            report["failed"].append(f"unexpected synthetic notice: {notices_text}")

        # 5.2: select pipe 29106, check inspector header chip
        page.evaluate("() => selectPipe(29106, 'table')")
        page.wait_for_timeout(400)
        chip_text  = page.locator("#sel-util-chip").inner_text()
        pipe_id    = page.locator("#sel-pipe-id-text").inner_text()
        formula    = page.locator("#sel-formula-text").inner_text()
        ref_class  = page.locator("#sel-ref-class").inner_text()

        if "SEWER" in chip_text.upper() or "WATER" in chip_text.upper() or "TRUNK" in chip_text.upper():
            report["passed"].append(f"inspector utility chip shows utility label: '{chip_text}'")
        else:
            report["failed"].append(f"inspector chip unexpected: '{chip_text}'")

        if "#29106" in pipe_id or "29106" in pipe_id:
            report["passed"].append(f"inspector shows pipe id: '{pipe_id}'")
        else:
            report["failed"].append(f"inspector pipe id wrong: '{pipe_id}'")

        if "probability x consequence" in formula:
            report["passed"].append("formula line has correct text")
        else:
            report["failed"].append(f"formula line wrong: '{formula}'")

        # 5.4: reference class must NOT show "Class 3"
        if "Class 3" in ref_class:
            report["failed"].append(f"reference class shows 'Class 3' (forbidden): '{ref_class}'")
        else:
            report["passed"].append(f"reference class shows human label: '{ref_class}'")

        # 3D tab: check 3D tubes
        page.click("#tab-btn-3d"); page.wait_for_timeout(1500)
        sc = os.path.join(SCREENS, "3d_29106.png")
        page.screenshot(path=sc); report["screenshots"].append("3d_29106.png")

        # 5.1: all pipes are CylinderGeometry (tube), not lines
        three_info = page.evaluate("""() => {
            const meshes = threePipesGroup ? threePipesGroup.children : [];
            const isMeshAll = meshes.every(c => c.isMesh === true);
            const noneIsLine = meshes.every(c => c.isLine !== true);
            return { count: meshes.length, isMeshAll, noneIsLine };
        }""")
        if three_info["isMeshAll"] and three_info["noneIsLine"]:
            report["passed"].append(f"3D: all {three_info['count']} pipes are Mesh (not Line)")
        else:
            report["failed"].append(f"3D pipes check failed: {three_info}")

        # 5.1: conflicted pipes inside camera frustum
        frustum_ok = page.evaluate("""() => {
            if (!camera || !renderer) return false;
            const frust = new THREE.Frustum();
            const pv = new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
            frust.setFromProjectionMatrix(pv);
            const conflicts = threePipeMeshRecords.filter(r => r.pipe.p_conflict >= 0.05);
            return conflicts.length === 0 || conflicts.every(r => frust.containsPoint(r.mid));
        }""")
        (report["passed"] if frustum_ok else report["failed"]).append(
            "3D: conflicted pipes inside camera frustum")

        # 5.2: click in 3D (simulate) → inspector synced
        page.evaluate("() => { const r = threePipeMeshRecords[0]; if (r) selectPipe(r.pipeId, '3d'); }")
        page.wait_for_timeout(300)
        chip_after_3d = page.locator("#sel-util-chip").inner_text()
        if chip_after_3d and chip_after_3d != "--":
            report["passed"].append(f"3D click syncs inspector chip: '{chip_after_3d}'")
        else:
            report["failed"].append(f"3D click did not update inspector chip: '{chip_after_3d}'")

        # Cross-section tab
        page.click("#tab-btn-cross"); page.wait_for_timeout(1000)
        sc = os.path.join(SCREENS, "cross_29106.png")
        page.screenshot(path=sc); report["screenshots"].append("cross_29106.png")

        cross_rows = page.locator("#cross-table-body tr").count()
        if cross_rows > 0:
            report["passed"].append(f"cross-section table has {cross_rows} rows")
        else:
            report["failed"].append("cross-section table is empty")

        # 5.3: check no overlap between sel-card-region, summary-region titles, table header
        rects = page.evaluate("""() => {
            const selCard   = document.getElementById('sel-card-region')?.getBoundingClientRect();
            const summary   = document.getElementById('summary-region')?.getBoundingClientRect();
            const tableHdr  = document.querySelector('#cross-table-body')?.closest('table')?.querySelector('thead')?.getBoundingClientRect();
            const crossChart = document.getElementById('cross-chart-block')?.getBoundingClientRect();
            return { selCard: selCard && {t:selCard.top,b:selCard.bottom},
                     summary: summary && {t:summary.top,b:summary.bottom},
                     tableHdr: tableHdr && {t:tableHdr.top,b:tableHdr.bottom},
                     crossChart: crossChart && {t:crossChart.top,b:crossChart.bottom} };
        }""")
        # check selected card and summary don't overlap (they're in different grid rows)
        sc_bottom = rects.get("selCard",{}).get("b",0)
        sum_top   = rects.get("summary",{}).get("t",9999)
        if sc_bottom <= sum_top + 2:
            report["passed"].append("inspector: sel-card-region and summary-region do not overlap")
        else:
            report["failed"].append(f"inspector regions overlap: sel-card bottom={sc_bottom}, summary top={sum_top}")

        # 5.4: search visible text for forbidden strings
        body_cross = page.evaluate("() => document.body.innerText")
        for tok in FORBIDDEN_TEXT:
            if tok in body_cross:
                report["failed"].append(f"cross tab: forbidden text found: '{tok}'")

        # ── 2 km preset ──
        page.click("#tab-btn-2d"); page.wait_for_timeout(300)
        page.click("#btn-preset-2km"); page.wait_for_timeout(2500)
        sc = os.path.join(SCREENS, "2d_2km.png"); page.screenshot(path=sc)
        report["screenshots"].append("2d_2km.png")

        n_2km = page.evaluate("""() => lastScenarioResult ? lastScenarioResult.results.length : 0""")
        if n_2km >= 50:
            report["passed"].append(f"2km route: {n_2km} conflicts found")
        else:
            report["failed"].append(f"2km route: only {n_2km} conflicts (expected >=50)")

        page.click("#tab-btn-3d"); page.wait_for_timeout(1500)
        sc = os.path.join(SCREENS, "3d_2km.png"); page.screenshot(path=sc)
        report["screenshots"].append("3d_2km.png")

        # 5.1: 3D tubes for 2km route
        three_2km = page.evaluate("""() => ({
            count: threePipesGroup ? threePipesGroup.children.length : 0,
            allMesh: threePipesGroup ? threePipesGroup.children.every(c => c.isMesh) : false
        })""")
        if three_2km["allMesh"]:
            report["passed"].append(f"2km 3D: all {three_2km['count']} objects are Mesh tubes")
        else:
            report["failed"].append(f"2km 3D: not all pipes are Mesh: {three_2km}")

        page.click("#tab-btn-cross"); page.wait_for_timeout(1000)
        sc = os.path.join(SCREENS, "cross_2km.png"); page.screenshot(path=sc)
        report["screenshots"].append("cross_2km.png")

        # Density badge visible for 2km
        badge_vis = page.evaluate("() => document.getElementById('cross-density-badge').style.display !== 'none'")
        (report["passed"] if badge_vis else report["failed"]).append(
            "2km cross-section: density badge visible")

        # risk chip filter test
        page.click("#chip-rf-3"); page.wait_for_timeout(400)
        rows_critical = page.locator("#cross-table-body tr").count()
        page.click("#chip-rf-all"); page.wait_for_timeout(200)
        rows_all = page.locator("#cross-table-body tr").count()
        if rows_critical <= rows_all:
            report["passed"].append(f"risk chip filter: Critical={rows_critical} <= All={rows_all}")
        else:
            report["failed"].append(f"risk chip filter wrong: Critical={rows_critical} > All={rows_all}")

        if ferrs:
            report["failed"].append(f"functional test console errors: {ferrs[-5:]}")
        else:
            report["passed"].append("no console errors during functional tests")

        page.close()
        browser.close()

    # Print report
    print("\n========= ExcavationRisk Frontend Verification =========")
    print(f"PASSED ({len(report['passed'])}):"); [print(f"  + {m}") for m in report["passed"]]
    print(f"\nFAILED ({len(report['failed'])}):"); [print(f"  - {m}") for m in report["failed"]]
    print(f"\nScreenshots saved to: {SCREENS}")
    for s in report["screenshots"]: print(f"  {s}")

    result = { "passed": len(report["passed"]), "failed": len(report["failed"]), "details": report }
    out_path = os.path.join(SCREENS, "verification_report.json")
    with open(out_path, "w") as f: json.dump(result, f, indent=2)
    print(f"\nFull report: {out_path}")

    sys.exit(1 if report["failed"] else 0)

if __name__ == "__main__":
    run()

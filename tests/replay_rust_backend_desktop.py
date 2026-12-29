"""Exercise the normal Rust solve actions on a built SteelSections site."""

import argparse
import functools
import http.server
import mimetypes
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


class ReplayServer(http.server.ThreadingHTTPServer):
    request_queue_size = 128


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--chromium")
    parser.add_argument("--offline", action="store_true", help="Also repeat Single Support after an offline reload")
    parser.add_argument("--assembly", type=Path, help="Optional additional Workbench model")
    parser.add_argument("--pdelta-model", type=Path, help="Verified P-Delta Workbench model")
    parser.add_argument("--soil-model", type=Path, help="Verified rigid footing Workbench model")
    parser.add_argument("--sleeper-model", type=Path, help="Optional verified component-only sleeper model")
    args = parser.parse_args()
    root = args.site.resolve()
    mimetypes.add_type("text/javascript", ".mjs")
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("application/wasm", ".wasm")
    handler = functools.partial(QuietHandler, directory=root)
    with ReplayServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=args.chromium)
                page = browser.new_page(viewport={"width": 1440, "height": 980})
                errors = []
                def record_error(error):
                    errors.append(str(error))
                    print(f"Browser page error: {error}", flush=True)

                page.on("pageerror", record_error)
                page.goto(f"http://127.0.0.1:{server.server_port}/web/index.html")

                expect(page.locator('select[name="post_section"]')).to_have_value("UC 152x152x30", timeout=60000)
                page.locator("#single-solver-backend").select_option("rust")
                page.locator("#run").click()
                expect(page.locator("#single-review-summary")).to_contain_text("SteelSections Rust", timeout=120000)

                page.get_by_role("button", name="3D Workbench", exact=True).click()

                def field(name):
                    return page.locator(f'[data-wb="{name}"]')

                def solve(path):
                    field("file").set_input_files(path.resolve())
                    expect(field("status")).to_contain_text("Draft model loaded", timeout=30000)
                    field("solver-backend").select_option("rust")
                    field("solve").click()
                    expect(field("status")).to_contain_text("Rust analysis returned", timeout=150000)

                solve(root / "data/examples/T1_2Tier_Rack_BS5950.json")
                if args.assembly:
                    solve(args.assembly)
                if args.pdelta_model:
                    solve(args.pdelta_model)
                    expect(field("method")).to_have_value("p_delta")

                def solve_soil(path):
                    field("file").set_input_files(path.resolve())
                    expect(field("status")).to_contain_text("Draft model loaded", timeout=30000)
                    field("solver-backend").select_option("python")
                    field("soil-backend").select_option("rust")
                    field("solve").click()
                    expect(field("status")).to_contain_text("Rust soil review returned", timeout=150000)

                if args.soil_model:
                    solve_soil(args.soil_model)
                if args.sleeper_model:
                    solve_soil(args.sleeper_model)
                if args.offline:
                    page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=60000)
                    page.context.set_offline(True)
                    page.reload()
                    expect(page.locator('select[name="post_section"]')).to_have_value("UC 152x152x30", timeout=60000)
                    page.locator("#single-solver-backend").select_option("rust")
                    page.locator("#run").click()
                    expect(page.locator("#single-review-summary")).to_contain_text("SteelSections Rust", timeout=120000)
                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()
    print("Rust backend browser replay passed for Single Support and 3D Workbench.")


if __name__ == "__main__":
    main()

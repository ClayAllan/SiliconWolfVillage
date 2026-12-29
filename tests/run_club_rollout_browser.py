"""Read the hosted stage and registration control. Never enter or submit account data."""
import argparse
import os

from playwright.sync_api import expect, sync_playwright
from run_role_library_browser import visit


def check(page, expected):
    app = visit(page, "https://siliconwolfvillage.streamlit.app/?play=club", "注册账号", profile_reader=True)
    expect(app.get_by_text("注册邀请码", exact=True).first).to_be_visible(timeout=20000)
    marker = app.locator(".c-welcome")
    expect(marker).to_have_attribute("data-profile-rollout", "1")
    expect(marker).to_have_attribute("data-profile-source", "store")
    expect(marker).to_have_attribute("data-profile-stage", expected)
    toggle = app.get_by_text("另设展示昵称", exact=True)
    if expected == "full":
        expect(toggle).to_be_visible()
        toggle.click()
        expect(app.get_by_text("初始展示昵称", exact=True).first).to_be_visible()
    else:
        expect(toggle).to_have_count(0)
    expect(app.locator("[data-testid=stException]")).to_have_count(0)
    print("PASS hosted private configuration stage and anonymous registration controls:", expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hosted-stage", choices=("off", "snapshots", "avatars", "full"), required=True)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("SWV_BROWSER_CHANNEL") or None)
        try:
            check(browser.new_page(is_mobile=True, has_touch=True, viewport={"width": 390, "height": 844}),
                  args.hosted_stage)
        finally:
            browser.close()

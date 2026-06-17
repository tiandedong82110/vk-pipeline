# -*- coding: utf-8 -*-
"""从快手博主主页提取所有直播回放链接。"""
import json
import os
import time

os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("PYTHONUTF8", "1")

from playwright.sync_api import sync_playwright

KUAISHOU_PROFILE_URL = "https://www.kuaishou.com/profile/3x4m5m8x2v6j7k0"
OUTPUT_DIR = "阿良说升学_视频"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "快手回放_链接.json")


def extract_links(page):
    return page.evaluate("""
        () => {
            var results = {all_links: [], video_links: [], live_replay_links: [], page_text: '', page_title: ''};
            document.querySelectorAll('a').forEach(function(a) {
                var href = (a.getAttribute('href') || '').trim();
                var text = (a.textContent || '').trim().substring(0, 80);
                if (href && href !== '#' && href !== 'javascript:void(0)' && href.length > 5) {
                    results.all_links.push({text: text, href: href});
                }
            });
            results.all_links.forEach(function(link) {
                var hl = link.href.toLowerCase();
                var tl = link.text.toLowerCase();
                if (hl.indexOf('video')>=0 || hl.indexOf('detail')>=0 || hl.indexOf('live')>=0 || hl.indexOf('replay')>=0 || hl.indexOf('play')>=0 || tl.indexOf('直播')>=0 || tl.indexOf('回放')>=0 || tl.indexOf('视频')>=0 || tl.indexOf('播放')>=0 || tl.indexOf('观看')>=0) {
                    results.video_links.push(link);
                }
                if (hl.indexOf('replay')>=0 || tl.indexOf('回放')>=0 || tl.indexOf('直播回放')>=0) {
                    results.live_replay_links.push(link);
                }
            });
            results.page_title = document.title || '';
            results.page_text = (document.body ? document.body.innerText.substring(0, 5000) : '');
            return results;
        }
    """)


def main():
    print("=" * 60)
    print("快手直播回放链接提取")
    print("博主主页: " + KUAISHOU_PROFILE_URL)
    print("=" * 60)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=False)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        print("[*] 导航到: " + KUAISHOU_PROFILE_URL)
        try:
            page.goto(KUAISHOU_PROFILE_URL, wait_until="domcontentloaded", timeout=30000)
        except:
            try:
                page.goto(KUAISHOU_PROFILE_URL, wait_until="commit", timeout=30000)
            except:
                pass
        time.sleep(5)
        print("  当前 URL: " + page.url[:120])

        screenshot_path = os.path.join(OUTPUT_DIR, "ks_profile_page.png")
        page.screenshot(path=screenshot_path)

        data = extract_links(page)
        print("  所有链接数: " + str(len(data['all_links'])))
        print("  视频/回放相关: " + str(len(data['video_links'])))

        for lk in data['video_links'][:20]:
            print("  [" + lk['text'][:50] + "] " + lk['href'])

        if "登录" in data['page_text'] or "Login" in data['page_text']:
            print("[!] 检测到登录页面，请在浏览器中完成扫码登录后，按回车键继续...")
            input("  [等待用户登录完成...]")
            try:
                page.goto(KUAISHOU_PROFILE_URL, wait_until="domcontentloaded", timeout=30000)
            except:
                pass
            time.sleep(5)
            data = extract_links(page)

        for i in range(5):
            page.evaluate("window.scrollBy(0, window.innerHeight)")
            time.sleep(1.5)

        data_after = extract_links(page)

        all_video = data['video_links'] + data_after['video_links']
        seen = set()
        unique_links = []
        for lk in all_video:
            if lk['href'] not in seen:
                seen.add(lk['href'])
                unique_links.append(lk)

        all_replay = data['live_replay_links'] + data_after['live_replay_links']
        seen_replay = set()
        unique_replay = []
        for lk in all_replay:
            if lk['href'] not in seen_replay:
                seen_replay.add(lk['href'])
                unique_replay.append(lk)

        output_data = {
            "博主": "阿良说升学",
            "快手号": "1892321338",
            "主页URL": KUAISHOU_PROFILE_URL,
            "提取时间": time.strftime("%Y-%m-%d %H:%M:%S"),
            "所有视频/回放相关链接": unique_links,
            "直播回放相关链接": unique_replay,
            "页面标题": data_after.get('page_title', ''),
            "当前URL": page.url
        }

        json_str = json.dumps(output_data, ensure_ascii=False, indent=2)
        json.loads(json_str)

        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            f.write(json_str)

        print("[*] 已保存到: " + OUTPUT_FILE)
        print("  视频/回放链接: " + str(len(unique_links)) + " 条")
        print("  直播回放链接: " + str(len(unique_replay)) + " 条")

        browser.close()
        print("完成！")


if __name__ == "__main__":
    main()
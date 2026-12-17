"""Browser acceptance for the actual built React app. Run both web and API first."""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

p=argparse.ArgumentParser()
p.add_argument("--web",default="http://127.0.0.1:4173")
p.add_argument("--api",default="http://127.0.0.1:8000")
p.add_argument("--out",default="demo-evidence")
p.add_argument("--real",action="store_true")
p.add_argument("--expect-default-book",action="store_true")
p.add_argument("--browser-path",default=None)
p.add_argument("--book",default="data/test-set/imgs/DVSKTT_ban_tuc_XIX_23a.jpg")
a=p.parse_args()
out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(headless=True,executable_path=a.browser_path,args=["--no-sandbox"])
    page=browser.new_page(accept_downloads=True,viewport={"width":1440,"height":1000})
    page.set_default_timeout(180000)
    page.goto(a.web)
    if a.expect_default_book:
        expect(page.get_by_test_id('api-url')).to_have_value(a.api)
        expect(page.get_by_test_id('ocr-profile')).to_have_value('book')
        assert page.request.get(a.api+'/info').json()['default_profile']=='book'
    page.get_by_test_id("api-url").fill(a.api)
    page.get_by_test_id("check-server").click()
    expect(page.get_by_test_id("server-info")).to_be_visible()
    for profile,path in [("baseline","web/src/assets/hp_02.jpg"),("plaque","web/src/assets/hp_02.jpg"),("book",a.book)]:
        if not Path(path).exists():
            if a.real: raise FileNotFoundError(path)
            path="web/src/assets/hp_02.jpg"
        page.get_by_test_id("ocr-profile").select_option(profile)
        page.get_by_test_id("max-side").select_option("0")
        page.get_by_test_id("upload").set_input_files(path)
        expect(page.get_by_test_id("recognize")).to_be_enabled()
        with page.expect_response(lambda r: "/ocr?" in r.url and r.request.method=="POST",timeout=180000) as response:
            page.get_by_test_id("recognize").click()
        res=response.value
        assert res.ok, res.text()
        data=res.json()
        assert data["profile"]==profile and data["mock"]== (not a.real)
        if a.real:
            expected={"baseline":"PP-OCRv5_server_rec","plaque":"PP-OCRv6_small_rec","book":"PP-OCRv6_medium_rec"}
            assert data["models"]["recognition"]==expected[profile]
            assert data["text"], "Empty OCR on demo image"
        else: expect(page.get_by_test_id("mock-banner")).to_be_visible()
        expect(page.get_by_test_id("result")).to_be_visible()
        expect(page.get_by_test_id("ocr-profile-result")).to_contain_text(profile)
        assert page.get_by_test_id("box").count()==len(data["boxes"])
        with page.expect_download() as downloaded: page.get_by_test_id("export").click()
        target=out/(profile+".json")
        downloaded.value.save_as(target)
        exported=json.loads(target.read_text(encoding="utf-8"))
        assert exported["response"]==data and exported["request"]["profile"]==profile
        assert exported["request"]["frame_bytes"]==Path(path).stat().st_size
        page.screenshot(path=out/(profile+".png"),full_page=True)
        print(profile,"PASS",len(data["boxes"]),"regions; mock=",data["mock"],flush=True)
    page.get_by_test_id("mode-live").click()
    expect(page.get_by_test_id("api-url-live")).to_be_visible()
    print("Live AR route PASS (camera not tested)")
    browser.close()

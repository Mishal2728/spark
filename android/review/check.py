"""Smoke-test the bundled screens straight from the signed APK, without a server."""
import json
import mimetypes
import zipfile
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

apk=zipfile.ZipFile(Path(__file__).resolve().parents[1]/'Spark-Review.apk')
routes=json.loads(apk.read('assets/routes.json'))
base='https://appassets.androidplatform.net'
issues=[]
def serve(route):
    uri=urlsplit(route.request.url)
    assert uri.hostname=='appassets.androidplatform.net'
    key=uri.path+('?' + uri.query if uri.query else '')
    name=routes.get(key,routes.get(uri.path,uri.path.lstrip('/')))
    if 'assets/'+name not in apk.namelist():
        issues.append(key)
        return route.abort()
    route.fulfill(body=apk.read('assets/'+name),content_type=mimetypes.guess_type(name)[0])

with sync_playwright() as pw:
    b=pw.chromium.launch(channel='chrome')
    p=b.new_page(viewport={'width':375,'height':820},reduced_motion='reduce')
    p.set_default_timeout(3600)
    p.route('**/*',serve)
    p.on('pageerror',lambda err: issues.append((p.url,str(err))))
    def visit(path):
        p.goto(base+path)
        p.wait_for_selector('main')
    visit('/')
    p.click('.demo-link')
    p.wait_for_selector('#reset-demo')
    p.click('a[href="/products/p/basket/"]')
    p.click('form[action$="/activity/save/"] button')
    visit('/library/')
    assert 'Basket' in p.inner_text('.shelf')
    p.fill('#header-search','basket')
    p.press('#header-search','Enter')
    p.wait_for_selector('.product-results')
    assert p.locator('.product-results .product-row').count()==1
    visit('/product/6/feedback/')
    p.fill('#id_test_context','One hand')
    p.click('main button[type=submit]')
    p.wait_for_selector('.response-scale')
    assert 'One hand' in p.inner_text('.feedback-note')
    visit('/messages/1/')
    p.fill('#id_body','Offline message')
    p.click('#reply-form button')
    assert 'Offline message' in p.inner_text('.message-log')
    visit('/problems/new/')
    p.fill('#id_title','Leaking taps')
    p.fill('#id_description','I need help with the kitchen tap')
    p.click('.compose form button')
    p.wait_for_selector('.problem-feed')
    assert 'Leaking taps' in p.inner_text('.problem-feed')
    p.click('.theme-toggle')
    assert p.locator('html').get_attribute('data-appearance')=='dark'
    visit('/review/')
    p.click('#reset-demo')
    p.wait_for_selector('.opening')
    print('Demo actions OK',flush=True)
    for path,name in routes.items():
        if not name.endswith('.html'): continue
        visit(path)
        if p.evaluate('document.documentElement.scrollWidth>innerWidth+1'):issues.append(('overflow',path))
        for href in p.locator('a[href]').evaluate_all("els=>els.map(e=>e.pathname+e.search)"):
            if href not in routes:issues.append(('missing',href))
    print('Screens',sum(n.endswith('.html') for n in routes.values()),'issues',issues[:12])
    b.close()
    assert not issues

"""Run with Django, Pillow, Playwright and a local Chrome installation. No live server or accounts required."""
import mimetypes
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sandbox = tempfile.TemporaryDirectory()
os.environ.update(DJANGO_SETTINGS_MODULE="spark.settings", SPARK_DATA_DIR=sandbox.name, SPARK_DEBUG="1")
import django
from django.conf import settings

settings.DATABASES["default"]["NAME"] = ":memory:"
settings.ALLOWED_HOSTS = ["testserver"]
django.setup()
from django.contrib import admin
from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import Client
from django.urls import reverse
from playwright.sync_api import sync_playwright

from community.models import Conversation, Message, Notification, Problem, ProblemComment, Proposal
from products.models import Category, Product, ProductMedia
from validation.models import Contribution, Feedback, Reply

call_command("migrate", verbosity=0)
client = Client()
pages = {}


def capture(*paths):
    for path in paths:
        response = client.get(path)
        assert response.status_code == 200, (path, response)
        pages[path] = response.content.decode()


capture("/", "/products/", "/problems/", "/sign-in/", "/join/", "/admin/login/")
pages["/invalid/"] = client.post("/join/", {"username": "two words"}).content.decode()
for status in (403, 404, 500):
    pages[f"/{status}/"] = render_to_string(f"{status}.html", request=client.get("/").wsgi_request)
pages["/restricted/"] = render_to_string("community/forbidden.html", {
    "title": "Restricted", "detail": "Sign in to continue.", "back_to": "/"
}, request=client.get("/").wsgi_request)

maker = User.objects.create_user("sunny")
maker.profile.is_creator = True
maker.profile.save()
visitor = User.objects.create_user("visitor")
category = Category.objects.first()
product = Product.objects.create(name="Shopping List", creator=maker, category=category,
    state="published", summary="Keep errands together", description="Shared across phones.",
    status="beta", seeking_testers=True, feedback_request="Can you add an item with one hand?")
for kind in ("cover", "screenshot", "logo"):
    ProductMedia.objects.create(kind=kind, product=product, image="sample.png", content_type="image/png")
url = product.get_absolute_url()
problem = Problem.objects.create(owner=maker, title="Keeping a list in sync", description="A" * 200)
comment = ProblemComment.objects.create(problem=problem, author=maker, body="Any ideas?")
Proposal.objects.create(creator=maker, problem=problem, kind="solution", product=product,
                        title="Offline support", body="Local edits sync later.")
conversation = Conversation.objects.create(participant_low=maker, participant_high=visitor)
for sender in (maker, visitor):
    Message.objects.create(sender=sender, conversation=conversation, body="A" * 180)
Notification.objects.create(user=maker, text="New product inquiry", url="/messages/")
entry = Contribution.objects.create(product=product, author=maker, kind="discussion",
                                    title="What should work offline?", body="List edits")
Reply.objects.create(contribution=entry, author=visitor, body="Z" * 300)
client.force_login(visitor)
capture("/creator/setup/", "/people/sunny/", "/messages/contact/sunny/", f"/report/product/{product.pk}/",
        f"/discussion/{entry.pk}/", f"/problems/{problem.pk}/", f"/problems/{problem.pk}/propose/",
        f"/problems/{problem.pk}/discuss/", f"/problems/{problem.pk}/discuss/{comment.pk}/", url)
for tab in ("reviews", "suggestions", "discussion"):
    capture(f"/product/{product.pk}/participate/{tab}/")
feedback = reverse("validation:submit", args=[product.pk])
capture(feedback)
client.post(feedback, {"tried": "yes", "test_context": "On a phone"})
capture(feedback + "?step=reflect")
assert "response-scale" in pages[feedback + "?step=reflect"]
response = Feedback.objects.create(author=visitor, product=product, tried=True,
                                   usefulness=4, clarity=5, satisfaction=3)
client.force_login(maker)
capture("/products/categories/", category.get_absolute_url(), "/products/?collection=testers",
        "/products/?q=missing", "/products/new/", "/products/manage/", url+"edit/", url+"delete/",
        url+"update/", f"/product/{product.pk}/results/", f"/feedback/{response.pk}/",
        f"/problems/{problem.pk}/edit/", f"/messages/{conversation.pk}/")
for tab in ("feedback", "reviews", "suggestions", "discussion", "updates"):
    capture(url + "?tab=" + tab)
capture("/settings/", "/settings/appearance/", "/settings/password/", "/settings/sessions/",
        "/settings/blocked/", "/settings/delete/", "/welcome/", "/dashboard/", "/creator/",
        "/library/", "/library/?tab=following", "/library/?tab=creators", "/problems/?sort=latest",
        "/problems/new/", "/notifications/", "/messages/")
maker.is_staff = maker.is_superuser = True
maker.save()
capture("/admin/", "/admin/queue/", "/admin/accounts/report/")
session = client.session
session["mode"] = "creator"
session.save()
capture("/?studio=1")
if os.environ.get("SPARK_STAFF_QA"):
    from django.test import RequestFactory
    from django.contrib.auth.models import Group
    from accounts.models import Report
    from products.models import ProductUpdate
    Group.objects.create(name="Review team")
    Report.objects.create(reporter=visitor, content_object=product, kind="product", reason="spam")
    ProductUpdate.objects.create(product=product,title="Offline edits",body="Try adding an item offline.")
    capture("/admin/queue/")
    request = RequestFactory().get("/admin/")
    request.user = maker
    capture("/admin/password_change/")
    pages["/admin/jsi18n/"] = client.get("/admin/jsi18n/").content.decode()
    for model, model_admin in admin.site._registry.items():
        base = reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_changelist")
        capture(base)
        if model_admin.has_add_permission(request):
            capture(base + "add/")
        instance = model.objects.first()
        if instance and model_admin.has_view_or_change_permission(request, instance):
            capture(base + f"{instance.pk}/change/", base + f"{instance.pk}/history/")
    pages = {k:v for k,v in pages.items() if k.startswith("/admin/") or k in ("/?studio=1",url,"/invalid/","/products/",feedback+"?step=reflect")}
admin_js = pages.pop("/admin/jsi18n/", None)
print(len(pages), "views ready", flush=True)


def serve(route):
    parsed = urlsplit(route.request.url)
    key = parsed.path + ("?" + parsed.query if parsed.query else "")
    if key == "/admin/jsi18n/" and admin_js:
        return route.fulfill(content_type="application/javascript",body=admin_js)
    if key in pages:
        return route.fulfill(content_type="text/html; charset=utf-8", body=pages[key])
    if parsed.path.startswith("/products/image/"):
        return route.fulfill(path=ROOT / "static/spark-icon.png")
    if parsed.path.startswith("/static/"):
        path = finders.find(parsed.path[8:])
        if path:
            return route.fulfill(path=path, content_type=mimetypes.guess_type(path)[0])
    route.abort()


CHECK = """() => {
 const issues = [];
 if (document.documentElement.scrollWidth > innerWidth + 1) issues.push('overflow');
 const logo=document.querySelector('.wordmark');
 if(logo && logo.getBoundingClientRect().height>54) issues.push('wrapped logo');
 const login=document.querySelector('.header-actions');
 if(login && Math.abs(logo.getBoundingClientRect().top-login.getBoundingClientRect().top)>16) issues.push('wrapped header');
 for (const e of document.querySelectorAll('button,summary,.button,input:not([type=hidden]),select,textarea,a[href]')) {
   const rect = e.getBoundingClientRect();
   if (!rect.width || !rect.height || !e.checkVisibility()) continue;
   const name = e.id || e.className || e.textContent.trim().slice(0,26) || e.name;
   if (e.matches('input:not([type=submit],[type=button]),select,textarea') && !e.labels.length && !e.hasAttribute('aria-label') && !e.hasAttribute('aria-labelledby') && !e.title) issues.push('label '+name+e.outerHTML.slice(0,95));
   if (!e.closest('.site-main,.site-header,.site-footer,.mobile-nav')) continue;
   if (e.matches('input[type=checkbox],input[type=radio]') && e.labels.length) {
     const hit = e.labels[0].getBoundingClientRect();
     if (hit.width < 43.9 || hit.height < 43.9) issues.push('choice '+name);
   } else if ((!e.matches('a:not(.button)') || e.matches('nav:not(.breadcrumb) a,.wordmark,.header-actions > a,.menu-sheet a,.actions > a,.home-section-heading a')) && (rect.width < 43.9 || rect.height < 43.9)) {
     issues.push('target '+name);
   }
   if (e.matches('button,.button,summary') && e.scrollWidth>e.clientWidth+1) issues.push('clip '+name);
 }
 return [...new Set(issues)];
}"""
widths = [320, 375, 700, 701, 768, 1024, 1280, 1440, 1920]
out = os.environ.get("SPARK_SCREENSHOTS")
issues = {}
with sync_playwright() as pw:
    engine = os.environ.get("SPARK_BROWSER", "chrome")
    if engine == "chrome":
        browser = pw.chromium.launch(channel="chrome")
    else:
        browser = getattr(pw, engine).launch(executable_path=os.environ.get("SPARK_BROWSER_PATH"), timeout=30000)
    page = browser.new_page(reduced_motion="reduce")
    page.route("**/*", serve)
    page.on("pageerror", lambda error: issues.setdefault(str(error), set()).add(page.url))
    page.set_default_timeout(8000)
    page.set_viewport_size({"width":375, "height":600})
    page.goto("http://testserver/?studio=1")
    assert not page.locator("dialog[open]").count()
    assert page.locator(".opening .actions").is_visible()
    menu = page.locator(".account-trigger")
    menu.focus()
    page.keyboard.press("Enter")
    page.locator(".menu-sheet button").last.focus()
    assert page.locator(".menu-sheet button").last.bounding_box()["y"] < 545
    page.keyboard.press("Escape")
    assert menu.evaluate("(e)=>document.activeElement===e && !e.parentElement.open")
    page.locator(".choices button").last.click()
    assert page.locator(".choices [aria-pressed=true]").count() == 1
    page.goto("http://testserver" + url)
    page.locator(".product-zoom").first.focus()
    page.keyboard.press("Enter")
    page.wait_for_selector("dialog[open]")
    page.keyboard.press("Escape")
    assert page.locator("dialog[open]").count() == 0
    page.goto("http://testserver/invalid/")
    assert page.locator("[aria-invalid=true]:focus").count() == 1
    page.goto("http://testserver/products/")
    filters = page.locator(".discovery-filters")
    assert not filters.evaluate("e=>e.open")
    filters.locator("summary").focus()
    page.keyboard.press("Enter")
    assert filters.evaluate("e=>e.open")
    assert filters.locator("button").evaluate("""button=>{
        const bounds=button.getBoundingClientRect();
        const form=button.form;
        const simulate=()=>form.dispatchEvent(new SubmitEvent('submit',{bubbles:true,cancelable:true,submitter:button}));
        const accepted=simulate();
        const loading=button.getAttribute('aria-busy')==='true';
        const stable=bounds.width===button.getBoundingClientRect().width && bounds.height===button.getBoundingClientRect().height;
        return accepted && loading && stable && !simulate();
    }""")
    page.goto("http://testserver" + feedback + "?step=reflect")
    page.locator('input[name="usefulness"]').first.focus()
    page.keyboard.press("ArrowRight")
    assert page.locator('input[name="usefulness"]:checked').count() == 1
    print(engine, "interaction checks passed", flush=True)
    for index, path in enumerate(pages):
        page.set_viewport_size({"width":375, "height":820})
        page.goto("http://testserver" + path)
        page.evaluate("document.fonts.ready")
        for width in widths:
            page.set_viewport_size({"width": width, "height": 820})
            for issue in page.evaluate(CHECK):
                issues.setdefault(issue, set()).add((path, width))
            if out and width in (375, 1280):
                page.screenshot(path=f"{out}/{index}-{width}.png", full_page=True)
        if os.environ.get("AXE_PATH"):
            page.set_viewport_size({"width":1280, "height":800})
            page.add_script_tag(path=os.environ["AXE_PATH"])
            for mode in ("light", "dark"):
                page.evaluate("""mode => {
                  document.documentElement.dataset.appearance = mode;
                  document.documentElement.dataset.theme = mode;
                  const option=document.querySelector('.preferences input[name=appearance][value='+mode+']');
                  if(option) option.checked=true;
                }""", mode)
                # Wait for any theme transitions before measuring the settled colors.
                page.evaluate("Promise.allSettled(document.getAnimations().filter(a=>a instanceof CSSTransition).map(a=>a.finished))")
                results = page.evaluate("""async () => (await axe.run({
                    runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},
                    resultTypes:['violations']
                })).violations.map(v=>[v.id,v.nodes.map(n=>n.target.join(' '))])""")
                for code, nodes in results:
                    for node in nodes:
                        issues.setdefault(code+' '+node,set()).add((path,mode))
        page.evaluate("document.documentElement.dataset.appearance='dark'")
        page.emulate_media(reduced_motion="no-preference")
        page.evaluate("scrollTo(0,document.body.scrollHeight)")
        page.wait_for_timeout(45)
        page.emulate_media(reduced_motion="reduce")
    browser.close()
for issue, cases in issues.items():
    print(issue, len(cases), sorted(cases)[:4])
print("Checked", len(pages)*len(widths), "layouts")
sys.exit(bool(issues))

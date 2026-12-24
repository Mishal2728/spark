"""Render only fictional content into the offline review app's assets."""
import html
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from urllib.parse import urljoin, urldefrag, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sandbox = tempfile.TemporaryDirectory()
os.environ.update(DJANGO_SETTINGS_MODULE="spark.settings", SPARK_DATA_DIR=sandbox.name,
                  SPARK_DEBUG="1", SPARK_FIREBASE_EMULATORS="0")
import django
from django.conf import settings
settings.DATABASES["default"]["NAME"] = ":memory:"
settings.ALLOWED_HOSTS = ["testserver"]
assert not settings.FIREBASE_CONFIG
django.setup()
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client
from django.template.loader import render_to_string
from django.utils import timezone
from accounts.models import CreatorFollow
from community.models import Conversation, Message, Notification, Problem, ProblemComment, Proposal
from products.models import Category, Product, ProductMedia, ProductUpdate, ProductActivity, ProductVisitor
from products.services import FILTERS, SORTS, filter_products, list_products
from validation.models import Contribution, Feedback, Reply

assets = Path(sys.argv[1])
assets.mkdir(parents=True, exist_ok=True)
static = assets / 'static'
static.mkdir(exist_ok=True)
for name in ['tokens.css','layout.css','controls.css','studio.css','spark.css','social.css',
             'personal.css','spark-icon.png','motion.js','studio.js','fonts','vendor']:
    src = ROOT / 'static' / name
    if src.is_dir():
        shutil.copytree(src, static / name, dirs_exist_ok=True)
    else:
        shutil.copy(src, static)
(static / 'products').mkdir(exist_ok=True)
shutil.copy(ROOT / 'products/static/products/products.css', static / 'products')
shutil.copy(HERE / 'demo.js', static)
call_command('migrate', verbosity=0)
client = Client()
def person(handle, name, bio):
    user = User.objects.create_user(handle)
    profile = user.profile
    profile.is_creator, profile.display_name, profile.bio = True, name, bio
    profile.save()
    return user
me = person('arun','Arun','I make small tools for busy students.')
maya = person('maya','Maya','Building everyday tools with my neighbours in Chennai.')
nila = person('nila','Nila','I draw, teach and test mobile apps.')
CreatorFollow.objects.create(follower=me,creator=maya)
products = []
routes = {}
def asset(route, name, content):
    routes[route] = name
    (assets / name).write_text(content)
def add(owner, slug, name, category, status, summary, question, problem, solution, color, mark, **kwargs):
    item = Product.objects.create(creator=owner,slug=slug,name=name,category=Category.objects.get(slug=category),
        state='published',status=status,summary=summary,feedback_request=question,problem=problem,solution=solution,
        description=summary,**kwargs)
    products.append(item)
    media = ProductMedia.objects.create(product=item,kind='logo',image='demo.png',content_type='image/png')
    asset(media.get_absolute_url(), slug+'.svg', f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80">
      <rect width="80" height="80" rx="15" fill="{color}"/><path fill="none" stroke="#191a17" stroke-linejoin="round" stroke-linecap="round" stroke-width="5" d="{mark}"/></svg>''')
    return item

add(nila,'ink','Ink Club','creative-projects','idea','A daily sketch prompt for friends.',
    'Would you draw more often with a friend?', 'I stop drawing when I run out of ideas.',
    'Draw from one prompt and exchange your sketches at sunset.', '#ffc6de','M18 62L23 43 49 17 63 31 37 57Z M43 23L57 37',seeking_collaborators=True)
add(maya,'patch','Patch','community','launched','Find neighbours who can repair a broken appliance.',
    'What would you check before booking?', 'A small repair can take days to arrange.',
    'Browse nearby repair groups by skill and availability.', '#caf1da','M18 40H62 M40 18V62 M25 25L55 55 M25 55L55 25',open_to_partnership=True)
add(nila,'pause','Pause','health-and-wellbeing','prototype','Short desk stretches between meetings.',
    'Is the stretch timer easy to follow?', 'Back-to-back calls leave no time for movement.',
    'Pick a seated stretch and follow the timer.', '#c5ccff','M40 12V20 M33 12H47 M39 30V44L50 49 M40 20A24 24 0 1 1 39.9 20',seeking_testers=True)
mine=add(me,'focus','Focus Fold','productivity','beta','Plan your day on a single page.',
    'Which part of your day is hardest to plan?', 'Long lists hide the most important tasks.',
    'Choose three priorities and fold away everything else.', '#ffdf55','M18 18H62V62H18Z M18 33H62 M39 33V62',open_source=True)
add(nila,'say-it','Say It','education','development','Practise a language in five-minute conversations.',
    'Which everyday conversation should we add next?', 'Textbooks rarely let you practise a real conversation.',
    'Pick a scene, take a role and practise the dialogue.', '#ffb795','M15 18H65V52H38L23 65V52H15Z M27 32H53 M27 41H45',seeking_collaborators=True,open_to_license=True)
first=add(maya,'basket','Basket','everyday-life','beta','One shopping list for everyone at home.',
    'Can you tick off an item with one hand?', 'When two people shop separately, both can buy the same thing.',
    'Share a list and see which items have already been picked up.', '#caf1da','M13 32H67L59 61H21Z M23 32L35 15 M57 32L45 15 M33 42V51 M47 42V51',seeking_testers=True,open_to_purchase=True)
for kind in ['cover','screenshot']:
    media=ProductMedia.objects.create(product=first,kind=kind,image='sample.png',content_type='image/png')
    titles=['Milk','Rice','Tomatoes'] if kind=='cover' else ['Mangoes','Tea','Bread']
    rows=''.join(f'<g transform="translate(70,{132+i*59})"><rect width="26" height="26" rx="6" fill="{"#caf1da" if i==0 else "white"}" stroke="black" stroke-width="2"/><text x="48" y="22" font-size="24">{t}</text></g>' for i,t in enumerate(titles))
    asset(media.get_absolute_url(),kind+'.svg',f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360" font-family="sans-serif">
      <rect width="640" height="360" fill="#caf1da"/><rect x="35" y="28" width="570" height="304" rx="22" fill="white" stroke="#191a17" stroke-width="3"/>
      <text x="70" y="90" font-size="36" font-weight="bold">Weekend groceries</text>{rows}
      <path d="M76 145l6 6 12-14" stroke="#191a17" stroke-width="4" fill="none"/>
      <circle cx="540" cy="268" r="34" fill="#ffdf55"/><path d="M524 268h32M540 252v32" stroke="#191a17" stroke-width="5"/></svg>''')
Product.objects.create(creator=me, slug='cards',name='Pocket Cards',summary='Study on the bus.',state='draft')
Product.objects.create(creator=me, slug='timer',name='Study Timer',state='archived')
for p in (first,mine):
    ProductUpdate.objects.create(product=p,title='Offline mode',body='Keep editing when your connection drops.')
    ProductVisitor.objects.create(product=p,identifier="sample",views=38,last_viewed_at=timezone.now())
    ProductActivity.objects.create(product=p,user=nila,kind='interest')
    Feedback.objects.create(product=p,author=nila,tried=True,test_context='On a phone',usefulness=5,clarity=4,satisfaction=4,body='I found the main action right away.',issues='The text was small in sunlight.')
    for k,title,body in [('feature','Add a home screen widget','I would love to check things off from my home screen.'),('review','Easy to get started','The short setup helped me get straight to my list.'),('discussion','How do you use it?','I start a fresh list every Sunday.')]:
        entry=Contribution.objects.create(product=p,author=nila,kind=k,title=title,body=body,rating=4 if k=='review' else None)
        Reply.objects.create(contribution=entry,author=p.creator,body='Thanks, Nila! I will try that this weekend.')
ProductActivity.objects.create(product=products[1],user=me,kind='save')
ProductActivity.objects.create(product=products[2],user=me,kind='follow')
Problem.objects.create(owner=me,title='Keeping track of borrowed books',description='I forget which books I lent to friends. I need a gentle way to ask for them back.')
problem=Problem.objects.create(owner=nila,title='We keep buying groceries twice',description='My flatmate and I both stop at the shops after work. We often come home with two cartons of milk.')
ProblemComment.objects.create(problem=problem,author=maya,body='Would a shared checklist help when you shop separately?')
Proposal.objects.create(creator=maya,problem=problem,kind='solution',product=first,title='Share one shopping list',body='Try Basket and tick off items as you shop.')
conv=Conversation.objects.create(participant_low=me,participant_high=maya,product=mine,product_key=mine.pk,product_name=mine.name,kind='collaboration')
for sender,body in [(maya,'Could we test Focus Fold with my study group?'),(me,'Yes! Which day works for you?'),(maya,'How about Saturday morning?')]:
    Message.objects.create(sender=sender,conversation=conv,body=body)
notes={}
for text,url in [('Nila reviewed Focus Fold.',mine.get_absolute_url()+'?tab=reviews'),('Maya sent you a message.',conv.get_absolute_url())]:
    n=Notification.objects.create(user=me,text=text,url=url)
    notes[f'/notifications/{n.pk}/read/']=url

client.force_login(me)
todo=['/','/creator/','/welcome/','/products/new/','/dashboard/','/problems/new/','/settings/appearance/','/library/','/messages/','/notifications/']
for p in products:
    if p.creator_id != me.pk:
        path=f'/product/{p.pk}/feedback/'
        client.post(path,{'tried':'yes','test_context':'On my phone'})
        todo += [path,path+'?step=reflect']
catalog={}
for p in products:
    catalog[p.get_absolute_url()]=dict(name=p.name,search=' '.join((p.name,p.summary,p.description,p.feedback_request,p.category.name)).lower(),category=p.category.slug,stage=p.status,
        groups=[k for k,q in FILTERS.items() if Product.objects.filter(pk=p.pk).filter(q).exists()],
        row=render_to_string('products/row.html',{'item':p}),pk=p.pk)
sorts={k:[p.get_absolute_url() for p in filter_products(list_products(),category=None,query='',stage='',collection='',sort=k)] for k in SORTS}
(static/'demo-data.js').write_text('const previewData='+json.dumps(dict(catalog=catalog,sorts=sorts,notes=notes))+';')
count=0
def store(path, page):
    global count
    page=re.sub(r'<input[^>]+name="csrfmiddlewaretoken"[^>]*>', '',page)
    page=re.sub(r'<link rel="canonical"[^>]*>', '',page)
    page=re.sub(r'<form method="post" action="/sign-out/">.*?</form>', '<a href="/review/">All features</a>',page,flags=re.S)
    page=re.sub(r'<a href="/settings/(password|delete)/".*?</a>', '',page)
    page=page.replace('>Account</span>', '>Demo</span>')
    page=page.replace('<strong>Arun</strong>', '<strong>Arun · Offline demo</strong>')
    page=page.replace('<a href="/dashboard/">My activity</a>','<a href="/review/">All features</a><a href="/dashboard/">My activity</a>').replace('<a href="/review/">All features</a>\n          </div>','\n          </div>')
    page=page.replace('<script defer src="/static/studio.js">','<script src="/static/demo-data.js"></script><script src="/static/demo.js"></script><script defer src="/static/studio.js">')
    if path=='/':
        page=page.replace('    </div>\n  </header>\n  <div class="scene">','    </div>\n    <a class="demo-link" href="/review/">Explore all features →</a>\n  </header>\n  <div class="scene">',1)
    if path=='/dashboard/':
        page=page.replace('<nav class="rail-links personal-nav" aria-label="My activity">','<nav class="rail-links personal-nav" aria-label="My activity"><a href="/review/">All features</a><a href="/creator/">My products</a>')
    count+=1
    asset(path, f'{count}.html',page)
    return page

while todo:
    path=todo.pop(0)
    if path in routes or path=='/review/': continue
    assert path.startswith('/') and not path.startswith('//')
    r=client.get(path)
    assert r.status_code==200,(path,r.status_code,r.get('Location'))
    page=store(path,r.content.decode())
    for dest in re.findall(r'<a\b[^>]*?href="([^"]+)"',page):
        link=urldefrag(urljoin(path,html.unescape(dest)))[0]
        if link not in routes and link not in todo: todo.append(link)
    assert count < 240
home=(assets/routes['/']).read_text()
index= (HERE/'features.html').read_text()
page=re.sub(r'<main .*?</main>',lambda m:index,home,flags=re.S).replace('data-page="home"','data-page="features"').replace('Spark · Products and feedback','Explore Spark')
asset('/review/', 'features.html',page)
(assets/'routes.json').write_text(json.dumps(routes,indent=2))
print('Rendered',count,'screens')

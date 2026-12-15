#!/usr/bin/env python3
"""Construit le site Kaay Xool dans _site/ à partir des annonces.

Les annonces viennent du Google Sheets publié en CSV (SHEET_CSV_URL dans config.json),
ou à défaut du fichier data/annonces.csv.
Colonnes : ref, type, categorie, quoi, ou, ville, date, description, photo
"""
import csv
import io
import json
import os
import re
import shutil
import unicodedata
import urllib.request
from urllib.parse import quote
from datetime import date
from html import escape as e
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "_site"
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8")) if (ROOT / "config.json").exists() else {}


def setting(name, default=""):
    return (os.environ.get(name) or CONFIG.get(name) or default).strip()


SITE_URL = setting("SITE_URL", "https://kaayxoolli-spec.github.io").rstrip("/")
SHEET_CSV_URL = setting("SHEET_CSV_URL")
GOOGLE_VERIFICATION = setting("GOOGLE_VERIFICATION")
BING_VERIFICATION = setting("BING_VERIFICATION")
INDEXNOW_KEY = setting("INDEXNOW_KEY")
# Compteur de visites GoatCounter (gratuit, sans cookies) : le nom choisi sur goatcounter.com, ex. "kaayxool"
GOATCOUNTER_CODE = setting("GOATCOUNTER_CODE")

INSTAGRAM = "kaayxoolli"
EMAIL = "kaayxoolli@gmail.com"
CATS = ["Papiers", "Téléphones", "Clés", "Sacs et portefeuilles", "Bijoux", "Animaux", "Personnes", "Véhicules", "Autres"]
VILLES = ["Dakar", "Pikine", "Guédiawaye", "Keur Massar", "Rufisque", "Thiès", "Mbour", "Saint-Louis", "Touba",
          "Kaolack", "Ziguinchor", "Diourbel", "Louga", "Tambacounda", "Kolda", "Fatick", "Kaffrine", "Matam",
          "Kédougou", "Sédhiou", "Autre"]
TYPES = {
    "perdu": ("Perdus", "PERDU", "perdu"),
    "trouve": ("Trouvés", "TROUVÉ", "trouvé"),
    "recherche": ("Personnes recherchées", "RECHERCHÉ", "recherché"),
    "retrouve": ("Retrouvés", "RETROUVÉ", "retrouvé"),
}
LIEUX = {
    "Dakar": "le Plateau, la Médina, Sandaga, Colobane, les Parcelles Assainies, Liberté, Yoff ou Ouakam",
    "Pikine": "Thiaroye, le marché Zinc ou Icotaf",
    "Guédiawaye": "Golf Sud, Sam Notaire ou Wakhinane",
    "Keur Massar": "le marché de Keur Massar, Jaxaay ou Malika",
    "Rufisque": "le marché de Rufisque, la gare ou Bargny",
    "Thiès": "la gare routière, le marché Central ou Grand Thiès",
    "Mbour": "Saly, la gare routière ou le marché de Mbour",
    "Saint-Louis": "l'Île, Sor ou Guet Ndar",
    "Touba": "les alentours de la Grande Mosquée ou le marché Ocass",
    "Kaolack": "le marché central ou Médina Baye",
    "Ziguinchor": "le port ou le marché Saint-Maur",
}
QUICK = ["Carte d'identité", "Téléphone", "Clés", "Passeport", "Chat", "Portefeuille"]

# Découvrir le Sénégal : rubriques et fiches de la vitrine Kaay Xool
DCATS = [("lieux", "Lieux"), ("religieux", "Lieux saints"), ("cuisine", "Gastronomie"), ("events", "Événements"),
         ("culture", "Culture et wolof"), ("boutiques", "Boutiques")]
PHOTO_CRED = {
    "goree": "Adjoajo · CC BY-SA 4.0", "lacrose": "Arnault · CC BY-SA 2.0", "ngor": "Olha Pererva · CC BY-SA 4.0",
    "corniche": "Issiaga_Photography · CC BY-SA 4.0", "saly": "DJIBSSON · CC BY-SA 4.0", "thieb": "Alweaver2 · CC BY-SA 4.0",
    "bissap": "Kalamuh 045 · CC BY-SA 4.0", "attaya": "Ajocom · CC BY-SA 4.0",
}
FICHES = [
    ("lieux", "Île de Gorée", "goree", "", "Île historique au large de Dakar, inscrite au patrimoine mondial de l'UNESCO. Maison des Esclaves, ruelles colorées, sans voitures.", ["Dakar", "20 min de chaloupe"]),
    ("lieux", "Lac Rose (Retba)", "lacrose", "", "Lac aux reflets roses selon la lumière, où l'on récolte le sel à la main. Balades en pirogue et dunes autour.", ["Rufisque", "≈ 35 km de Dakar"]),
    ("lieux", "Île de Ngor", "ngor", "", "Petite île face à la pointe des Almadies : plages calmes, eau claire et restaurants de poisson.", ["Dakar", "Pirogue depuis Ngor"]),
    ("lieux", "Corniche de Dakar", "corniche", "", "Route côtière pour marcher, courir ou faire du sport face à l'océan, surtout en fin de journée.", ["Dakar", "Gratuit"]),
    ("lieux", "Saly et la Petite Côte", "saly", "", "Station balnéaire de la Petite Côte : plages, hôtels, pêche et sorties en mer.", ["Mbour", "≈ 80 km de Dakar"]),
    ("religieux", "Touba et la Grande Mosquée", "", "Touba", "Ville sainte du mouridisme, fondée par Cheikh Ahmadou Bamba. Sa Grande Mosquée est l'une des plus grandes d'Afrique de l'Ouest.", ["Diourbel", "Tenue correcte exigée"]),
    ("religieux", "Grand Magal de Touba", "", "Magal", "Grand pèlerinage annuel qui commémore le départ en exil de Cheikh Ahmadou Bamba. Des millions de fidèles convergent vers Touba.", ["Touba", "18 Safar, chaque année"]),
    ("religieux", "Gamou de Tivaouane", "", "Gamou", "Célébration de la naissance du Prophète (Maouloud), grand rendez-vous de la confrérie tidiane à Tivaouane.", ["Thiès", "Nuit du Maouloud"]),
    ("religieux", "Pèlerinage marial de Popenguine", "", "Popenguine", "Pèlerinage catholique au sanctuaire Notre-Dame de la Délivrande, sur la Petite Côte.", ["Thiès", "Week-end de Pentecôte"]),
    ("cuisine", "Thiéboudienne", "thieb", "", "Le plat national : riz cuit dans un bouillon de poisson et de légumes. Se partage autour du bol.", ["Plat", "Midi"]),
    ("cuisine", "Bissap", "bissap", "", "Boisson à base de fleurs d'hibiscus, servie bien fraîche, parfois avec menthe ou fleur d'oranger.", ["Boisson", "Rafraîchissant"]),
    ("cuisine", "Attaya", "attaya", "", "Le thé à la menthe en trois verres, préparé lentement : un moment de discussion et de teranga.", ["Boisson", "Trois verres"]),
    ("events", "JOJ Dakar 2026", "", "JOJ", "Jeux Olympiques de la Jeunesse, premiers Jeux olympiques organisés en Afrique, à Dakar, Diamniadio et Saly.", ["31 oct. – 13 nov. 2026", "Dakar · Diamniadio · Saly"]),
    ("culture", "Mots de wolof utiles", "", "Salaam", "Nanga def ? (Comment ça va ?) · Maa ngi fi (Ça va) · Jërëjëf (Merci) · Ba beneen (À la prochaine).", ["Langue", "Pour bien accueillir"]),
    ("culture", "La teranga", "", "Teranga", "L'hospitalité sénégalaise : accueillir, partager le repas, offrir l'attaya. Le cœur de l'esprit Kaay Xool.", ["Valeur", "Partout au Sénégal"]),
    ("boutiques", "Ta boutique ici", "", "+", f"Mode, cosmétique, parfumerie, artisanat, services… Une fiche avec photos et contact. Écris à Kaay Xool sur Instagram @{INSTAGRAM}.", ["Pour les commerçants"]),
]


def plain(s):
    return unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower().strip()


def read_rows():
    # Les annonces gérées par Claude (data/annonces.csv) et celles du Google Sheets s'additionnent.
    texts = [(ROOT / "data" / "annonces.csv").read_text(encoding="utf-8-sig")]
    if SHEET_CSV_URL:
        try:
            with urllib.request.urlopen(SHEET_CSV_URL, timeout=30) as r:
                texts.append(r.read().decode("utf-8-sig"))
            print("Annonces lues aussi depuis Google Sheets")
        except Exception as err:
            print(f"Google Sheets illisible ({err}), seulement data/annonces.csv")
    rows, seen = [], set()
    raws = [raw for text in texts for raw in csv.DictReader(io.StringIO(text))]
    for raw in raws:
        row = {plain(k): (v or "").strip() for k, v in raw.items() if k}
        if not row.get("quoi"):
            continue
        t = plain(row.get("type"))
        t = next((k for k in TYPES if t.startswith(k[:5])), "perdu")
        cat = next((c for c in CATS if plain(c) == plain(row.get("categorie"))), "Autres")
        d = row.get("date", "")
        m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", d)
        if m:
            d = f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
        ref = row.get("ref", "").upper()
        if ref and ref in seen:
            continue
        seen.add(ref)
        rows.append({
            "ref": ref, "type": t, "cat": cat, "quoi": row["quoi"],
            "ou": row.get("ou", ""), "ville": row.get("ville", ""), "date": d,
            "desc": row.get("description", ""), "photo": row.get("photo", ""),
        })
    for i, r in enumerate(rows, 1):
        if not re.fullmatch(r"[A-Z0-9-]{1,20}", r["ref"]):
            r["ref"] = f"KX-{i:04d}"
    rows.sort(key=lambda r: r["date"], reverse=True)
    rows.sort(key=lambda r: r["type"] == "retrouve")
    return rows


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", plain(s)).strip("-")


def city_links(current=None):
    return "".join(
        f'<a class="chip" href="{SITE_URL}/objets-perdus/{slug(v)}.html"{" aria-current=\"page\"" if v == current else ""}>{e(v)}</a>'
        for v in VILLES if v != "Autre")


def fdate(d):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", d or "")
    return f"{m[3]}/{m[2]}/{m[1]}" if m else d


def place(a):
    return ", ".join(x for x in (a["ou"], a["ville"]) if x)


def headline(a):
    label = {"perdu": "Perdu", "trouve": "Trouvé", "recherche": "Personne recherchée", "retrouve": "Retrouvé"}[a["type"]]
    where = a["ville"] or a["ou"]
    return f"{label} : {a['quoi']}" + (f" à {where}" if where else "")


TABS = [("🏠 Accueil", "/", ("/",)),
        ("🔎 Objets trouvés", "/objets-trouves.html", ("/annonce/", "/objets-perdus/", "/objets-trouves")),
        ("🏗️ XAMTABAX", "/xamtabax.html", ("/xamtabax", "/guides")),
        ("🎓 XAMXAM Academy", "/academy.html", ("/academy",)),
        ("🔑 Kaay FAYE", "/kaay-faye.html", ("/kaay-faye",)),
        ("📢 Annonces", "/annonces.html", ("/annonces",)),
        ("🌍 Découvrir", "/decouvrir.html", ("/decouvrir",))]


def tabbar(path):
    out = []
    for label, href, prefixes in TABS:
        on = (path == "/") if prefixes == ("/",) else any(path.startswith(x) for x in prefixes)
        cur = ' aria-current="page" class="on"' if on else ""
        out.append(f'<a href="{SITE_URL}{href}"{cur}>{label}</a>')
    return '<nav class="tabbar" aria-label="Rubriques du site"><div class="wrap">' + "".join(out) + "</div></nav>\n" + (
        "<script>(function(){var a=document.querySelector('.tabbar .on');"
        "if(a){var w=a.parentNode;w.scrollLeft=a.offsetLeft-(w.clientWidth-a.offsetWidth)/2;}})();</script>\n")


def head(title, desc, path, extra=""):
    url = SITE_URL + path
    verif = ""
    if GOOGLE_VERIFICATION:
        verif += f'<meta name="google-site-verification" content="{e(GOOGLE_VERIFICATION)}">\n'
    if BING_VERIFICATION:
        verif += f'<meta name="msvalidate.01" content="{e(BING_VERIFICATION)}">\n'
    if GOATCOUNTER_CODE:
        verif += (f'<script data-goatcounter="https://{e(GOATCOUNTER_CODE)}.goatcounter.com/count" '
                  'async src="https://gc.zgo.at/count.js"></script>\n')
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(url)}">
{verif}<meta property="og:type" content="website">
<meta property="og:site_name" content="Kaay Xool">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}">
<meta property="og:image" content="{SITE_URL}/assets/affiche.jpg">
<meta property="og:image:width" content="1080">
<meta property="og:image:height" content="1440">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{SITE_URL}/assets/affiche.jpg">
<meta property="og:locale" content="fr_SN">
<meta name="theme-color" content="#13124A">
<link rel="icon" href="{SITE_URL}/assets/logo.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Montserrat:wght@700;800&family=Poppins:wght@400;500;600&display=swap">
<link rel="stylesheet" href="{SITE_URL}/assets/style.css">
{extra}</head>
<body>
""" + tabbar(path)


FOOTER = f"""<footer>
  <div class="wrap">
    <p>Kaay Xool met en relation les personnes qui ont perdu et celles qui ont trouvé. Nous ne gardons aucun objet et ne servons pas d'intermédiaire pour un paiement.</p>
    <p>Contact : Instagram <a href="https://www.instagram.com/{INSTAGRAM}/" rel="noopener">@{INSTAGRAM}</a> · <strong>{EMAIL}</strong></p>
  </div>
</footer>
<script src="{SITE_URL}/assets/app.js" defer></script>
</body>
</html>
"""


def contact_block(a):
    lost = a["type"] in ("perdu", "recherche")
    label = "Je l'ai vu(e)" if a["type"] == "recherche" else ("Je l'ai vu ou trouvé" if lost else "C'est à moi")
    msg = (f"Bonjour Kaay Xool, je vous écris pour l'annonce {a['ref']} ({a['quoi']}). "
           + ("Je l'ai vu. Où et quand : " if lost else "Je pense que c'est à moi. Détail que seul le propriétaire connaît : "))
    hint = "et l'endroit où vous l'avez vu" if lost else "et un détail que seul le propriétaire connaît"
    return f"""<details class="contact">
  <summary class="btn {'dark' if lost else 'lime'}">{label}</summary>
  <div class="contact-box">
    <span>Écrivez à <strong>@{INSTAGRAM}</strong> sur Instagram avec la référence <strong>{e(a['ref'])}</strong> {hint}.</span>
    <span>Ou par e-mail : <strong>{EMAIL}</strong></span>
    <span class="actions"><a class="btn lime small" href="https://ig.me/m/{INSTAGRAM}" rel="noopener">Ouvrir Instagram</a><button class="btn small" type="button" data-copy="{e(msg)}">Copier un message</button></span>
  </div>
</details>"""


def card(a):
    badge = TYPES[a["type"]][1]
    photo = f'<img class="photo" src="{e(a["photo"])}" alt="{e(a["quoi"])}" loading="lazy">' if a["photo"] else ""
    when = f"<span>{fdate(a['date'])}</span>" if a["date"] else ""
    desc = f'<p class="desc">{e(a["desc"])}</p>' if a["desc"] else ""
    act = "" if a["type"] == "retrouve" else f'<div class="act">{contact_block(a)}</div>'
    return f"""<article class="card" data-type="{a['type']}" data-cat="{e(a['cat'])}">
  {photo}<div class="in">
    <div class="top"><span class="badge {a['type']}">{badge}</span><span class="ref">Réf. {e(a['ref'])}</span></div>
    <h3><a href="{SITE_URL}/annonce/{e(a['ref'])}.html">{e(a['quoi'])}</a></h3>
    <div class="meta"><span>{e(a['cat'])}</span><span>{e(place(a))}</span>{when}</div>
    {desc}
    {act}
  </div>
</article>"""


NAV = (f'<nav class="nav" aria-label="Rubriques"><a href="{SITE_URL}/decouvrir.html">Découvrir le Sénégal</a>'
       f'<a href="{SITE_URL}/objets-trouves.html#t-annonces">Objets perdus et trouvés</a><a href="{SITE_URL}/objets-trouves.html#declarer">Déclarer</a>'
       f'<a href="{SITE_URL}/xamtabax.html">XAMTABAX Ingénierie</a><a href="{SITE_URL}/academy.html">XAMXAM Academy</a>'
       f'<a href="https://srzdsqyr.mychariow.online/prd_ui459won" rel="noopener">Guide matériaux 2 000 F</a></nav>')

HOME_PROMO_CSS = """<style>
.hx-rot{display:inline-block;transition:opacity .35s,transform .35s}.hx-rot.out{opacity:0;transform:translateY(10px)}
.hx-b{transition:transform .2s,box-shadow .2s}.hx-b:hover{transform:translateY(-3px);box-shadow:0 10px 24px rgba(0,0,0,.25)}
.hx-calc{background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.18);border-radius:18px;padding:16px;margin:0 0 22px;backdrop-filter:blur(4px)}
.hx-tabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px}
.hx-tabs button{font:inherit;font-weight:600;border:0;border-radius:999px;padding:8px 14px;background:rgba(255,255,255,.12);color:#fff;cursor:pointer}
.hx-tabs button[aria-selected=true]{background:#F2CD1F;color:#0E2350}
.hx-in{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.hx-in label{display:grid;gap:4px;font-size:.85em;color:#fff;font-weight:600}
.hx-in input{font:inherit;font-size:1.2em;font-weight:700;padding:10px 12px;border-radius:10px;border:0;width:100%;box-sizing:border-box}
.hx-out{display:flex;align-items:baseline;gap:10px;margin:14px 0 2px;flex-wrap:wrap}
.hx-n{font-family:Montserrat,sans-serif;font-weight:800;font-size:3.2em;line-height:1;color:#F2CD1F}
.hx-u{font-weight:700;font-size:1.1em}
.hx-d{font-size:.82em;opacity:.8;margin:4px 0 12px}
.hx-cta{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:8px}
.hp,.block{animation:none}
.rv{opacity:0;transform:translateY(24px);transition:opacity .6s,transform .6s}.rv.on{opacity:1;transform:none}
@media (prefers-reduced-motion:reduce){.hx-rot,.rv,.hx-b{transition:none}.rv{opacity:1;transform:none}}
.hx-k{color:#B6E21E;font-weight:700;letter-spacing:.16em;font-size:.8em;margin:4px 0 10px}
.hero h1 em{font-style:normal}
.hx-btns{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:10px;margin:18px 0 12px}
.hx-b{display:flex;flex-direction:column;gap:2px;border-radius:14px;padding:14px 16px;text-decoration:none;font-family:Montserrat,sans-serif}
.hx-b b{font-size:1.05em}.hx-b small{font-family:Poppins,sans-serif;font-weight:500;font-size:.82em;opacity:.85}
.hx-y{background:#F2CD1F;color:#0E2350}.hx-w{background:#fff;color:#1E7B3A}.hx-l{background:#B6E21E;color:#13124A}
.hx-proof{display:flex;flex-wrap:wrap;gap:8px 16px;font-size:.88em;opacity:.9;margin:4px 0 22px}
.hx-lf{margin:0 0 8px;font-size:.95em}
.hp{margin:26px 0 8px}
.hp h2{margin-bottom:6px}
.hp-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr));gap:14px;margin-top:12px}
.hp-c{border-radius:16px;padding:18px;display:flex;flex-direction:column;gap:8px;color:#fff}
.hp-c h3{margin:0;font-family:Montserrat,sans-serif;font-size:1.15em}
.hp-c p{margin:0;opacity:.92}
.hp-c .big{font-family:Montserrat,sans-serif;font-weight:800;font-size:1.9em;line-height:1}
.hp-c a.b{margin-top:auto;display:inline-block;text-align:center;font-weight:700;border-radius:10px;padding:12px 14px;text-decoration:none}
.hp-xt{background:#0E2350}.hp-xt .big{color:#F2CD1F}.hp-xt a.b{background:#F2CD1F;color:#0E2350}
.hp-gd{background:#1E7B3A}.hp-gd .big{color:#fff}.hp-gd a.b{background:#fff;color:#1E7B3A}
.hp-ac{background:#13124A}.hp-ac .big{color:#B6E21E}.hp-ac a.b{background:#B6E21E;color:#13124A}
.hp-v{display:grid;grid-template-columns:minmax(0,300px) 1fr;gap:16px;align-items:center;margin-top:16px;background:#F4F6FB;border-radius:16px;padding:14px}
.hp-v video{width:100%;border-radius:12px;background:#0E2350}
@media(max-width:640px){.hp-v{grid-template-columns:1fr}}
</style>"""


HOME_JS = r"""<script>
(function(){
var R=matchMedia('(prefers-reduced-motion: reduce)').matches;
var w=['sans te faire avoir','avec les bonnes quantités','avec un vrai ingénieur','sans payer en trop'],i=0,el=document.getElementById('hx-rot');
if(el&&!R)setInterval(function(){el.classList.add('out');setTimeout(function(){i=(i+1)%w.length;el.textContent=w[i];el.classList.remove('out')},350)},2600);
function fmt(n){return Math.round(n).toLocaleString('fr-FR')}
function count(e,to,ms){if(R){e.textContent=fmt(to);return}var t0=null;function st(t){t0=t0||t;var p=Math.min(1,(t-t0)/ms);p=1-Math.pow(1-p,3);e.textContent=fmt(to*p);if(p<1)requestAnimationFrame(st)}requestAnimationFrame(st)}
document.querySelectorAll('.hx-cnt').forEach(function(e){count(e,+e.dataset.n,1400)});
var mode='b',A=document.getElementById('hx-a'),B=document.getElementById('hx-b'),N=document.getElementById('hx-n'),U=document.getElementById('hx-u'),D=document.getElementById('hx-d'),L1=document.getElementById('hx-l1'),L2=document.getElementById('hx-l2'),WA=document.getElementById('hx-wa'),last=0;
var M={b:{l1:'Longueur (m)',l2:'Largeur (m)',a:4,b:4,u:'briques de 15',d:'Murs de 3 m, 1 porte et 1 fenêtre déduites, + 5 % de casse.',
  f:function(a,b){var S=2*(a+b)*3-0.9*2.1-1.2*1.2;return Math.ceil(Math.ceil(S*12.5)*1.05)},w:function(a,b,r){return 'chambre de '+a+' × '+b+' m : '+r+' briques'}},
 t:{l1:'Longueur (m)',l2:'Largeur (m)',a:4,b:4,u:'BTC 22 × 10,5 × 5,4 cm',d:'Briques de terre comprimée, mur de 10,5 cm (68 au m²), murs de 3 m, 1 porte et 1 fenêtre déduites, + 5 % de casse.',
  f:function(a,b){var S=2*(a+b)*3-0.9*2.1-1.2*1.2;return Math.ceil(Math.ceil(S*68)*1.05)},w:function(a,b,r){return 'chambre de '+a+' × '+b+' m en BTC : '+r+' BTC'}},
 d:{l1:'Longueur (m)',l2:'Largeur (m)',a:10,b:10,u:'sacs de ciment',d:'Dalle de 15 cm, béton dosé à 350 kg/m³, sacs de 50 kg.',
  f:function(a,b){return Math.ceil(a*b*0.15*350/50)},w:function(a,b,r){return 'dalle de '+a+' × '+b+' m : '+r+' sacs de ciment'}},
 c:{l1:'Longueur (m)',l2:'Largeur (m)',a:5,b:4,u:'cartons 60 × 60',d:'+ 10 % pour les coupes, carton de 1,44 m².',
  f:function(a,b){return Math.ceil(a*b*1.1/1.44)},w:function(a,b,r){return 'carrelage '+a+' × '+b+' m : '+r+' cartons'}}};
function calc(){var m=M[mode],a=Math.max(0,parseFloat(A.value)||0),b=Math.max(0,parseFloat(B.value)||0),r=(a>0&&b>0)?Math.max(0,m.f(a,b)):0;
 var from=last;last=r;if(R){N.textContent=fmt(r)}else{var t0=null;(function st(t){t0=t0||t;var p=Math.min(1,(t-t0)/450);N.textContent=fmt(from+(r-from)*p);if(p<1)requestAnimationFrame(st)})(performance.now())}
 U.textContent=m.u;D.textContent=m.d;
 WA.href='https://wa.me/221768888000?text='+encodeURIComponent('Bonjour XAMTABAX, DEVIS. Le calculateur du site me donne '+m.w(a,b,fmt(r))+'. Je veux faire vérifier mon devis.');}
document.querySelectorAll('.hx-tabs button').forEach(function(btn){btn.addEventListener('click',function(){mode=btn.dataset.m;document.querySelectorAll('.hx-tabs button').forEach(function(x){x.setAttribute('aria-selected',x===btn)});L1.textContent=M[mode].l1;L2.textContent=M[mode].l2;A.value=M[mode].a;B.value=M[mode].b;calc()})});
if(A){A.addEventListener('input',calc);B.addEventListener('input',calc);last=0;calc()}
if('IntersectionObserver' in window&&!R){var io=new IntersectionObserver(function(es){es.forEach(function(x){if(x.isIntersecting){x.target.classList.add('on');io.unobserve(x.target)}})},{threshold:.12});
 document.querySelectorAll('main .block, main .hp').forEach(function(s){s.classList.add('rv');io.observe(s)})}
})();
</script>
"""


def home_promo():
    wa = "https://wa.me/221768888000?text="
    return f"""<section class="hp" aria-labelledby="t-hp">
    <h2 id="t-hp">Le calcul de la semaine</h2>
    <div class="hp-v">
      <video autoplay muted loop playsinline controls preload="metadata" src="{SITE_URL}/assets/videos/XT_chambre_4x4_briques.mp4" aria-label="Chambre 4×4 : combien de briques ?"></video>
      <div><h3 style="margin:0 0 6px">Chambre 4×4 : combien de briques ?</h3>
        <p>La vidéo qui a fait plus de 25 000 vues sur TikTok. Une nouvelle vidéo de calcul chaque soir à 19h30.</p>
        <p class="actions"><a class="btn lime small" href="https://www.tiktok.com/@kaay.xool8" rel="noopener">♪ Suivre sur TikTok</a>
        <a class="btn small" href="{SITE_URL}/xamtabax.html">Tous les services XAMTABAX</a></p></div>
    </div>
  </section>"""


def fiche_card(f):
    cat, titre, img, glyph, desc, meta = f
    label = dict(DCATS)[cat]
    if img:
        visual = (f'<div class="fiche-ph"><img src="{SITE_URL}/assets/decouvrir/{img}.jpg" alt="{e(titre)}" loading="lazy" width="640" height="400">'
                  f'<span class="cred">Photo : {e(PHOTO_CRED[img])} · Wikimedia Commons</span></div>')
    else:
        visual = f'<div class="fiche-ph glyph" aria-hidden="true">{e(glyph)}</div>'
    pills = "".join(f"<span>{e(m)}</span>" for m in meta)
    return f"""<article class="card fiche" data-dc="{cat}">
  {visual}<div class="in">
    <span class="dcat">{e(label)}</span>
    <h3>{e(titre)}</h3>
    <p class="desc">{e(desc)}</p>
    <div class="meta">{pills}</div>
  </div>
</article>"""


def decouvrir_page():
    title = "Découvrir le Sénégal – lieux, lieux saints, cuisine | Kaay Xool"
    desc = ("Île de Gorée, Lac Rose, Touba et le Grand Magal, thiéboudienne, bissap, mots de wolof : "
            "la vitrine du Sénégal par Kaay Xool, pour les visiteurs, la diaspora et les Sénégalais.")
    chips = '<button type="button" class="chip" data-dc="" aria-pressed="true">Tout</button>' + "".join(
        f'<button type="button" class="chip" data-dc="{k}" aria-pressed="false">{e(v)}</button>' for k, v in DCATS)
    cards = "\n".join(fiche_card(f) for f in FICHES)
    return head(title, desc, "/decouvrir.html") + f"""<header class="hero">
  <div class="wrap">
    <div class="hero-top">
      <a href="{SITE_URL}/"><img class="logo" src="{SITE_URL}/assets/logo.png" alt="Kaay Xool" width="520" height="332"></a>
      <a class="ig" href="https://www.instagram.com/{INSTAGRAM}/" rel="noopener">@{INSTAGRAM}</a>
    </div>
    <h1>Découvre le Sénégal. <em>Kaay xool</em>, viens voir.</h1>
    <p>Lieux à visiter, lieux saints, cuisine, culture et boutiques, au même endroit. <span class="free">100 % gratuit</span></p>
    <form class="search" id="dsearch" role="search" action="{SITE_URL}/decouvrir.html">
      <input id="dq" name="q" type="search" placeholder="Plage, Touba, thiéb, wolof…" aria-label="Chercher dans la vitrine" autocomplete="off">
      <button class="btn lime" type="submit">Chercher</button>
    </form>
    {NAV}
  </div>
</header>

<main class="wrap">
  <p class="crumb"><a href="{SITE_URL}/objets-trouves.html">← Objets perdus et trouvés</a></p>
  <section aria-labelledby="t-vitrine">
    <h2 id="t-vitrine">Découvrir le Sénégal</h2>
    <div class="filters"><div class="chips" id="dcats" role="group" aria-label="Rubrique">{chips}</div></div>
    <p class="count" id="dcount" aria-live="polite"></p>
    <div class="grid" id="dlist">
{cards}
    </div>
    <div class="empty" id="dnone" hidden><b>Aucune fiche ne correspond</b>Essayez un autre mot ou choisissez « Tout ».</div>
  </section>
  <section class="block" aria-labelledby="t-boutique">
    <h2 id="t-boutique">Ta boutique dans la vitrine</h2>
    <div class="panel"><p>Commerçant, artisan, restaurant, agence ou entreprise ? Kaay Xool présente ton activité avec photos, description et contact. Écris-nous sur Instagram <a href="https://ig.me/m/{INSTAGRAM}" rel="noopener">@{INSTAGRAM}</a> ou à <strong>{EMAIL}</strong>.</p></div>
  </section>
</main>
""" + FOOTER


def opts(items):
    return "".join(f"<option>{e(x)}</option>" for x in items)


HOME_CSS = """<style>
.hm{min-height:calc(100svh - 46px);display:flex;flex-direction:column;justify-content:center;padding:18px 0 22px}
.hm .hero-top{margin-bottom:10px}
.hm-hi{font-family:Montserrat,sans-serif;font-size:clamp(26px,7vw,44px);line-height:1.15;margin:4px 0 8px}
.hm-hi span{color:#B6E21E}
.hm-ex{max-width:640px;margin:0 0 16px;color:#e4e6f7;font-size:1.02em}
.hm-t{display:grid;grid-template-columns:repeat(2,1fr);gap:10px;max-width:760px}
@media(min-width:720px){.hm-t{grid-template-columns:repeat(3,1fr)}}
.hm-t a{display:flex;flex-direction:column;gap:2px;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.16);border-radius:16px;padding:12px 12px 11px;color:#fff;text-decoration:none;transition:transform .2s,background .2s}
.hm-t a:hover{transform:translateY(-2px);background:rgba(255,255,255,.14)}
.hm-t .ic{font-size:24px;line-height:1}
.hm-t b{font-family:Montserrat,sans-serif;font-size:.98em;margin-top:4px}
.hm-t small{color:#c9cce8;font-size:.82em;line-height:1.3}
.hm-t a.wa{background:#25D366;border-color:#25D366;color:#06301a}.hm-t a.wa small{color:#0b4a27}
.hm-f{margin:14px 0 0;font-size:.85em;color:#b9bce0}
</style>"""

HOME_RUBRIQUES = [
    ("🏗️", "XAMTABAX", "/xamtabax.html", "Construire sans se faire avoir : devis vérifié, calculateur"),
    ("🎓", "XAMXAM Academy", "/academy.html", "Apprendre un métier, même sans diplôme"),
    ("🔑", "Kaay FAYE", "/kaay-faye.html", "Bailleurs : le loyer payé par Wave ou Orange Money"),
    ("🔎", "Objets trouvés", "/objets-trouves.html", "Chercher ou déclarer un objet perdu, gratuit"),
    ("📢", "Annonces & vidéos pub", "/annonces.html", "Fais connaître ton entreprise, commande ta vidéo"),
    ("🌍", "Découvrir", "/decouvrir.html", "Lieux, cuisine et culture du Sénégal"),
]


def index_page():
    title = "Kaay Xool – construire, apprendre, louer et retrouver au Sénégal"
    desc = ("Kaay Xool réunit XAMTABAX (contrôle de devis par un ingénieur génie civil), XAMXAM Academy (formations avec attestation), "
            "Kaay FAYE (loyers payés par Wave ou Orange Money) et les annonces gratuites d'objets perdus et trouvés.")
    tiles = "".join(f'<a href="{SITE_URL}{href}"><span class="ic">{ic}</span><b>{e(t)}</b><small>{e(d)}</small></a>'
                    for ic, t, href, d in HOME_RUBRIQUES)
    tiles += (f'<a class="wa" href="https://wa.me/221768888000?text={quote("Bonjour Kaay Xool, j'ai une question.")}" rel="noopener">'
              '<span class="ic">💬</span><b>Une question ?</b><small>WhatsApp 76 888 80 00</small></a>')
    return head(title, desc, "/", HOME_CSS) + f"""<header class="hero hm">
  <div class="wrap">
    <div class="hero-top">
      <a href="{SITE_URL}/"><img class="logo" src="{SITE_URL}/assets/logo.png" alt="Kaay Xool" width="520" height="332"></a>
      <a class="ig" href="https://www.instagram.com/{INSTAGRAM}/" rel="noopener">@{INSTAGRAM}</a>
    </div>
    <h1 class="hm-hi">Bienvenue sur <span>Kaay Xool</span> 👋</h1>
    <p class="hm-ex">Ici, tout est au même endroit pour t'aider au Sénégal : construire ta maison sans te faire avoir, apprendre un métier, encaisser tes loyers sans courir, et retrouver ce que tu as perdu. Choisis ce dont tu as besoin :</p>
    <nav class="hm-t" aria-label="Rubriques">{tiles}</nav>
    <p class="hm-f">Kaay Xool · {EMAIL} · Instagram @{INSTAGRAM}</p>
  </div>
</header>
</body>
</html>
"""


def objets_page(rows):
    title = "Objets perdus et trouvés au Sénégal – annonces gratuites | Kaay Xool"
    desc = ("Annonces gratuites d'objets perdus et trouvés à Dakar et partout au Sénégal : téléphones, papiers, animaux. "
            "Déclarez en 1 minute, on publie et on partage. Votre numéro n'est jamais publié.")
    ld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "Organization", "name": "Kaay Xool", "url": SITE_URL + "/", "logo": SITE_URL + "/assets/logo.png",
             "email": EMAIL, "sameAs": [f"https://www.instagram.com/{INSTAGRAM}/"]},
            {"@type": "WebSite", "name": "Kaay Xool", "url": SITE_URL + "/", "inLanguage": "fr",
             "potentialAction": {"@type": "SearchAction", "target": SITE_URL + "/objets-trouves.html?q={search_term_string}",
                                 "query-input": "required name=search_term_string"}},
        ],
    }
    extra = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n'
    counts = {k: sum(1 for r in rows if r["type"] == k) for k in TYPES}
    types = f'<button type="button" class="chip" data-t="" aria-pressed="true">Toutes les annonces</button>' + "".join(
        f'<button type="button" class="chip" data-t="{k}" aria-pressed="false">{v[0]} ({counts[k]})</button>' for k, v in TYPES.items())
    cats = '<button type="button" class="chip" data-c="" aria-pressed="true">Toutes catégories</button>' + "".join(
        f'<button type="button" class="chip" data-c="{e(c)}" aria-pressed="false">{e(c)}</button>' for c in CATS)
    if rows:
        cards = "\n".join(card(a) for a in rows)
        empty = ('<div class="empty" id="none" hidden><b>Aucune annonce ne correspond</b>Essayez un autre mot ou retirez un filtre. '
                 'Sinon, déclarez-le : on publie et on partage pour vous.<span class="actions">'
                 '<button class="btn small" type="button" id="reset">Effacer la recherche</button>'
                 '<a class="btn lime small" href="#declarer">Déclarer</a></span></div>')
    else:
        cards = ""
        empty = ('<div class="empty"><b>Les annonces arrivent bientôt</b>Les objets, papiers, animaux et personnes signalés à '
                 'Kaay Xool apparaîtront ici. Vous avez perdu ou trouvé quelque chose ?'
                 '<a class="btn lime" href="#declarer">Déclarer maintenant</a></div><span id="none" hidden></span>')
    quick = "".join(f'<button type="button" data-q="{e(q)}">{e(q)}</button>' for q in QUICK)
    return head(title, desc, "/objets-trouves.html", extra) + f"""<header class="hero">
  <div class="wrap">
    <div class="hero-top">
      <a href="{SITE_URL}/"><img class="logo" src="{SITE_URL}/assets/logo.png" alt="Kaay Xool" width="520" height="332"></a>
      <a class="ig" href="https://www.instagram.com/{INSTAGRAM}/" rel="noopener">@{INSTAGRAM}</a>
    </div>
    <p class="hx-lf"><b>Objet perdu ou trouvé ?</b> Cherche parmi les annonces, c'est <span class="free">100 % gratuit</span></p>
    <form class="search" id="search-form" role="search" action="{SITE_URL}/objets-trouves.html">
      <input id="q" name="q" type="search" placeholder="Téléphone, carte d'identité, Keur Massar…" aria-label="Rechercher une annonce" autocomplete="off">
      <button class="btn lime" type="submit">Chercher</button>
    </form>
    <div class="quick" id="quick"><span>Recherches fréquentes :</span>{quick}</div>
  </div>
</header>

<main class="wrap">
  <section aria-labelledby="t-annonces">
    <h2 id="t-annonces">Les annonces</h2>
    <div class="filters">
      <div class="chips" id="types" role="group" aria-label="Type d'annonce">{types}</div>
      <div class="chips" id="cats" role="group" aria-label="Catégorie">{cats}</div>
    </div>
    <p class="count" id="count" aria-live="polite"></p>
    <div class="grid" id="list">
{cards}
    </div>
    {empty}
  </section>

  <section class="block" id="declarer" aria-labelledby="t-declarer">
    <h2 id="t-declarer">Déclarer un objet perdu ou trouvé</h2>
    <div class="panel">
      <form id="form" class="form" novalidate>
        <label>Type<select id="f-type"><option>Perdu</option><option>Trouvé</option><option>Personne recherchée</option></select></label>
        <label>Catégorie<select id="f-cat">{opts(CATS)}</select></label>
        <label class="full">Quoi ?<input id="f-quoi" maxlength="80" placeholder="Ex. Téléphone noir, coque rouge"></label>
        <label>Où ?<input id="f-ou" maxlength="80" placeholder="Ex. Marché de Keur Massar"></label>
        <label>Ville<select id="f-ville">{opts(VILLES)}</select></label>
        <label>Quand ?<input id="f-quand" type="date"></label>
        <label>Votre prénom<input id="f-nom" maxlength="40" placeholder="Ex. Awa"></label>
        <label class="full">Signe distinctif<textarea id="f-signe" maxlength="300" placeholder="Ex. Autocollant sur l'arrière, fissure en haut de l'écran"></textarea></label>
        <div class="full actions"><button class="btn dark" type="submit">Préparer mon message</button></div>
      </form>
      <p class="err" id="err" hidden></p>
      <div id="result" hidden>
        <div class="out" id="out"></div>
        <div class="actions">
          <button class="btn lime" type="button" id="copy" data-copy="">Copier le message</button>
          <a class="btn dark" id="mail" href="mailto:{EMAIL}">Envoyer par e-mail</a>
          <a class="btn" href="https://ig.me/m/{INSTAGRAM}" rel="noopener">Ouvrir Instagram @{INSTAGRAM}</a>
        </div>
        <p class="hint">Le plus rapide : <strong>Envoyer par e-mail</strong>, ajoutez une photo si possible, puis envoyez. Ou copiez le message et collez-le dans nos messages privés Instagram. Adresse : <strong>{EMAIL}</strong>.</p>
      </div>
    </div>
  </section>

  <section class="block" aria-labelledby="t-comment">
    <h2 id="t-comment">Comment ça marche</h2>
    <div class="how">
      <div class="steps">
        <div class="step"><b>1. Déclarez en 1 minute</b>Quoi, où, quand, et une photo si possible, par le formulaire ou en message privé sur Instagram.</div>
        <div class="step"><b>2. On publie et on partage</b>Votre annonce arrive ici et sur notre page Instagram, puis circule dans tout le quartier.</div>
        <div class="step"><b>3. Vous retrouvez</b>On met en relation celui qui a perdu et celui qui a trouvé. Votre numéro n'est jamais publié.</div>
      </div>
      <a class="poster" href="{SITE_URL}/assets/affiche.jpg"><img src="{SITE_URL}/assets/affiche.jpg" alt="Affiche Kaay Xool : Perdu ? Trouvé ? Kaay Xool vous aide à le retrouver, partout au Sénégal. 100 % gratuit. Déclarez en 1 minute, on publie et on partage, vous retrouvez. Votre numéro n'est jamais publié. Ne payez jamais pour récupérer un objet." width="1080" height="1440" loading="lazy"></a>
    </div>
  </section>

  <section class="block" aria-labelledby="t-villes">
    <h2 id="t-villes">Objets perdus par ville</h2>
    <nav class="chips wraps" aria-label="Villes">{city_links()}</nav>
  </section>

  <section class="block" aria-labelledby="t-securite">
    <h2 id="t-securite">Nos règles de sécurité</h2>
    <div class="panel">
      <ul class="rules">
        <li>Ne payez jamais pour récupérer un objet.</li>
        <li>Faites la remise dans un lieu public, de jour, si possible accompagné.</li>
        <li>Avant de rendre un objet, posez une question de contrôle au propriétaire (fond d'écran, contenu du sac, détail caché).</li>
        <li>Nous floutons les numéros des papiers d'identité et ne publions pas votre téléphone : les contacts passent par Kaay Xool.</li>
      </ul>
      <div class="alert"><strong>Personne disparue :</strong> prévenez d'abord la police ou la gendarmerie. Nous publions un avis de recherche uniquement avec l'accord de la famille.</div>
    </div>
  </section>
</main>
""" + FOOTER


def annonce_page(a):
    title = f"{headline(a)} – Réf. {a['ref']} | Kaay Xool"
    desc = " ".join(x for x in [
        f"{TYPES[a['type']][1].capitalize()} : {a['quoi']}.",
        f"Lieu : {place(a)}." if place(a) else "",
        f"Le {fdate(a['date'])}." if a["date"] else "",
        a["desc"],
        f"Contactez Kaay Xool avec la référence {a['ref']}.",
    ] if x)[:300]
    photo = f'<img class="photo" src="{e(a["photo"])}" alt="{e(a["quoi"])}">' if a["photo"] else ""
    act = ('<p class="alert">Cette annonce est close : l\'objet ou la personne a été retrouvé.</p>'
           if a["type"] == "retrouve" else contact_block(a))
    return head(title, desc, f"/annonce/{a['ref']}.html") + f"""<header class="hero">
  <div class="wrap">
    <div class="hero-top">
      <a href="{SITE_URL}/"><img class="logo" src="{SITE_URL}/assets/logo.png" alt="Kaay Xool" width="520" height="332"></a>
      <a class="ig" href="https://www.instagram.com/{INSTAGRAM}/" rel="noopener">@{INSTAGRAM}</a>
    </div>
  </div>
</header>
<main class="wrap">
  <p class="crumb"><a href="{SITE_URL}/objets-trouves.html">← Toutes les annonces</a></p>
  <article class="detail">
    <div class="top"><span class="badge {a['type']}">{TYPES[a['type']][1]}</span><span class="ref">Réf. {e(a['ref'])}</span></div>
    <h1>{e(headline(a))}</h1>
    {photo}
    {f'<p style="margin:0;white-space:pre-wrap">{e(a["desc"])}</p>' if a["desc"] else ""}
    <dl class="kv">
      <dt>Catégorie</dt><dd>{e(a['cat'])}</dd>
      <dt>Lieu</dt><dd>{e(place(a)) or "Non précisé"}</dd>
      <dt>Date</dt><dd>{fdate(a['date']) or "Non précisée"}</dd>
    </dl>
    {act}
    <p class="hint">Ne payez jamais pour récupérer un objet. Faites la remise dans un lieu public, de jour.</p>
  </article>
</main>
""" + FOOTER


def city_page(ville, rows):
    mine = [a for a in rows if plain(a["ville"]) == plain(ville)]
    open_ = [a for a in mine if a["type"] != "retrouve"]
    lieux = LIEUX.get(ville)
    title = f"Objets perdus et trouvés à {ville} | Kaay Xool"
    desc = (f"Téléphone, carte d'identité, clés ou animal perdu à {ville} ? Consultez les annonces d'objets perdus "
            f"et trouvés à {ville} et déclarez gratuitement ce que vous avez perdu ou trouvé avec Kaay Xool.")
    intro = (f"Vous avez perdu ou trouvé quelque chose à {ville}"
             + (f", par exemple vers {lieux}" if lieux else "")
             + " ? Kaay Xool publie votre annonce, la partage sur Instagram et met en relation celui qui a perdu "
               "et celui qui a trouvé. C'est gratuit, et votre numéro n'est jamais publié.")
    if mine:
        listing = f'<p class="count">{len(open_)} annonce{"s" if len(open_) > 1 else ""} en cours à {e(ville)}</p><div class="grid">' + "\n".join(card(a) for a in mine) + "</div>"
    else:
        listing = (f'<div class="empty"><b>Aucune annonce à {e(ville)} pour le moment</b>'
                   f'Vous avez perdu ou trouvé quelque chose à {e(ville)} ? Déclarez-le, on publie et on partage pour vous.'
                   f'<a class="btn lime" href="{SITE_URL}/objets-trouves.html#declarer">Déclarer gratuitement</a></div>')
    return head(title, desc, f"/objets-perdus/{slug(ville)}.html") + f"""<header class="hero">
  <div class="wrap">
    <div class="hero-top">
      <a href="{SITE_URL}/"><img class="logo" src="{SITE_URL}/assets/logo.png" alt="Kaay Xool" width="520" height="332"></a>
      <a class="ig" href="https://www.instagram.com/{INSTAGRAM}/" rel="noopener">@{INSTAGRAM}</a>
    </div>
    <h1>Objets perdus et trouvés à <em>{e(ville)}</em></h1>
    <p>{e(intro)}</p>
    <form class="search" role="search" action="{SITE_URL}/objets-trouves.html">
      <input name="q" type="search" placeholder="Rechercher partout au Sénégal…" aria-label="Rechercher une annonce" autocomplete="off">
      <button class="btn lime" type="submit">Chercher</button>
    </form>
  </div>
</header>
<main class="wrap">
  <p class="crumb"><a href="{SITE_URL}/objets-trouves.html">← Toutes les annonces du Sénégal</a></p>
  <section aria-labelledby="t-ville">
    <h2 id="t-ville">Annonces à {e(ville)}</h2>
    {listing}
  </section>
  <section class="block" aria-labelledby="t-comment">
    <h2 id="t-comment">Perdu quelque chose à {e(ville)} ?</h2>
    <div class="steps">
      <div class="step"><b>1. Déclarez en 1 minute</b>Quoi, où, quand, et une photo si possible, par le <a href="{SITE_URL}/objets-trouves.html#declarer">formulaire</a> ou en message privé sur Instagram <a href="https://ig.me/m/{INSTAGRAM}" rel="noopener">@{INSTAGRAM}</a>.</div>
      <div class="step"><b>2. On publie et on partage</b>Votre annonce arrive sur Kaay Xool et sur notre Instagram, puis circule à {e(ville)}.</div>
      <div class="step"><b>3. Vous retrouvez</b>On met en relation celui qui a perdu et celui qui a trouvé. Ne payez jamais pour récupérer un objet.</div>
    </div>
  </section>
  <section class="block" aria-labelledby="t-villes">
    <h2 id="t-villes">Autres villes</h2>
    <nav class="chips wraps" aria-label="Villes">{city_links(ville)}</nav>
  </section>
</main>
""" + FOOTER



XT_SERVICES = [
    ("📐", "Études", "Plans et DAO (AutoCAD), métrés, devis quantitatifs et estimatifs, dossiers d'appel d'offres."),
    ("👷", "Suivi des travaux", "Surveillance de chantier, contrôle des quantités et de la qualité, validation des attachements et décomptes, réception."),
    ("🤝", "Assistance au maître d'ouvrage", "Choix de l'entreprise, analyse des offres, contrats, planning et suivi du budget."),
    ("🌍", "Suivi de chantier diaspora", "Tu construis au pays depuis l'étranger ? Visite chaque semaine, photos, rapport et vérification des factures."),
]
XT_DOMAINES = ["Routes et VRD", "Hydraulique", "Assainissement", "Bâtiment", "Électricité",
               "Télécommunications", "Énergie solaire", "Topographie et géotechnique"]
XT_REFS = ["VDN Section 3 : 15 km, 3 autoponts (conducteur de travaux)",
           "PROMOVILLES lots 1 et 2, Dakar et Rufisque (chef de projet)",
           "VRD Senelec Hann : réseaux, voiries, bassins",
           "Châteaux d'eau et forages : Louga, Nguidilé, Boulal",
           "Campus social UGB, Saint-Louis : bâtiments R+4",
           "15 ans de chantiers routes, VRD, hydraulique et bâtiment"]


XT_CSS = """<style>
.xt-hero{background:#14324F;color:#fff;padding:40px 0 34px}
.xt-hero h1{font-family:Montserrat,sans-serif;font-size:clamp(34px,8vw,60px);margin:0;letter-spacing:1px}
.xt-hero h1 span{color:#E9B949}
.xt-hero .sub{letter-spacing:6px;color:#cfe3d6;font-weight:600;margin:4px 0 16px}
.xt-hero p{max-width:720px}
.xt-hero .slg{color:#E9B949;font-weight:600}
.xt-btns{display:flex;flex-wrap:wrap;gap:10px;margin-top:18px}
.xt-btns a{display:inline-block;padding:12px 18px;border-radius:10px;font-weight:600;text-decoration:none}
.xt-wa{background:#25D366;color:#06301a}.xt-mail{background:#E9B949;color:#14324F}.xt-pdf{background:#fff;color:#14324F}
.xt-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:14px;margin:14px 0 28px}
.xt-card{background:#F3F7F4;border-left:6px solid #1E7B3A;border-radius:12px;padding:16px 18px}
.xt-card h3{margin:0 0 6px;color:#14324F}
.xt-card.hl{background:#FFF6DD;border-left-color:#E9B949}
.xt-dom{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 28px;padding:0;list-style:none}
.xt-dom li{background:#14324F;color:#fff;border-radius:999px;padding:8px 14px;font-weight:600}
.xt-refs li{margin-bottom:6px}
.xt-note{font-size:.9em;color:#6b7a87;font-style:italic}
.xt-img{max-width:100%;height:auto;border-radius:12px;box-shadow:0 4px 18px rgba(0,0,0,.12);margin-top:10px}
.xt-offres{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:14px;margin:14px 0 30px}
.xt-offre{background:#fff;border:2px solid #14324F;border-radius:14px;padding:18px;display:flex;flex-direction:column}
.xt-offre.top{border-color:#E9B949;background:#FFF9E8}
.xt-offre h3{margin:0 0 4px;color:#14324F;font-size:1.1em}
.xt-prix{font-family:Montserrat,sans-serif;font-size:1.7em;font-weight:800;color:#1E7B3A;margin:4px 0 8px}
.xt-prix small{font-size:.5em;color:#6b7a87;font-weight:600}
.xt-offre ul{padding-left:18px;margin:0 0 14px;flex:1}
.xt-offre a{display:block;text-align:center;background:#25D366;color:#06301a;font-weight:700;padding:11px;border-radius:10px;text-decoration:none}
.xt-vids{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:14px;margin:14px 0 14px}
.xt-vids video{width:100%;aspect-ratio:9/16;border-radius:12px;background:#14324F}
.xt-social{display:flex;flex-wrap:wrap;gap:10px;margin:6px 0 30px}
.xt-social a{padding:11px 16px;border-radius:10px;font-weight:700;text-decoration:none;color:#fff}
.xt-yt{background:#E62117}.xt-tt{background:#111}
</style>"""


def xamtabax_page():
    title = "XAMTABAX Ingénierie – bureau d'études, suivi et contrôle des travaux à Dakar"
    desc = ("Études, suivi de chantier, assistance au maître d'ouvrage et suivi de chantier pour la diaspora. "
            "Routes, hydraulique, bâtiment, électricité, télécoms, solaire. Dakar, Sénégal.")
    wa = "https://wa.me/221768888000?text=" + "Bonjour%20XAMTABAX%2C%20j%27ai%20un%20projet%20de%20construction"
    css = XT_CSS + HOME_PROMO_CSS
    def wa_for(msg):
        return "https://wa.me/221768888000?text=" + quote(msg)
    offres = [
        ("Contrôle de devis", "3 000 F", "", False,
         ["Quantités recalculées (ciment, fer, béton)", "Lignes gonflées signalées", "Réponse sous 24 h sur WhatsApp"],
         "Bonjour XAMTABAX, je veux faire contrôler mon devis (3 000 F)."),
        ("Suivi de chantier diaspora", "75 000 F", "/ mois", True,
         ["Visites de contrôle sur ton chantier", "Photos et vidéos chaque semaine", "Rapport clair, sans jargon"],
         "Bonjour XAMTABAX, je construis depuis l'étranger et je veux un suivi de chantier."),
        ("Guide « Liste des matériaux »", "2 000 F", "PDF", False,
         ["Briques pour une chambre de 3×3 à 6×8 m", "Clôture, dalle, poteaux et carrelage", "Téléchargement immédiat après paiement"],
         "https://srzdsqyr.mychariow.online/prd_ui459won"),
        ("Guide « Construire au Sénégal »", "5 000 F", "PDF", False,
         ["15 pages de conseils pratiques", "Prix, dosages, pièges à éviter", "Envoyé directement sur WhatsApp"],
         "Bonjour XAMTABAX, je veux le guide Construire au Sénégal (5 000 F)."),
    ]
    def btn(m):
        if m.startswith("http"):
            return f'<a href="{m}" rel="noopener">📘 Acheter le guide</a>'
        return f'<a href="{wa_for(m)}" rel="noopener">💬 Commander sur WhatsApp</a>'
    offres_html = "".join(
        f'<article class="xt-offre{" top" if top else ""}"><h3>{e(t)}</h3>'
        f'<div class="xt-prix">{e(p)} <small>{e(u)}</small></div>'
        f'<ul>{"".join(f"<li>{e(x)}</li>" for x in pts)}</ul>'
        f'{btn(m)}</article>'
        for t, p, u, top, pts, m in offres)
    vids = [("XT_chambre_4x4_briques.mp4", "Chambre 4×4 : combien de briques ? (plus de 25 000 vues)"),
            ("XT_12_poteaux_ciment.mp4", "12 poteaux de 3 m : combien de sacs de ciment ?"),
            ("XT_fondation_R1_150m2.mp4", "Combien coûte la fondation d'une R+1 de 150 m² ?")]
    vids_html = "".join(
        f'<figure style="margin:0"><video controls preload="metadata" playsinline src="{SITE_URL}/assets/videos/{f}#t=0.5" '
        f'aria-label="{e(c)}"></video><figcaption style="font-size:.9em;margin-top:6px">{e(c)}</figcaption></figure>'
        for f, c in vids)
    cards = "".join(f'<article class="xt-card{" hl" if "diaspora" in t else ""}"><h3>{i} {e(t)}</h3><p>{e(d)}</p></article>'
                    for i, t, d in XT_SERVICES)
    doms = "".join(f"<li>{e(d)}</li>" for d in XT_DOMAINES)
    refs = "".join(f"<li>{e(r)}</li>" for r in XT_REFS)
    return head(title, desc, "/xamtabax.html", css) + f"""<header class="xt-hero">
  <div class="wrap">
    <p class="crumb"><a href="{SITE_URL}/" style="color:#cfe3d6">← Kaay Xool</a></p>
    <h1>XAM<span>TABAX</span></h1>
    <div class="sub">INGÉNIERIE</div>
    <p><span class="slg">« Xam-xam ci sa tabax »</span> : le savoir au service de ta construction.<br>
    Bureau d'études, suivi et contrôle des travaux, à Dakar et dans tout le Sénégal.</p>
    <div class="xt-btns">
      <a class="xt-wa" href="{wa}" rel="noopener">💬 WhatsApp : 76 888 80 00</a>
      <a class="xt-mail" href="mailto:kaayxoolli@gmail.com?subject=Projet%20XAMTABAX">✉️ kaayxoolli@gmail.com</a>
      <a class="xt-pdf" href="{SITE_URL}/assets/xamtabax/XAMTABAX_Ingenierie_plaquette.pdf">📄 Télécharger la plaquette</a>
      <a class="xt-mail" href="{SITE_URL}/academy.html">🎓 Formations XAMXAM Academy</a>
      <a class="xt-pdf" href="{SITE_URL}/xamtabax-afrique.html">🌍 Tu construis ailleurs en Afrique ?</a>
    </div>
    <h2 style="color:#fff;margin:26px 0 10px">Calcule tes matériaux</h2>
    <div class="hx-calc" id="hx-calc">
      <div class="hx-tabs" role="tablist">
        <button type="button" role="tab" aria-selected="true" data-m="b">🧱 Briques</button>
        <button type="button" role="tab" aria-selected="false" data-m="t">🟫 BTC</button>
        <button type="button" role="tab" aria-selected="false" data-m="d">🏗️ Dalle</button>
        <button type="button" role="tab" aria-selected="false" data-m="c">◻️ Carrelage</button>
      </div>
      <div class="hx-in">
        <label><span id="hx-l1">Longueur (m)</span><input id="hx-a" type="number" inputmode="decimal" min="1" max="50" step="0.5" value="4"></label>
        <label><span id="hx-l2">Largeur (m)</span><input id="hx-b" type="number" inputmode="decimal" min="1" max="50" step="0.5" value="4"></label>
      </div>
      <div class="hx-out"><div class="hx-n" id="hx-n">587</div><div class="hx-u" id="hx-u">briques de 15</div></div>
      <p class="hx-d" id="hx-d">Murs de 3 m, 1 porte et 1 fenêtre déduites, + 5 % de casse.</p>
      <div class="hx-cta"><a id="hx-wa" class="hx-b hx-y" href="#" rel="noopener"><b>Ton devis dit plus ? Écris DEVIS</b><small>Je le vérifie : 3 000 F</small></a>
      <a class="hx-b hx-w" href="https://srzdsqyr.mychariow.online/prd_ui459won" rel="noopener"><b>Toutes les quantités</b><small>Guide PDF 2 000 F</small></a></div>
    </div>
  </div>
</header>
<main class="wrap">
  {home_promo()}
  <a href="{SITE_URL}/guides.html" style="display:block;background:#B6E21E;color:#13124A;font-weight:800;border-radius:14px;padding:14px 18px;text-decoration:none;margin:18px 0">📘 Guides gratuits : ciment, fer, briques, fissures, ajouter un étage →</a>
  <h2>Nos offres</h2>
  <div class="xt-offres">{offres_html}</div>
  <h2>Nos services</h2>
  <div class="xt-grid">{cards}</div>
  <h2>Nos domaines d'intervention</h2>
  <ul class="xt-dom">{doms}</ul>
  <h2>L'expérience de notre ingénieur fondateur</h2>
  <p><strong>Matsarr GUEYE</strong>, ingénieur génie civil, spécialité routes et ouvrages d'art.</p>
  <ul class="xt-refs">{refs}</ul>
  <p class="xt-note">Références acquises par Matsarr GUEYE au sein des entreprises où il a exercé.</p>
  <h2>Nos conseils en vidéo</h2>
  <div class="xt-vids">{vids_html}</div>
  <div class="xt-social">
    <a class="xt-yt" href="https://www.youtube.com/@xamtabax" rel="noopener">▶ Chaîne YouTube</a>
    <a class="xt-tt" href="https://www.tiktok.com/@kaay.xool8" rel="noopener">♪ TikTok</a>
  </div>
  <h2>La plaquette</h2>
  <img class="xt-img" src="{SITE_URL}/assets/xamtabax/plaquette.jpg" alt="Plaquette XAMTABAX Ingénierie" width="1240" height="1754" loading="lazy">
</main>
{HOME_JS}
""" + FOOTER


def xamtabax_afrique_page():
    title = "XAMTABAX Afrique – ton ingénieur génie civil à distance"
    desc = ("Contrôle de devis, devis estimatif sur plan et conseil en appel vidéo, à distance, pour la Côte d'Ivoire, "
            "le Mali, le Burkina Faso, le Bénin, le Togo, le Niger, la Guinée-Bissau et le Sénégal. Paiement en franc CFA.")
    css = XT_CSS + """<style>
.af-pays{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 0;padding:0;list-style:none}
.af-pays li{background:#fff;color:#14324F;border-radius:999px;padding:7px 13px;font-weight:600;font-size:.92em}
.af-steps{counter-reset:s;list-style:none;padding:0;display:grid;gap:12px;margin:14px 0 30px}
.af-steps li{counter-increment:s;display:grid;grid-template-columns:40px 1fr;gap:12px;align-items:start}
.af-steps li::before{content:counter(s);display:grid;place-items:center;width:40px;height:40px;border-radius:50%;background:#E9B949;color:#14324F;font-weight:800;font-family:Montserrat,sans-serif}
.af-box{background:#F3F7F4;border-left:6px solid #1E7B3A;border-radius:12px;padding:14px 18px;margin:0 0 24px}
</style>"""
    def wa_for(msg):
        return "https://wa.me/221768888000?text=" + quote(msg)
    offres = [
        ("Contrôle de devis", "3 000 F", "CFA", False,
         ["Envoie ton devis et ton plan", "Quantités recalculées (ciment, fer, béton, briques)", "Lignes gonflées signalées, réponse sous 24 à 48 h"],
         "Bonjour XAMTABAX, je construis en Afrique (pays : ) et je veux faire contrôler mon devis (3 000 F)."),
        ("Devis estimatif sur plan", "25 000 à 50 000 F", "CFA", True,
         ["Quantités poste par poste (fondation, élévation, dalle…)", "Main-d'œuvre et matériaux aux prix de ta ville", "Rapport PDF clair, prix annoncé avant de commencer"],
         "Bonjour XAMTABAX, je construis en Afrique (pays et ville : ) et je veux un devis estimatif à partir de mon plan."),
        ("Conseil en appel vidéo", "10 000 F", "30 min", False,
         ["Tes questions avant de construire ou d'acheter", "Plan, terrain, budget, choix de l'entreprise", "Sur WhatsApp, à l'heure qui t'arrange"],
         "Bonjour XAMTABAX, je veux un appel conseil de 30 minutes (10 000 F)."),
        ("Guide PDF pour construire", "5 000 F", "PDF", False,
         ["15 pages de conseils pratiques", "Dosages, contrôles, pièges à éviter", "Envoyé directement sur WhatsApp"],
         "Bonjour XAMTABAX, je veux le guide PDF pour construire (5 000 F)."),
    ]
    offres_html = "".join(
        f'<article class="xt-offre{" top" if top else ""}"><h3>{e(t)}</h3>'
        f'<div class="xt-prix">{e(p)} <small>{e(u)}</small></div>'
        f'<ul>{"".join(f"<li>{e(x)}</li>" for x in pts)}</ul>'
        f'<a href="{wa_for(m)}" rel="noopener">💬 Commander sur WhatsApp</a></article>'
        for t, p, u, top, pts, m in offres)
    pays = ["Sénégal", "Côte d'Ivoire", "Mali", "Burkina Faso", "Bénin", "Togo", "Niger", "Guinée-Bissau"]
    wa = wa_for("Bonjour XAMTABAX, je construis en Afrique (pays : ) et j'ai une question.")
    return head(title, desc, "/xamtabax-afrique.html", css) + f"""<header class="xt-hero">
  <div class="wrap">
    <p class="crumb"><a href="{SITE_URL}/xamtabax.html" style="color:#cfe3d6">← XAMTABAX Ingénierie</a></p>
    <h1>XAM<span>TABAX</span> Afrique</h1>
    <div class="sub">TON INGÉNIEUR, À DISTANCE</div>
    <p>Tu construis en Côte d'Ivoire, au Mali, au Burkina, au Bénin, au Togo, au Niger ou en Guinée-Bissau ?
    Envoie ton plan et ton devis sur WhatsApp : <strong>un ingénieur génie civil avec 15 ans d'expérience</strong> les vérifie depuis Dakar, avant que tu paies ton entrepreneur.</p>
    <ul class="af-pays">{"".join(f"<li>{e(x)}</li>" for x in pays)}</ul>
    <div class="xt-btns"><a class="xt-wa" href="{wa}" rel="noopener">💬 WhatsApp : +221 76 888 80 00</a></div>
  </div>
</header>
<main class="wrap">
  <h2>Nos services à distance</h2>
  <div class="xt-offres">{offres_html}</div>
  <h2>Comment ça marche</h2>
  <ol class="af-steps">
    <li><div><b>Envoie ton plan ou ton devis</b><br>Sur WhatsApp, en photo ou en PDF, avec ton pays et ta ville.</div></li>
    <li><div><b>On t'annonce le prix et le délai</b><br>Avant de commencer, sans engagement.</div></li>
    <li><div><b>Tu paies en franc CFA</b><br>Par Wave ou Orange Money, selon ton pays.</div></li>
    <li><div><b>Tu reçois ton rapport</b><br>En PDF sur WhatsApp, en général sous 24 à 72 h.</div></li>
  </ol>
  <div class="af-box"><b>Les prix changent d'un pays à l'autre.</b> Les quantités (béton, ciment, fer, briques) se calculent de la même façon partout. Pour les prix des matériaux et de la main-d'œuvre, on utilise ceux de ta ville : tu nous les donnes, ou on les vérifie ensemble.</div>
  <div class="af-box"><b>Suivi de chantier sur place :</b> pour le moment au Sénégal uniquement (75 000 F par mois). Pour un autre pays, écris-nous : nous te dirons ce qui est possible.</div>
  <p>Tu es dans un autre pays d'Afrique ? Écris-nous quand même sur WhatsApp, nous verrons ensemble comment t'aider.</p>
  <div class="xt-social">
    <a class="xt-yt" href="https://www.youtube.com/@xamtabax" rel="noopener">▶ Chaîne YouTube</a>
    <a class="xt-tt" href="https://www.tiktok.com/@kaay.xool8" rel="noopener">♪ TikTok</a>
  </div>
</main>
""" + FOOTER


ACADEMY_FORMATIONS = [
    ("Informatique et gestion", [
        ("Bureautique Word et Excel", "30 h", "60 000 F"),
        ("Comptabilité pratique et Excel de gestion", "30 h", "75 000 F"),
        ("Marketing digital pour commerçants", "20 h", "40 000 F"),
        ("Initiation informatique pour collégiens", "20 h", "25 000 F"),
    ]),
    ("BTP (XAMTABAX)", [
        ("AutoCAD bâtiment et VRD", "40 h", "75 000 F"),
        ("Topographie de chantier", "30 h", "90 000 F"),
    ]),
    ("Électricité et plomberie", [
        ("Électricité du bâtiment", "40 h", "60 000 F"),
        ("Plomberie sanitaire", "30 h", "50 000 F"),
    ]),
    ("Cours en ligne BFEM et Bac S", [
        ("Maths, physique-chimie et SVT – BFEM", "en ligne, le soir et le week-end", "prix sur demande"),
        ("Maths, physique-chimie et SVT – Bac S", "en ligne, le soir et le week-end", "prix sur demande"),
    ]),
]


def academy_page():
    title = "XAMXAM Academy – apprends un métier en formation courte, avec attestation"
    desc = ("Pré-inscriptions ouvertes : informatique, bureautique, comptabilité, AutoCAD, topographie, "
            "électricité et plomberie. Pas besoin de diplôme : on apprend en pratiquant, attestation à la fin.")
    css = """<style>
.ac-hero{background:#13124A;color:#fff;padding:40px 0 32px}
.ac-hero h1{font-family:Montserrat,sans-serif;font-size:clamp(32px,8vw,56px);margin:0}
.ac-hero h1 span{color:#B6E21E}
.ac-hero p{max-width:720px}
.ac-tag{display:inline-block;background:#B6E21E;color:#13124A;font-weight:700;border-radius:999px;padding:6px 14px;margin:10px 0 4px}
.ac-pole{margin:22px 0 6px;color:#13124A}
.ac-list{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:12px}
.ac-f{background:#F4F5FB;border-left:6px solid #13124A;border-radius:12px;padding:14px 16px}
.ac-f h3{margin:0 0 4px;font-size:1.02em;color:#13124A}
.ac-f p{margin:0;color:#4a4f6a}.ac-f strong{color:#1E7B3A}
.ac-form{background:#fff;border:2px solid #13124A;border-radius:16px;padding:20px;margin:28px 0;display:grid;gap:14px;max-width:640px}
.ac-form label{display:grid;gap:6px;font-weight:600;color:#13124A}
.ac-form input,.ac-form select{font:inherit;padding:11px 12px;border:1.5px solid #b9bdd6;border-radius:10px;width:100%;box-sizing:border-box;background:#fff}
.ac-form fieldset{border:0;padding:0;margin:0;display:grid;gap:8px}
.ac-form legend{font-weight:600;color:#13124A;margin-bottom:6px}
.ac-chk{display:flex;flex-wrap:wrap;gap:8px}
.ac-form .ac-chk label{display:flex;flex-direction:row;align-items:center;gap:6px;font-weight:500;background:#F4F5FB;border-radius:999px;padding:7px 12px}
.ac-form .ac-chk input{width:auto;margin:0;padding:0}
#inscription{margin-top:30px}
.ac-form button{font:inherit;font-weight:700;background:#25D366;color:#06301a;border:0;border-radius:12px;padding:14px;cursor:pointer;font-size:1.05em}
.ac-err{color:#b3261e;font-weight:600;min-height:1.2em;margin:0}
.ac-note{font-size:.9em;color:#5d6278}
.ac-cta{display:inline-block;background:#25D366;color:#06301a;font-weight:700;border-radius:12px;padding:13px 18px;text-decoration:none;margin:8px 8px 0 0}
.ac-cta.alt{background:transparent;color:#fff;border:2px solid #B6E21E}
.ac-steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:12px;counter-reset:st;padding:0;list-style:none}
.ac-steps li{background:#13124A;color:#fff;border-radius:14px;padding:16px 16px 16px 62px;position:relative;counter-increment:st}
.ac-steps li:before{content:counter(st);position:absolute;left:16px;top:14px;width:32px;height:32px;border-radius:50%;background:#B6E21E;color:#13124A;font-weight:800;display:grid;place-items:center}
.ac-steps b{display:block;color:#B6E21E}
.ac-faq details{background:#F4F5FB;border-radius:12px;padding:12px 16px;margin:8px 0}
.ac-faq summary{font-weight:700;color:#13124A;cursor:pointer}
.ac-faq p{margin:8px 0 0;color:#4a4f6a}
.ac-prof{background:#F4F5FB;border:2px dashed #13124A;border-radius:16px;padding:20px;margin:30px 0}
.ac-prof a{color:#13124A;font-weight:700}
</style>"""
    blocks = ""
    opts_html = ""
    for pole, items in ACADEMY_FORMATIONS:
        cards = "".join(f'<article class="ac-f"><h3>{e(n)}</h3><p>{e(d)} · <strong>{e(p)}</strong></p></article>'
                        for n, d, p in items)
        blocks += f'<h3 class="ac-pole">{e(pole)}</h3><div class="ac-list">{cards}</div>'
        opts_html += f'<optgroup label="{e(pole)}">' + "".join(
            f'<option value="{e(n)}">{e(n)} ({e(p)})</option>' for n, d, p in items) + "</optgroup>"
    js = """<script>
document.getElementById('ac-form').addEventListener('submit',function(ev){
  ev.preventDefault();
  var f=ev.target, err=document.getElementById('ac-err');
  var nom=f.nom.value.trim(), tel=f.tel.value.trim(), form=f.formation.value;
  if(!nom||!tel||!form){err.textContent='Merci de remplir le nom, le téléphone et la formation.';return;}
  err.textContent='';
  var cr=[].slice.call(f.querySelectorAll('input[name=creneau]:checked')).map(function(c){return c.value}).join(', ')||'à préciser';
  var msg='Bonjour XAMXAM Academy, je veux me pré-inscrire.\\n'
   +'Nom : '+nom+'\\nTéléphone : '+tel+'\\nFormation : '+form
   +'\\nPour : '+f.pour.value+'\\nCréneaux : '+cr
   +(f.quartier.value.trim()?'\\nQuartier : '+f.quartier.value.trim():'');
  window.location.href='https://wa.me/221768888000?text='+encodeURIComponent(msg);
});
</script>"""
    return head(title, desc, "/academy.html", css) + f"""<header class="ac-hero">
  <div class="wrap">
    <p class="crumb"><a href="{SITE_URL}/xamtabax.html" style="color:#d6d8f0">← XAMTABAX</a></p>
    <h1>XAMXAM <span>Academy</span></h1>
    <span class="ac-tag">Pas de diplôme ? Pas de problème.</span>
    <p>Des formations courtes et pratiques, de jour, le soir et le week-end, avec des formateurs de terrain. Même si tu n'as jamais été à l'école, tu apprends en pratiquant et tu repars avec une attestation de formation à montrer à tes clients ou à un patron.</p>
    <p><strong>Les pré-inscriptions sont ouvertes, sans paiement.</strong> Inscris-toi pour réserver ta place : on te rappelle dès que la date de ta session est fixée.</p>
    <p><strong>Nouveau :</strong> cours en ligne pour le BFEM et le Bac S (maths, physique-chimie, SVT), le soir et le week-end.</p>
    <a class="ac-cta" href="#inscription">✍️ Me pré-inscrire</a><a class="ac-cta alt" href="https://wa.me/221768888000?text={quote('FORMATION – je veux des informations sur XAMXAM Academy')}">💬 Poser une question</a>
  </div>
</header>
<main class="wrap">
  <h2>Comment ça marche</h2>
  <ol class="ac-steps">
    <li><b>Tu te pré-inscris</b>Avec le formulaire plus bas ou sur WhatsApp (écris FORMATION). C'est gratuit.</li>
    <li><b>On te rappelle</b>Dès que ton groupe est complet, on te donne la date, l'horaire et le lieu (ou le lien du cours en ligne).</li>
    <li><b>Tu apprends en pratiquant</b>Petits groupes, exercices concrets, un formateur qui connaît le terrain.</li>
    <li><b>Tu reçois ton attestation</b>À la fin de la formation, à montrer à un patron ou à tes clients.</li>
  </ol>
  <h2>Les formations</h2>
  <p class="ac-note">Prix de lancement, attestation comprise. Groupes de 8 à 12 personnes.</p>
  {blocks}
  <h2 id="inscription">Pré-inscription</h2>
  <form id="ac-form" class="ac-form" novalidate>
    <label>Nom et prénom<input name="nom" autocomplete="name" required></label>
    <label>Téléphone (WhatsApp)<input name="tel" type="tel" inputmode="tel" autocomplete="tel" placeholder="77 000 00 00" required></label>
    <label>Formation<select name="formation" required><option value="">Choisir une formation</option>{opts_html}</select></label>
    <label>C'est pour<select name="pour"><option>moi</option><option>mon enfant</option><option>un employé</option></select></label>
    <fieldset><legend>Quand es-tu disponible ?</legend><div class="ac-chk">
      <label><input type="checkbox" name="creneau" value="en journée"> En journée</label>
      <label><input type="checkbox" name="creneau" value="le soir"> Le soir</label>
      <label><input type="checkbox" name="creneau" value="le week-end"> Le week-end</label>
      <label><input type="checkbox" name="creneau" value="le mercredi après-midi"> Le mercredi après-midi</label>
    </div></fieldset>
    <label>Quartier (facultatif)<input name="quartier" placeholder="Ton quartier"></label>
    <p id="ac-err" class="ac-err" role="alert"></p>
    <button type="submit">💬 Envoyer ma pré-inscription sur WhatsApp</button>
    <p class="ac-note">Le bouton ouvre WhatsApp avec ton message déjà écrit : il ne part que quand tu appuies sur Envoyer. Le site ne garde aucune donnée.</p>
  </form>
  <h2>Questions fréquentes</h2>
  <div class="ac-faq">
    <details><summary>Faut-il un diplôme pour s'inscrire ?</summary><p>Non. Les formations sont faites pour apprendre en pratiquant, même sans diplôme. Il faut seulement l'envie d'apprendre et être présent aux séances.</p></details>
    <details><summary>Est-ce que je reçois une attestation ?</summary><p>Oui. Une attestation de formation XAMXAM Academy est remise à la fin, si tu as suivi les séances et fait les exercices.</p></details>
    <details><summary>Quand est-ce que je paie ?</summary><p>Rien à payer pour la pré-inscription. Le paiement se fait au démarrage de ta session, par Wave au 76 888 80 00.</p></details>
    <details><summary>Comment se passent les cours en ligne ?</summary><p>Sur Google Meet, avec un téléphone ou un ordinateur et une connexion Internet. Tu reçois le lien avant chaque séance.</p></details>
    <details><summary>Où ont lieu les cours sur place ?</summary><p>Le lieu exact t'est communiqué quand ton inscription est confirmée.</p></details>
  </div>
  <div class="ac-prof">
    <h2 style="margin-top:0">Tu veux devenir formateur ou professeur ?</h2>
    <p>On cherche des formateurs de terrain et des professeurs (maths, physique-chimie, SVT) pour les cours du soir et du week-end, en ligne ou sur place.</p>
    <p><a href="https://wa.me/221768888000?text={quote('Bonjour, je veux devenir formateur / professeur à XAMXAM Academy. Ma matière : ')}">💬 Envoie ta candidature sur WhatsApp</a> avec ton CV et ton diplôme.</p>
  </div>
</main>
<footer><div class="wrap"><p>XAMXAM Academy · WhatsApp 76 888 80 00 (écris FORMATION) · kaayxoolli@gmail.com</p></div></footer>
{js}
</body>
</html>
"""


def kaayfaye_page():
    title = "Kaay FAYE – vos loyers payés par Wave ou Orange Money, sans vous déplacer"
    desc = ("Bailleurs : vos locataires paient le loyer par Wave ou Orange Money directement sur votre compte. "
            "Rappels, quittances, relances et point du mois. Gratuit 2 mois pour les 10 premiers bailleurs.")
    css = """<style>
.kf-hero{background:#13124A;color:#fff;padding:40px 0 32px}
.kf-hero h1{font-family:Montserrat,sans-serif;font-size:clamp(34px,9vw,60px);margin:0}
.kf-hero h1 span{color:#B6E21E}
.kf-hero p{max-width:720px}
.kf-tag{display:inline-block;background:#B6E21E;color:#13124A;font-weight:700;border-radius:999px;padding:6px 14px;margin:10px 0 4px}
.kf-cta{display:inline-block;background:#25D366;color:#06301a;font-weight:700;border-radius:12px;padding:13px 18px;text-decoration:none;margin:8px 8px 0 0}
.kf-cta.alt{background:transparent;color:#fff;border:2px solid #B6E21E}
.kf-steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:12px;counter-reset:st;padding:0;list-style:none}
.kf-steps li{background:#13124A;color:#fff;border-radius:14px;padding:16px 16px 16px 62px;position:relative;counter-increment:st}
.kf-steps li:before{content:counter(st);position:absolute;left:16px;top:14px;width:32px;height:32px;border-radius:50%;background:#B6E21E;color:#13124A;font-weight:800;display:grid;place-items:center}
.kf-steps b{display:block;color:#B6E21E}
.kf-two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:14px}
.kf-box{background:#F4F5FB;border-left:6px solid #13124A;border-radius:12px;padding:14px 18px}
.kf-box h3{margin:0 0 6px;color:#13124A}.kf-box ul{margin:0;padding-left:20px;color:#4a4f6a}
.kf-offer{background:#fff;border:2px solid #1E7B3A;border-radius:16px;padding:18px 20px;margin:24px 0}
.kf-offer strong{color:#1E7B3A}
.kf-form{background:#fff;border:2px solid #13124A;border-radius:16px;padding:20px;margin:20px 0 28px;display:grid;gap:14px;max-width:640px}
.kf-form label{display:grid;gap:6px;font-weight:600;color:#13124A}
.kf-form input,.kf-form select{font:inherit;padding:11px 12px;border:1.5px solid #b9bdd6;border-radius:10px;width:100%;box-sizing:border-box;background:#fff}
.kf-form button{font:inherit;font-weight:700;background:#25D366;color:#06301a;border:0;border-radius:12px;padding:14px;cursor:pointer;font-size:1.05em}
.kf-err{color:#b3261e;font-weight:600;min-height:1.2em;margin:0}
.kf-note{font-size:.9em;color:#5d6278}
.kf-faq details{background:#F4F5FB;border-radius:12px;padding:12px 16px;margin:8px 0}
.kf-faq summary{font-weight:700;color:#13124A;cursor:pointer}
.kf-faq p{margin:8px 0 0;color:#4a4f6a}
</style>"""
    js = """<script>
document.getElementById('kf-form').addEventListener('submit',function(ev){
  ev.preventDefault();
  var f=ev.target, err=document.getElementById('kf-err');
  var nom=f.nom.value.trim(), tel=f.tel.value.trim(), nb=f.nb.value;
  if(!nom||!tel||!nb){err.textContent='Merci de remplir le nom, le téléphone et le nombre de logements.';return;}
  err.textContent='';
  var msg='LOYER – Bonjour Kaay FAYE, je suis bailleur et je veux essayer le service.\\n'
   +'Nom : '+nom+'\\nTéléphone : '+tel+'\\nNombre de logements : '+nb
   +(f.ville.value.trim()?'\\nQuartier / ville des logements : '+f.ville.value.trim():'')
   +'\\nJe vis : '+f.vis.value;
  window.location.href='https://wa.me/221768888000?text='+encodeURIComponent(msg);
});
</script>"""
    return head(title, desc, "/kaay-faye.html", css) + f"""<header class="kf-hero">
  <div class="wrap">
    <p class="crumb"><a href="{SITE_URL}/xamtabax.html" style="color:#d6d8f0">← XAMTABAX</a></p>
    <h1>Kaay <span>FAYE</span></h1>
    <span class="kf-tag">Bailleurs : ne courez plus après le loyer.</span>
    <p>Vos locataires paient le loyer par <strong>Wave ou Orange Money, directement sur votre compte</strong>. On leur envoie un rappel avant la date, une quittance après le paiement, et on relance poliment en cas de retard. Vous recevez chaque mois un point clair, où que vous soyez, même à l'étranger.</p>
    <p><strong>Gratuit pendant 2 mois pour les 10 premiers bailleurs.</strong></p>
    <a class="kf-cta" href="#essai">🏠 Je veux essayer</a><a class="kf-cta alt" href="https://wa.me/221768888000?text={quote('LOYER – je veux des informations sur Kaay FAYE')}">💬 Poser une question</a>
  </div>
</header>
<main class="wrap">
  <h2>Comment ça marche</h2>
  <ol class="kf-steps">
    <li><b>Vous vous inscrivez</b>Vos logements, vos locataires, le loyer et la date, et votre numéro Wave ou Orange Money.</li>
    <li><b>Le locataire est rappelé</b>3 jours avant la date, il reçoit un message WhatsApp avec le montant et le numéro où payer.</li>
    <li><b>Il paie sans se déplacer</b>Par Wave ou Orange Money, directement à vous. L'argent ne passe pas par nous.</li>
    <li><b>Quittance et point du mois</b>Le locataire reçoit sa quittance, vous recevez le point : qui a payé, qui est en retard.</li>
  </ol>
  <h2>Ce que chacun y gagne</h2>
  <div class="kf-two">
    <div class="kf-box"><h3>Pour le bailleur</h3><ul>
      <li>Plus besoin d'appeler ou de passer chercher le loyer</li>
      <li>Moins de retards grâce aux rappels et aux relances</li>
      <li>Un point clair chaque mois, même depuis l'étranger</li>
      <li>Les réparations suivies par une entreprise du bâtiment, SECOTRAMI, sur devis</li>
    </ul></div>
    <div class="kf-box"><h3>Pour le locataire</h3><ul>
      <li>Il paie depuis son téléphone, sans se déplacer</li>
      <li>Aucune application à installer : tout se passe sur WhatsApp</li>
      <li>Une quittance pour chaque mois payé</li>
      <li>Un contact pour signaler une panne dans le logement</li>
    </ul></div>
  </div>
  <div class="kf-offer">
    <h2 style="margin-top:0">L'offre de lancement</h2>
    <p><strong>2 mois gratuits</strong> pour les 10 premiers bailleurs, sans engagement. Ensuite, un petit pourcentage du loyer, moins cher qu'une agence. Les travaux et réparations sont facturés à part, seulement si vous acceptez le devis.</p>
  </div>
  <h2 id="essai">Je veux essayer</h2>
  <form id="kf-form" class="kf-form" novalidate>
    <label>Nom et prénom<input name="nom" autocomplete="name" required></label>
    <label>Téléphone (WhatsApp)<input name="tel" type="tel" inputmode="tel" autocomplete="tel" placeholder="77 000 00 00 ou +33…" required></label>
    <label>Nombre de logements en location<select name="nb" required><option value="">Choisir</option><option>1</option><option>2 à 5</option><option>6 à 10</option><option>Plus de 10</option></select></label>
    <label>Quartier ou ville des logements (facultatif)<input name="ville" placeholder="Ex. : Keur Massar, Thiès…"></label>
    <label>Je vis<select name="vis"><option>au Sénégal</option><option>à l'étranger</option></select></label>
    <p id="kf-err" class="kf-err" role="alert"></p>
    <button type="submit">💬 Envoyer ma demande sur WhatsApp</button>
    <p class="kf-note">Le bouton ouvre WhatsApp avec votre message déjà écrit : il ne part que quand vous appuyez sur Envoyer. Le site ne garde aucune donnée.</p>
  </form>
  <h2>Questions fréquentes</h2>
  <div class="kf-faq">
    <details><summary>Est-ce que l'argent passe par vous ?</summary><p>Non. Le locataire paie directement sur votre compte Wave ou Orange Money. Nous ne touchons jamais l'argent des loyers.</p></details>
    <details><summary>Mon locataire doit-il installer une application ?</summary><p>Non. Il reçoit les rappels et sa quittance sur WhatsApp, et il paie avec Wave ou Orange Money, qu'il a déjà.</p></details>
    <details><summary>Et si un locataire ne paie pas ?</summary><p>On le relance poliment à J+3 puis à J+7, et on vous tient informé. Un litige ou une expulsion reste votre affaire : on vous oriente alors vers un huissier ou un avocat.</p></details>
    <details><summary>Je vis à l'étranger, est-ce pour moi ?</summary><p>Oui, c'est même fait pour ça : vous suivez vos loyers et l'état de vos logements à distance, avec un point chaque mois.</p></details>
    <details><summary>Qui fait les réparations ?</summary><p>Si un locataire signale une panne, SECOTRAMI, notre entreprise de travaux, vous envoie un devis. Les travaux ne sont faits que si vous l'acceptez.</p></details>
  </div>
</main>
<footer><div class="wrap"><p>Kaay FAYE · WhatsApp 76 888 80 00 (écris LOYER) · kaayxoolli@gmail.com</p></div></footer>
{js}
</body>
</html>
"""


GUIDE_CSS = """<style>
.gd-hero{background:#13124A;color:#fff;padding:30px 0 26px}
.gd-hero h1{font-family:Montserrat,sans-serif;font-size:clamp(26px,6.5vw,42px);line-height:1.2;margin:6px 0 10px}
.gd-ans{background:#B6E21E;color:#13124A;border-radius:14px;padding:14px 18px;font-weight:700;font-size:1.08em;max-width:720px}
.gd main{max-width:760px}
.gd-steps{counter-reset:s;list-style:none;padding:0}
.gd-steps li{background:#F4F5FB;border-radius:12px;padding:12px 16px 12px 54px;margin:10px 0;position:relative;counter-increment:s}
.gd-steps li:before{content:counter(s);position:absolute;left:14px;top:11px;width:28px;height:28px;border-radius:50%;background:#13124A;color:#B6E21E;font-weight:800;display:grid;place-items:center}
.gd-warn{border-left:6px solid #f59e0b;background:#FFF7E6;border-radius:10px;padding:12px 16px;margin:18px 0}
.gd-cta{display:block;text-align:center;background:#25D366;color:#06301a;font-weight:800;border-radius:14px;padding:16px;text-decoration:none;margin:22px 0;font-size:1.05em}
.gd-more a{display:block;padding:10px 0;border-bottom:1px solid #e3e5f0;color:#13124A;font-weight:600;text-decoration:none}
.gd-list a{display:block;background:#F4F5FB;border-radius:14px;padding:16px 18px;margin:10px 0;color:#13124A;text-decoration:none}
.gd-list a b{display:block;font-size:1.05em}.gd-list a span{color:#4a4f6a;font-size:.92em}
</style>"""

GUIDES = [
 {"slug": "sacs-ciment-dalle-4x4", "q": "Combien de sacs de ciment pour une dalle de 4 × 4 m ?",
  "a": "Environ 17 sacs de 50 kg pour une dalle de 4 × 4 m et 15 cm d'épaisseur, 18 avec les pertes.",
  "intro": "Le calcul se fait en trois étapes : le volume de béton, le dosage, puis le nombre de sacs.",
  "steps": ["Volume : 4 × 4 × 0,15 = 2,4 m³ de béton.",
            "Ciment : au dosage de 350 kg/m³, 2,4 × 350 = 840 kg.",
            "Sacs : 840 ÷ 50 = 16,8, donc 17 sacs, et 18 en comptant les pertes.",
            "Avec ça : environ 1 m³ de sable et 2 m³ de gravier."],
  "warn": "Calcul indicatif, hors ferraillage. L'épaisseur et le dosage dépendent de ton plan et de l'usage de la dalle."},
 {"slug": "fer-poteau-r1", "q": "Combien de fer pour un poteau de R+1 ?",
  "a": "Environ 16,5 kg de fer pour un poteau courant de 20 × 20 cm et 3 m de haut.",
  "intro": "Le ferraillage courant d'un poteau de R+1 : 4 fers de 12 et des cadres de 6 tous les 15 cm.",
  "steps": ["Fers de 12 : 4 barres de 3,60 m (avec le recouvrement) = 14,4 m × 0,888 kg/m ≈ 13 kg.",
            "Cadres de 6 : 21 cadres de 0,70 m = 14,7 m × 0,222 kg/m ≈ 3,5 kg.",
            "Total : environ 16,5 kg par poteau, hors pertes."],
  "warn": "Ce sont des valeurs courantes. La section et le fer exacts dépendent du sol, des charges et du plan : ils doivent être confirmés par une étude."},
 {"slug": "briques-par-m2", "q": "Combien de briques de 15 pour 1 m² de mur ?",
  "a": "12,5 briques de 40 × 20 cm par mètre carré de mur, soit environ 587 briques pour une chambre de 4 × 4 m.",
  "intro": "Une brique de 40 × 20 cm couvre 0,08 m² de mur, joints compris.",
  "steps": ["1 m² ÷ 0,08 m² = 12,5 briques par mètre carré.",
            "Chambre de 4 × 4 m sur 3 m de haut : 16 m × 3 m = 48 m² de murs.",
            "On retire la porte et la fenêtre (environ 3,3 m²) : il reste environ 44,7 m².",
            "44,7 × 12,5 ≈ 559 briques, et environ 587 avec 5 % de casse."],
  "warn": "Compte toujours 5 % de casse. Pour une maison entière, fais le calcul mur par mur."},
 {"slug": "briques-cloture-20m", "q": "Combien de briques pour un mur de clôture de 20 m ?",
  "a": "Environ 525 briques de 15 pour une clôture de 20 m de long sur 2 m de haut, casse comprise.",
  "intro": "On calcule la surface du mur, puis on multiplie par 12,5 briques par mètre carré.",
  "steps": ["Surface : 20 × 2 = 40 m².",
            "Briques : 40 × 12,5 = 500 briques.",
            "Avec 5 % de casse : 525 briques."],
  "warn": "Sans les poteaux, les chaînages ni la fondation de la clôture, qui se calculent à part."},
 {"slug": "fissure-mur-dangereuse", "q": "Fissure dans un mur : quand est-ce dangereux ?",
  "a": "Les fissures fines dans l'enduit sont souvent sans gravité. Une fissure en escalier, en diagonale depuis un coin d'ouverture, sur un poteau ou qui s'élargit doit être vue par un ingénieur.",
  "intro": "Voici les 4 cas à reconnaître.",
  "steps": ["Fissures fines en toile d'araignée dans l'enduit : souvent dues au séchage, pas grave.",
            "Fissure en escalier dans les briques : elle peut venir des fondations. Danger.",
            "Fissure en diagonale qui part du coin d'une porte ou d'une fenêtre : danger.",
            "Fissure sur un poteau, une poutre, ou qui s'élargit avec le temps : urgent, il faut un ingénieur."],
  "warn": "Pour suivre une fissure, note sa largeur et prends une photo datée chaque semaine. Si elle grandit, n'attends pas."},
 {"slug": "ajouter-un-etage", "q": "Peut-on ajouter un étage sur une maison existante ?",
  "a": "Oui, mais seulement si les fondations et les poteaux ont été calculés pour supporter cet étage. Sans étude, c'est dangereux.",
  "intro": "Les fondations et les poteaux sont dimensionnés pour un nombre précis d'étages. En ajouter sans vérifier, c'est leur faire porter plus que prévu.",
  "steps": ["Retrouver les plans d'origine : pour combien d'étages la maison a-t-elle été prévue ?",
            "Vérifier la taille des fondations et des poteaux, et le fer qu'ils contiennent.",
            "Contrôler les fissures existantes.",
            "Faire valider le projet par un ingénieur avant de commencer."],
  "warn": "Si personne ne peut dire pour combien d'étages la maison a été calculée, on ne monte pas."},
]


def guide_page(g, others):
    path = f"/guides/{g['slug']}.html"
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": g["q"], "acceptedAnswer": {"@type": "Answer", "text": g["a"] + " " + " ".join(g["steps"])}}]}
    extra = GUIDE_CSS + f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n'
    steps = "".join(f"<li>{e(s)}</li>" for s in g["steps"])
    more = "".join(f'<a href="{SITE_URL}/guides/{o["slug"]}.html">{e(o["q"])} →</a>' for o in others)
    wa = "https://wa.me/221768888000?text=" + quote("DEVIS – Bonjour XAMTABAX, j'ai lu le guide « " + g["q"] + " » et je veux faire vérifier mon devis.")
    return head(g["q"] + " | XAMTABAX", g["a"], path, extra) + f"""<div class="gd">
<header class="gd-hero"><div class="wrap">
  <p class="crumb"><a href="{SITE_URL}/guides.html" style="color:#d6d8f0">← Guides de construction</a></p>
  <h1>{e(g['q'])}</h1>
  <div class="gd-ans">{e(g['a'])}</div>
</div></header>
<main class="wrap">
  <h2>Le calcul, étape par étape</h2>
  <p>{e(g['intro'])}</p>
  <ol class="gd-steps">{steps}</ol>
  <div class="gd-warn">⚠️ {e(g['warn'])}</div>
  <a class="gd-cta" href="{wa}" rel="noopener">📲 Fais vérifier ton devis par un ingénieur : écris DEVIS au 76 888 80 00</a>
  <p>Tu peux aussi faire tes propres calculs avec le <a href="{SITE_URL}/xamtabax.html">calculateur de matériaux gratuit</a>.</p>
  <h2>Autres questions</h2>
  <div class="gd-more">{more}</div>
</main></div>
""" + FOOTER


def guides_index():
    items = "".join(f'<a href="{SITE_URL}/guides/{g["slug"]}.html"><b>{e(g["q"])}</b><span>{e(g["a"])}</span></a>' for g in GUIDES)
    return head("Guides de construction au Sénégal : calculs et conseils | XAMTABAX",
                "Réponses simples d'un ingénieur génie civil : ciment, fer, briques, fissures, ajouter un étage. Calculs étape par étape.",
                "/guides.html", GUIDE_CSS) + f"""<div class="gd">
<header class="gd-hero"><div class="wrap">
  <h1>Guides de construction</h1>
  <div class="gd-ans">Les réponses d'un ingénieur aux questions que tout le monde se pose sur son chantier.</div>
</div></header>
<main class="wrap"><div class="gd-list">{items}</div>
<a class="gd-cta" href="https://wa.me/221768888000?text={quote('DEVIS – Bonjour XAMTABAX, je veux faire vérifier mon devis.')}" rel="noopener">📲 Un devis à vérifier ? Écris DEVIS au 76 888 80 00</a>
</main></div>
""" + FOOTER


PUB_CSS = """<style>
.pb-hero{background:#13124A;color:#fff;padding:30px 0 24px}
.pb-hero h1{font-family:Montserrat,sans-serif;font-size:clamp(28px,7vw,46px);margin:4px 0 10px}
.pb-hero h1 span{color:#B6E21E}
.pb-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:14px;margin:10px 0 26px}
.pb-ad{background:#fff;border:2px solid #e3e5f0;border-radius:16px;padding:16px;display:flex;flex-direction:column;gap:6px;color:#13124A;text-decoration:none}
.pb-ad .tag{align-self:flex-start;background:#B6E21E;color:#13124A;font-weight:800;font-size:.75em;border-radius:999px;padding:3px 10px}
.pb-ad b{font-size:1.08em}.pb-ad p{margin:0;color:#4a4f6a;flex:1}.pb-ad .go{font-weight:800;color:#1E7B3A}
.pb-why{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:10px;padding:0;list-style:none}
.pb-why li{background:#F4F5FB;border-radius:12px;padding:12px 14px}
.pb-form{background:#fff;border:2px solid #13124A;border-radius:16px;padding:20px;display:grid;gap:14px;max-width:640px;margin:16px 0 28px}
.pb-form label{display:grid;gap:6px;font-weight:600;color:#13124A}
.pb-form input,.pb-form select,.pb-form textarea{font:inherit;padding:11px 12px;border:1.5px solid #b9bdd6;border-radius:10px;width:100%;box-sizing:border-box;background:#fff}
.pb-form button{font:inherit;font-weight:800;background:#25D366;color:#06301a;border:0;border-radius:12px;padding:14px;cursor:pointer}
.pb-note{font-size:.9em;color:#5d6278}
</style>"""

PUB_ADS = [
 ("XAMTABAX", "Fais vérifier ton devis de construction", "Un ingénieur génie civil contrôle les quantités et les prix de ton devis : 3 000 F.", "/xamtabax.html"),
 ("XAMTABAX", "Guide « Liste des matériaux » à 2 000 F", "Tout ce qu'il faut acheter pour construire, étape par étape.", "https://srzdsqyr.mychariow.online/prd_ui459won"),
 ("XAMXAM ACADEMY", "Apprends un métier avec attestation", "Formations courtes, même sans diplôme, et cours BFEM / Bac S.", "/academy.html"),
 ("KAAY FAYE", "Bailleurs : encaissez vos loyers sans courir", "Paiement Wave ou Orange Money, rappels et quittances. 2 mois gratuits.", "/kaay-faye.html"),
 ("SECOTRAMI", "Travaux, aménagement et équipement", "Entreprise de travaux multiservices : bâtiment, réparations, équipements.", "/xamtabax.html"),
]


def pub_page():
    title = "Annonces et publicité au Sénégal | Kaay Xool"
    desc = ("Les annonces de Kaay Xool et de ses partenaires. Entreprises, boutiques, artisans : faites connaître "
            "votre activité auprès de notre public au Sénégal et dans la diaspora.")
    ads = ""
    for tag, t, d, href in PUB_ADS:
        url = href if href.startswith("http") else SITE_URL + href
        ads += f'<a class="pb-ad" href="{url}"><span class="tag">{e(tag)}</span><b>{e(t)}</b><p>{e(d)}</p><span class="go">Voir →</span></a>'
    js = """<script>
document.getElementById('pb-form').addEventListener('submit',function(ev){ev.preventDefault();
var f=ev.target,err=document.getElementById('pb-err');
var n=f.nom.value.trim(),a=f.act.value.trim(),t=f.tel.value.trim();
if(!n||!a||!t){err.textContent='Merci de remplir le nom, l\\'activité et le téléphone.';return;}
err.textContent='';
var m='PUB – Bonjour Kaay Xool, je veux faire une annonce sur le site.\\nNom / entreprise : '+n+'\\nActivité : '+a+'\\nTéléphone : '+t+'\\nType : '+f.type.value+(f.msg.value.trim()?'\\nMessage : '+f.msg.value.trim():'');
window.location.href='https://wa.me/221768888000?text='+encodeURIComponent(m);});
</script>"""
    return head(title, desc, "/annonces.html", PUB_CSS) + f"""<header class="pb-hero"><div class="wrap">
  <h1>Annonces &amp; <span>publicité</span></h1>
  <p>Les bons plans de Kaay Xool et de ses partenaires. Tu as une entreprise, une boutique ou un savoir-faire ? Fais-toi connaître ici.</p>
  <a class="kf-cta" href="#publier" style="display:inline-block;background:#25D366;color:#06301a;font-weight:800;border-radius:12px;padding:12px 18px;text-decoration:none;margin:4px 8px 0 0">📢 Publier mon annonce</a><a href="https://wa.me/221768888000?text={quote('VIDEO – Bonjour Kaay Xool, je veux une vidéo publicitaire pour mon produit / mon entreprise.')}" rel="noopener" style="display:inline-block;border:2px solid #B6E21E;color:#fff;font-weight:800;border-radius:12px;padding:10px 16px;text-decoration:none;margin:4px 0 0">🎬 Commander une vidéo pub</a>
</div></header>
<main class="wrap">
  <h2>Les annonces du moment</h2>
  <div class="pb-grid">{ads}</div>
  <div style="background:#0f3d24;color:#fff;border-radius:18px;padding:20px 20px 18px;margin:6px 0 26px">
    <h2 style="color:#B6E21E;margin-top:0">🎬 Une vidéo pub pour ton produit</h2>
    <p style="margin:0 0 12px">Nous créons des vidéos verticales pour TikTok, WhatsApp et Facebook : ton produit au centre, ses avantages un par un, une voix off et un bouton pour commander. Idéal pour les boutiques, les marques et les vendeurs en ligne.</p>
    <a href="https://wa.me/221768888000?text={quote('VIDEO – Bonjour Kaay Xool, je veux une vidéo publicitaire comme celles que vous créez pour mon produit / mon entreprise.')}" rel="noopener" style="display:inline-block;background:#25D366;color:#06301a;font-weight:800;border-radius:12px;padding:13px 18px;text-decoration:none">🎬 Je veux une vidéo comme ça</a>
  </div>
  <h2>Pourquoi faire sa pub ici</h2>
  <ul class="pb-why">
    <li>👀 Un public qui construit, loue et achète au Sénégal</li>
    <li>✈️ La diaspora qui cherche des partenaires de confiance</li>
    <li>📱 Relais possible sur nos vidéos TikTok (plus de 4 000 abonnés)</li>
    <li>💬 Les clients te contactent directement sur WhatsApp</li>
  </ul>
  <h2 id="publier">Publier mon annonce</h2>
  <form id="pb-form" class="pb-form" novalidate>
    <label>Nom ou entreprise<input name="nom" required></label>
    <label>Activité<input name="act" placeholder="Ex. : quincaillerie, menuiserie, location de voiture…" required></label>
    <label>Téléphone (WhatsApp)<input name="tel" type="tel" inputmode="tel" required></label>
    <label>Type d'annonce<select name="type"><option>Annonce sur le site</option><option>Annonce + vidéo TikTok</option><option>Vidéo publicitaire pour mon produit</option><option>Je veux d'abord des informations</option></select></label>
    <label>Message (facultatif)<textarea name="msg" rows="3"></textarea></label>
    <p id="pb-err" class="kf-err" role="alert" style="color:#b3261e;font-weight:600;margin:0"></p>
    <button type="submit">💬 Envoyer sur WhatsApp</button>
    <p class="pb-note">Le bouton ouvre WhatsApp avec ton message déjà écrit. Le site ne garde aucune donnée. Nous te répondons avec les conditions et les prix.</p>
  </form>
</main>
{js}
""" + FOOTER


def main():
    rows = read_rows()
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "annonce").mkdir(parents=True)
    (OUT / "objets-perdus").mkdir()
    shutil.copytree(ROOT / "assets", OUT / "assets")
    (OUT / "index.html").write_text(index_page(), encoding="utf-8")
    (OUT / "objets-trouves.html").write_text(objets_page(rows), encoding="utf-8")
    (OUT / "decouvrir.html").write_text(decouvrir_page(), encoding="utf-8")
    (OUT / "xamtabax.html").write_text(xamtabax_page(), encoding="utf-8")
    (OUT / "academy.html").write_text(academy_page(), encoding="utf-8")
    (OUT / "kaay-faye.html").write_text(kaayfaye_page(), encoding="utf-8")
    (OUT / "annonces.html").write_text(pub_page(), encoding="utf-8")
    (OUT / "guides").mkdir(exist_ok=True)
    (OUT / "guides.html").write_text(guides_index(), encoding="utf-8")
    for g in GUIDES:
        (OUT / "guides" / f"{g['slug']}.html").write_text(guide_page(g, [o for o in GUIDES if o is not g][:4]), encoding="utf-8")
    (OUT / "xamtabax-afrique.html").write_text(xamtabax_afrique_page(), encoding="utf-8")
    for f in ("japp.html", "japp-hors-ligne.html", "japp-confidentialite.html", "bokkyoon.html", "bokkyoon-sw.js", "bokkyoon-hors-ligne.html", "bokkyoon-confidentialite.html"):
        shutil.copy(ROOT / "pages" / f, OUT / f)
    for a in rows:
        (OUT / "annonce" / f"{a['ref']}.html").write_text(annonce_page(a), encoding="utf-8")
    villes = [v for v in VILLES if v != "Autre"]
    for v in villes:
        (OUT / "objets-perdus" / f"{slug(v)}.html").write_text(city_page(v, rows), encoding="utf-8")
    (OUT / "404.html").write_text(head("Page introuvable | Kaay Xool", "Cette page n'existe pas.", "/404.html")
                                  + f'<main class="wrap"><h1>Page introuvable</h1><p><a href="{SITE_URL}/objets-trouves.html">Retour aux annonces</a></p></main>' + FOOTER,
                                  encoding="utf-8")
    today = date.today().isoformat()
    urls = [f"  <url><loc>{SITE_URL}/</loc><lastmod>{today}</lastmod></url>",
            f"  <url><loc>{SITE_URL}/objets-trouves.html</loc></url>",
            f"  <url><loc>{SITE_URL}/decouvrir.html</loc></url>",
            f"  <url><loc>{SITE_URL}/xamtabax.html</loc></url>",
            f"  <url><loc>{SITE_URL}/academy.html</loc></url>",
            f"  <url><loc>{SITE_URL}/kaay-faye.html</loc></url>",
            f"  <url><loc>{SITE_URL}/guides.html</loc></url>",
            f"  <url><loc>{SITE_URL}/annonces.html</loc></url>",
            f"  <url><loc>{SITE_URL}/xamtabax-afrique.html</loc></url>",
            f"  <url><loc>{SITE_URL}/bokkyoon.html</loc></url>",
            f"  <url><loc>{SITE_URL}/bokkyoon-confidentialite.html</loc></url>"] + [
        f"  <url><loc>{SITE_URL}/guides/{g['slug']}.html</loc></url>" for g in GUIDES] + [
        f"  <url><loc>{SITE_URL}/objets-perdus/{slug(v)}.html</loc></url>" for v in villes] + [
        f"  <url><loc>{SITE_URL}/annonce/{e(a['ref'])}.html</loc></url>" for a in rows]
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "\n".join(urls) + "\n</urlset>\n", encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("")
    if INDEXNOW_KEY:
        (OUT / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY, encoding="utf-8")
    print(f"{len(rows)} annonce(s) -> {OUT}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build the step-4 PDF report (energy-cost sensitivity, R2-8) from results/energy/metrics.json."""
import glob
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results" / "energy"
M = json.loads((RES / "metrics.json").read_text(encoding="utf-8"))
FIG = ROOT / "results" / "figures" / "etape4"
OUT = ROOT / "Rapport_Etape4_Energie.pdf"

pdfmetrics.registerFont(TTFont("Arial", "C:/Windows/Fonts/arial.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Bold", "C:/Windows/Fonts/arialbd.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Italic", "C:/Windows/Fonts/ariali.ttf"))
registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic", boldItalic="Arial-Bold")

ss = getSampleStyleSheet()
base = ParagraphStyle("b", parent=ss["Normal"], fontName="Arial", fontSize=10, leading=14,
                      alignment=TA_JUSTIFY, spaceAfter=6)
h1 = ParagraphStyle("h1", parent=base, fontName="Arial-Bold", fontSize=15, leading=19, spaceBefore=12,
                    spaceAfter=8, textColor=colors.HexColor("#1b3a6b"), alignment=0)
h2 = ParagraphStyle("h2", parent=h1, fontSize=12, leading=15, spaceBefore=10, spaceAfter=5)
title = ParagraphStyle("t", parent=h1, fontSize=17, leading=22, alignment=1, spaceAfter=4)
sub = ParagraphStyle("s", parent=base, alignment=1, textColor=colors.HexColor("#555555"))
bullet = ParagraphStyle("bu", parent=base, leftIndent=14, bulletIndent=4)
quote = ParagraphStyle("q", parent=base, leftIndent=12, rightIndent=12, fontName="Arial-Italic",
                       textColor=colors.HexColor("#333333"), backColor=colors.HexColor("#eef3fb"),
                       borderPadding=6, spaceBefore=4, spaceAfter=10)
eng = ParagraphStyle("e", parent=quote, fontName="Arial")
cell = ParagraphStyle("c", parent=base, fontSize=8.8, leading=11, alignment=0, spaceAfter=0)
cellb = ParagraphStyle("cb", parent=cell, fontName="Arial-Bold", fontSize=8, leading=10)


def P(t, s=base): return Paragraph(t, s)
def B(t): return Paragraph(t, bullet, bulletText="•")


def table(head, rows, widths, highlight=()):
    data = [[P(h, cellb) for h in head]] + [[P(str(c), cell) for c in r] for r in rows]
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dde6f4")),
          ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b8c2d0")),
          ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f9fc")]),
          ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    for r in highlight:
        st.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#e3f4ea")))
    t.setStyle(TableStyle(st))
    return t


def img(name, w=16):
    p = FIG / name
    iw, ih = ImageReader(str(p)).getSize()
    return Image(str(p), width=w * cm, height=w * cm * ih / iw)


def f(x, d=2):
    if x != x:
        return "—"
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def g(x):
    return f"{x:g}".replace(".", ",")


def ci(m, d=2):
    return f"{f(m['mean'], d)} [{f(m['lo'], d)} ; {f(m['hi'], d)}]"


def alive_at(cfg, cycle):
    """mean % alive at a given cycle, or None if every run had already stopped (below 40 %)."""
    vals = []
    for p in sorted(glob.glob(str(RES / cfg / "seed-*.csv"))):
        rows = [[float(v) for v in l.split(";")] for l in open(p, encoding="utf-8") if l.strip()]
        if cycle < len(rows):
            vals.append(100 * rows[cycle][2] / rows[cycle][4])
        else:
            return None
    return sum(vals) / len(vals)


def pct(v):
    return "&lt; 40 %" if v is None else f(v, 1) + " %"


GR, RA, ID = M["grid"], M["ratio"], M["idle"]
ALLC = GR + RA
n_cmp = sum(m["seeds"] for m in ALLC)
n_ok = sum(m["rank_ok"] for m in ALLC)
id_cmp = sum(m["seeds"] for m in ID[1:])
id_ok = sum(m["rank_ok"] for m in ID[1:])
r25 = [m["ratio25"]["mean"] for m in ALLC]
r23 = [m["ratio23"]["mean"] for m in ALLC]
basem = next(m for m in RA if abs(m["txrx"] - 5 / 3) < 1e-6)
t50 = lambda m, k: m["t50"][str(k)] if str(k) in m["t50"] else m["t50"][k]
mingap = min(m["min_gap"] for m in ALLC + ID[1:])

snap = []
for lab, cfg in [("0,1 / 0,1 (bas)", "grid-s0.1-r0.1"), ("0,5 / 0,3 (postulé)", "ratio-1.6667"),
                 ("1 / 1 (élevé)", "grid-s1-r1")]:
    snap.append([lab] + [pct(alive_at(f"{cfg}-f{fo}", 40)) for fo in (2, 3, 5)])

story = [Spacer(1, 1.2 * cm),
         P("Simulation PeerSim — Étape 4 : sensibilité aux coûts énergétiques", title),
         P("Réponse à la remarque R2-8 · 30 novembre 2026 · Responsable : Nemiri", sub),
         Spacer(1, 0.5 * cm)]

story += [P("1. Contexte", h1),
          P("Le relecteur 2 reproche que l'énergie soit supposée et non mesurée. La consigne retenue avec les "
            "co-auteurs est double : justifier et calibrer les coûts, et présenter les conclusions comme "
            "conditionnelles au modèle. La calibration attend les campagnes de mesure sur téléphone (le code "
            "d'instrumentation est prêt, aucune campagne n'a encore tourné). La seconde partie se traite "
            "entièrement par le calcul : c'est l'objet de cette étape."),
          P("Rappel du modèle (étape 1) : 1 000 nœuds, chacun relié à 5 voisins, batterie initiale de 100 %. À "
            "chaque cycle, chaque nœud vivant contacte φ voisins ; il paie le coût d'émission, le voisin contacté "
            "paie le coût de réception. Un nœud dont la batterie atteint 0 est mis hors ligne. La <b>demi-vie</b> "
            "est le premier cycle où moins de 50 % des nœuds sont vivants, la même définition qu'à l'étape 1.")]

story += [P("2. Ce qui a été fait", h1),
          B("<b>Grille complète</b> : coût d'émission × coût de réception, chacun parmi 0,1 ; 0,2 ; 0,5 ; 1 et 2 % par "
            "message, soit 25 couples × 3 fan-out."),
          B("<b>Balayage du rapport émission/réception</b> : coût total d'un échange fixé à 0,8 % (comme dans "
            "l'article), rapport de 0,1 à 10, 8 valeurs dont la valeur postulée 5/3."),
          B("<b>Coût fixe par cycle</b> (veille, OS, écran), indépendant du gossip : 0,4 ; 0,8 ; 1,6 et 4 % "
            "par cycle, soit 0,5 à 5 fois le coût d'un échange, avec les coûts postulés."),
          B("30 graines par configuration, soit 111 configurations et 3 330 simulations. Le classement est "
            "vérifié graine par graine : pour une même graine, le réseau est identique pour les trois fan-out."),
          B("Code : paramètre <font face='Courier'>costPerCycle</font> dans <font face='Courier'>BatteryProtocol</font> "
            "(0 par défaut, donc les résultats de l'étape 1 sont inchangés) et arrêt anticipé "
            "(<font face='Courier'>stopBelow</font>) dans <font face='Courier'>BatteryObserver</font>. Contrôle : avec "
            f"les coûts postulés, la demi-vie vaut {f(t50(basem, 2)['mean'], 1)} / {f(t50(basem, 3)['mean'], 1)} / "
            f"{f(t50(basem, 5)['mean'], 1)} cycles pour φ = 2 / 3 / 5, identique à l'étape 1 (73,5 / 49,3 / 29,6).")]

story += [P("3. Pourquoi le classement ne peut pas s'inverser", h1),
          P("À chaque cycle, un nœud émet φ messages et en reçoit en moyenne φ, puisque chaque message émis est "
            "reçu par quelqu'un. Sa dépense par cycle vaut donc en moyenne <b>φ × (c<sub>émission</sub> + "
            "c<sub>réception</sub>)</b>. Les deux coûts sont multipliés par φ : changer leurs valeurs ou leur rapport "
            "change la durée de vie de tous les fan-out dans la même proportion. La demi-vie est inversement "
            "proportionnelle à φ, d'où un rapport de 5/2 = 2,5 entre φ = 2 et φ = 5 et de 3/2 = 1,5 entre φ = 2 et "
            "φ = 3, quels que soient les coûts."),
          P("Avec un coût fixe b par cycle, la dépense devient b + φ·c et le rapport vaut (b/c + 5) / (b/c + 2). "
            "Il diminue quand b augmente, mais reste supérieur à 1 pour tout b : le classement est préservé, "
            "l'écart se resserre. Les simulations servent à vérifier que les effets non capturés par ce calcul "
            "ne changent rien : nombre de voisins entrants variable d'un nœud à l'autre, voisins morts qui ne "
            "coûtent plus rien, arrondis quand le coût par message est élevé.")]

story += [P("4. Résultats", h1), P("4.1 Grille complète des coûts", h2),
          P(f"Les 25 couples donnent tous le même classement, dans toutes les graines. Le rapport des demi-vies "
            f"φ = 2 / φ = 5 varie entre {f(min(m['ratio25']['mean'] for m in GR))} et "
            f"{f(max(m['ratio25']['mean'] for m in GR))}. Les petits écarts à 2,5 viennent des arrondis : avec "
            "2 % par message, la demi-vie de φ = 5 ne dure que 6 à 12 cycles. L'écart minimal entre deux fan-out, "
            f"sur toutes les graines et tous les coûts, est de {f(mingap, 0)} cycles."),
          img("energy_heatmap.png", 15),
          P("<i>Figure 1 : rapport des demi-vies φ = 2 / φ = 5 pour chaque couple de coûts (moyenne sur "
            "30 graines).</i>", sub)]

rows = []
for m in sorted(GR, key=lambda m: (m["send"], m["recv"])):
    if m["send"] in (0.1, 0.5, 2.0) and m["recv"] in (0.1, 0.5, 2.0):
        rows.append([f"{g(m['send'])} / {g(m['recv'])}", f(m["txrx"], 2)]
                    + [f(t50(m, k)["mean"], 1) for k in (2, 3, 5)]
                    + [ci(m["ratio25"]), f"{m['rank_ok']}/{m['seeds']}"])
story += [Spacer(1, 0.2 * cm),
          table(["Émission / réception (%)", "Rapport émis./ récep.", "Demi-vie φ = 2", "Demi-vie φ = 3",
                 "Demi-vie φ = 5", "Rapport φ2/φ5 [IC95]", "Ordre respecté"],
                rows, [2.9, 1.9, 1.7, 1.7, 1.7, 3.2, 2.1]),
          P("<i>Tableau 1 : extrait de la grille (9 couples sur 25, demi-vies en cycles).</i>", sub)]

story += [P("4.2 Rapport entre émission et réception", h2),
          P("Le professeur demandait à quel rapport émission/réception l'ordre changerait. À coût total fixé, le "
            f"rapport des demi-vies reste entre {f(min(m['ratio25']['mean'] for m in RA))} et "
            f"{f(max(m['ratio25']['mean'] for m in RA))} quand le rapport émission/réception passe de 0,1 à 10 "
            "(figure 2). Les 25 couples de la grille, qui couvrent 0,05 à 20, tombent sur la même ligne. "
            "<b>Il n'y a pas de bascule</b> : ce résultat ne dépend pas d'un domaine choisi, il découle de la "
            "structure du modèle."),
          img("energy_ratio.png", 16),
          P("<i>Figure 2 : rapport des demi-vies en fonction du rapport émission/réception. Points : grille ; "
            "ligne et bande : coût total fixé à 0,8 % (IC95) ; pointillés : valeurs théoriques 2,5 et 1,5.</i>", sub)]

rows = []
for m in ID:
    u = m["idle"] / 0.8
    rows.append([f(m["idle"], 1) + " %", f(u, 1)] + [f(t50(m, k)["mean"], 1) for k in (2, 3, 5)]
                + [ci(m["ratio25"]), f((u + 5) / (u + 2)), f"{m['rank_ok']}/{m['seeds']}"])
story += [KeepTogether([P("4.3 Coût fixe par cycle", h2),
          P("Un téléphone consomme aussi en dehors du gossip. Ce coût fixe pèse autant sur tous les fan-out et "
            "réduit donc l'écart relatif : avec un coût fixe égal à un échange, le rapport φ = 2 / φ = 5 passe de "
            f"2,5 à {f(ID[2]['ratio25']['mean'])} ; à 5 fois un échange, il tombe à {f(ID[-1]['ratio25']['mean'])}. "
            "Le classement reste respecté dans toutes les graines. Les simulations suivent le modèle analytique "
            "à 0,1 près.")]),
          KeepTogether([table(["Coût fixe par cycle", "Coût fixe / échange", "Demi-vie φ = 2", "Demi-vie φ = 3",
                 "Demi-vie φ = 5", "Rapport φ2/φ5 [IC95]", "Modèle", "Ordre respecté"],
                rows, [1.9, 1.8, 1.6, 1.6, 1.6, 2.9, 1.6, 2.0], highlight=(1,)),
          P("<i>Tableau 2 : coûts postulés (0,5 / 0,3) plus un coût fixe par cycle. Première ligne : sans coût "
            "fixe.</i>", sub)]),
          img("energy_idle.png", 15),
          P("<i>Figure 3 : rapport des demi-vies en fonction du coût fixe (IC95 plus petits que les points) ; "
            "pointillés : (b/c + 5) / (b/c + 2).</i>", sub)]

story += [KeepTogether([P("4.4 L'instantané au cycle 40 dépend des coûts", h2),
          P("L'article cite « 99,8 % de nœuds vivants avec φ = 2 contre 32,6 % avec φ = 5 », mesuré au cycle 40. "
            "Ce chiffre dépend entièrement des coûts : avec des coûts plus bas, tous les nœuds sont encore vivants "
            "au cycle 40, quel que soit le fan-out ; avec des coûts plus élevés, les trois fan-out sont déjà sous "
            "la moitié. Le rapport des "
            "demi-vies, lui, est stable. C'est lui qu'il faut citer."),
          table(["Coûts émission / réception (%)", "Vivants au cycle 40, φ = 2", "φ = 3", "φ = 5"], snap,
                [5.0, 4.0, 3.0, 3.0]),
          P("<i>Tableau 3 : nœuds vivants au cycle 40 (moyenne sur 30 graines). « &lt; 40 % » : les simulations "
            "s'arrêtent dès que moins de 40 % des nœuds sont vivants ; à l'étape 1, sans arrêt, φ = 5 donnait "
            "31,4 % avec les coûts postulés.</i>", sub)])]

story += [P("5. Constats", h1),
          B(f"<b>Le classement φ = 2 &gt; 3 &gt; 5 est robuste</b> : {n_ok}/{n_cmp} comparaisons sur toute la plage "
            f"0,1–2 % par message et tout rapport émission/réception de 0,05 à 20, plus {id_ok}/{id_cmp} avec un "
            "coût fixe."),
          B("<b>Le rapport des demi-vies est fixé par le fan-out, pas par les coûts</b> : 2,5 (φ = 2 / φ = 5) et "
            "1,5 (φ = 2 / φ = 3), à ±0,1 près. Les coûts ne déterminent que l'échelle de temps absolue."),
          B("<b>Pas de point de bascule</b> : aucune valeur des coûts ni du rapport émission/réception n'inverse "
            "l'ordre. Le seul facteur qui modifie le rapport est un coût fixe indépendant du gossip ; il resserre "
            "l'écart (1,9 quand ce coût égale un échange) sans l'inverser."),
          B("<b>À changer dans l'article</b> : remplacer l'instantané « 99,8 % contre 32,6 % au cycle 40 » par le "
            "rapport des demi-vies, citer la robustesse ci-dessus, et préciser que la durée de vie absolue reste "
            "conditionnelle aux coûts, à calibrer avec les mesures sur téléphone."),
          P("<b>Limites</b> : la robustesse vaut pour un modèle où chaque message a un coût fixe. Deux mécanismes "
            "hors modèle pourraient changer la conclusion : un coût qui dépend de la taille des messages (si un "
            "fan-out plus élevé faisait des messages plus petits) et un gossip qui s'arrête après convergence (un "
            "fan-out élevé converge plus vite puis se tait). Le premier ne s'applique pas ici, car la taille d'un "
            "échange ne dépend pas de φ. Le second n'est pas le fonctionnement actuel de MobiCloud, qui échange en "
            "continu. Le surcoût du super-pair n'est pas modélisé.")]

story += [P("6. Réponse au relecteur (R2-8)", h1),
          P("Texte proposé pour la lettre de réponse et pour l'article :"),
          P("<i>We agree that the per-message energy costs used in the simulation are postulated, not measured; "
            "the energy results are now labelled Simulated and stated as conditional on the cost model. To show "
            "which conclusions depend on the postulated values, we ran a sensitivity analysis (30 seeds per "
            "setting): transmit and receive costs were varied independently from 0.1 % to 2 % of the battery per "
            "message (25 pairs, transmit/receive ratio from 0.05 to 20), and a fixed per-cycle cost was added. "
            f"The ranking φ = 2 &gt; 3 &gt; 5 held in all {n_ok + id_ok} paired comparisons, and the half-life "
            f"ratio between fan-out 2 and 5 stayed between {min(r25):.2f} and {max(r25):.2f} (2.5 expected), "
            "because the per-node drain is proportional to the fan-out for any cost values. There is therefore no "
            "transmit/receive ratio at which the ranking reverses. A fixed per-cycle cost (standby) narrows the "
            "gap (ratio 1.9 when it equals one exchange) but never reverses it. We therefore report the "
            "half-life ratio instead of the survival snapshot at cycle 40, which depends on the absolute costs. "
            "Absolute lifetimes remain model-dependent and will be calibrated with the on-device measurements "
            "(BatteryManager charge counter) once available.</i>", eng)]

code = ParagraphStyle("code", parent=base, fontName="Courier", fontSize=8.3, leading=11, alignment=0,
                      backColor=colors.HexColor("#f3f3f3"), borderPadding=5, leftIndent=6, spaceBefore=2,
                      spaceAfter=8)
cf = lambda t: f"<font face='Courier' size='8'>{t}</font>"
story += [P("7. Fichiers et commandes", h1),
          P("Tous les chemins sont relatifs au dossier <font face='Courier'>simulation/peersim-mobicloud</font> du "
            "dépôt GitHub (branche <font face='Courier'>main</font>)."),
          table(["Fichier", "Rôle"], [
              [cf("src/BatteryProtocol.java"), "Modèle de batterie : coûts d'émission, de réception et coût fixe par "
               "cycle (<font face='Courier'>costPerCycle</font>, ajouté à cette étape, 0 par défaut)."],
              [cf("src/BatteryObserver.java"), "Mesure à chaque cycle la batterie moyenne et le nombre de nœuds "
               "vivants ; <font face='Courier'>stopBelow</font> arrête la simulation sous 40 % de vivants."],
              [cf("src/MobiCloudGossipDht.java"), "Gossip : débite l'émission chez l'initiateur et la réception chez "
               "le voisin contacté, à chaque échange."],
              [cf("scripts/make_configs_etape4.py"), "Génère les 111 configurations dans "
               f"{cf('config/energy/')}."],
              [cf("scripts/run_multiseed.py"), "Lance chaque configuration sur 30 graines (en parallèle) et écrit "
               f"{cf('results/energy/&lt;config&gt;/seed-NN.csv')}."],
              [cf("scripts/analyze_energy.py"), "Calcule les demi-vies, les rapports et le classement graine par "
               f"graine ; écrit {cf('results/energy/metrics.json')}, les figures du rapport "
               f"({cf('results/figures/etape4/')}) et celles de l'article ({cf('paper_figures/fig_energy_*.pdf')})."],
              [cf("scripts/make_report_etape4.py"), f"Produit ce rapport ({cf('Rapport_Etape4_Energie.pdf')})."],
          ], [5.6, 11.4]),
          Spacer(1, 0.3 * cm),
          P("<b>Noms des configurations</b> (le suffixe <font face='Courier'>-f2</font>, "
            "<font face='Courier'>-f3</font> ou <font face='Courier'>-f5</font> donne le fan-out) :"),
          B(f"{cf('grid-s0.5-r0.2-f3')} : grille, émission 0,5 %, réception 0,2 %, fan-out 3 ;"),
          B(f"{cf('ratio-4-f2')} : coût total 0,8 %, rapport émission/réception 4, fan-out 2 ;"),
          B(f"{cf('idle-0.8-f5')} : coûts postulés (0,5 / 0,3) plus 0,8 % de coût fixe par cycle, fan-out 5. "
            f"La configuration {cf('ratio-1.6667-f*')} correspond exactement aux coûts de l'article."),
          P("<b>Pour la calibration</b>, il suffira de remplacer <font face='Courier'>costPerSend</font> et "
            "<font face='Courier'>costPerReceive</font> par les valeurs mesurées dans une configuration, puis de "
            "relancer <font face='Courier'>run_multiseed.py</font> et <font face='Courier'>analyze_energy.py</font>.")]

story += [KeepTogether([P("8. Étape suivante", h1),
          P("Simulation de la parité (R1-5, R2-9) : remplacer les seuils fixes 0,5 / 0,8 par la cible de "
            "disponibilité 0,999, évaluer selon la taille du cluster et la répartition des fiabilités, et comparer "
            "à une parité fixe et à la réplication. Quand les mesures sur téléphone seront disponibles, il suffira "
            "de relancer la configuration calibrée pour donner une durée de vie absolue.")])]


def on_page(c, d):
    c.saveState()
    c.setFont("Arial", 8)
    c.setFillColor(colors.HexColor("#777777"))
    c.drawString(2 * cm, 1.2 * cm, "MobiCloud — Simulation, étape 4 (sensibilité énergétique)")
    c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {d.page}")
    c.restoreState()


doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                        bottomMargin=2 * cm, title="MobiCloud — Simulation, étape 4", author="Nemiri")
doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
print(OUT)

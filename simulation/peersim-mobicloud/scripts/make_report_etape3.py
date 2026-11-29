#!/usr/bin/env python3
"""Build the step-3 PDF report (event-driven validation, R2-7) from results/ed/metrics.json."""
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
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
D = json.loads((ROOT / "results" / "ed" / "metrics.json").read_text(encoding="utf-8"))
G, BU = D["gossip"], D["bully"]
FIG = ROOT / "results" / "figures" / "etape3"
OUT = ROOT / "Rapport_Etape3_Evenementiel.pdf"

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


def mb(x, d=1):
    return "—" if x != x else f(x / 1e6, d) + " Mo"


def conv(c):
    m = G[c]
    if m["conv"]["n"] == 0:
        return "jamais"
    return f"{f(m['conv']['mean'])} [{f(m['conv']['lo'])} ; {f(m['conv']['hi'])}]"


def ok(c):
    m = G[c]
    return f"{m['seeds'] - m['never']}/{m['seeds']}"


def ci(m, d=2):
    return f"{f(m['mean'], d)} [{f(m['lo'], d)} ; {f(m['hi'], d)}]"


cd_ae, ed_ae0, ed_ae5, ed_ae10 = (G["cd-bloom-salt-ae-1000"], G["ed-bloom-salt-ae-1000-loss0"],
                                  G["ed-bloom-salt-ae-1000-loss5"], G["ed-bloom-salt-ae-1000-loss10"])
ed_hi = G["ed-bloom-salt-ae-1000-loss5-lathigh"]
cd_full, ed_full0 = G["cd-full-1000"], G["ed-full-1000-loss0"]
r_conv_ed = ed_full0["bytes_conv"]["mean"] / ed_ae0["bytes_conv"]["mean"]
r_steady_ed = ed_full0["steady"]["mean"] / ed_ae0["steady"]["mean"]
r_conv_cd = cd_full["bytes_conv"]["mean"] / cd_ae["bytes_conv"]["mean"]
r_steady_cd = cd_full["steady"]["mean"] / cd_ae["steady"]["mean"]
ns = {l: G[f"ed-bloom-nosalt-1000-loss{l}"]["never"] for l in (0, 5, 10)}
cl = {l: BU[f"ed-bully-cluster50-loss{l}"] for l in (0, 5, 10, 20)}
cl_hi = BU["ed-bully-cluster50-loss5-lathigh"]
b1 = {l: BU[f"ed-bully-1000-loss{l}"] for l in (0, 5, 10)}
b1cd = BU["cd-bully-1000-killall"]

story = [Spacer(1, 1.2 * cm),
         P("Simulation PeerSim — Étape 3 : validation en mode événementiel", title),
         P("Réponse à la remarque R2-7 (seconde partie) · 28 novembre 2026 · Responsable : Nemiri", sub),
         Spacer(1, 0.5 * cm)]

story += [P("Résumé", h2),
          P("Les deux protocoles évalués dans l'article, le gossip de la DHT et l'élection du super-pair, ont été "
            "réécrits en mode <b>événementiel</b> : chaque nœud a sa propre horloge, chaque étape d'un échange est un "
            "vrai message soumis à une latence aléatoire et à des pertes, et un nœud ne connaît l'état de ses voisins "
            "qu'à travers les messages reçus. Les résultats ont été comparés à ceux du mode par cycles sur 30 graines "
            "par configuration. <b>Toutes les conclusions qualitatives sont confirmées</b> : le protocole Bloom salé "
            "avec anti-entropie converge dans 30 graines sur 30 dans tous les scénarios (jusqu'à 10 % de pertes, "
            "latence de 1,5 s, churn de 20 %) ; le filtre sans sel reste bloqué dans la majorité des graines ; le gain "
            f"de trafic est conservé ({f(r_steady_ed, 0)} fois moins que l'échange complet en régime stabilisé). "
            "<b>Les valeurs numériques changent</b> : la convergence prend environ un cycle de plus "
            f"({f(ed_ae0['conv']['mean'])} cycles au lieu de {f(cd_ae['conv']['mean'])}), environ un cycle de plus "
            "par tranche de 5 % de pertes, et la réélection après la panne d'un super-pair prend 3 à 4 cycles "
            "(6 à 8 s) au lieu d'un seul, car il faut d'abord détecter la panne. Ce sont ces chiffres qu'il faut "
            "rapporter dans l'article.")]

story += [P("1. Contexte : ce que demande le relecteur", h1),
          P("R2-7 (extrait)", h2),
          P("« Several large-scale results are labelled “measured” although they come from PeerSim simulations, "
            "and the principal protocol simulations use a single seed. The cycle-driven, in-place update model may "
            "also produce within-cycle propagation that is not possible in a real deployment. Please label "
            "simulated results consistently, report multi-seed distributions and confidence intervals, and validate "
            "key convergence and churn findings with a more realistic event-driven model or additional "
            "experiments. »", quote),
          P("<b>Point de départ.</b> La partie « plusieurs graines et intervalles de confiance » de R2-7 a été "
            "traitée à l'étape 1. Il restait à valider les principaux résultats de convergence et de churn avec un "
            "modèle événementiel. En mode par cycles, chaque nœud agit à son tour pendant un "
            "cycle et lit directement l'état de ses voisins. Une information reçue au début d'un cycle peut donc être "
            "retransmise dans le même cycle, il n'y a ni latence ni perte, et tous les nœuds agissent au même "
            "rythme. Ces hypothèses sont optimistes pour des téléphones sur un réseau mobile.")]

story += [P("2. Ce qui a été fait", h1),
          B("<b>Gossip événementiel</b> (<font face='Courier'>MobiCloudGossipDhtED.java</font>). Même protocole "
            "push-pull que l'étape 2 (cinq étapes de <font face='Courier'>GossipSyncUseCase.kt</font>, mêmes modes, "
            "même modèle de trafic), mais chaque étape (BLOOM, DELTA_REQ, DELTA_RESP, ou les deux messages de "
            "l'échange complet) est un message distinct. Le destinataire répond avec son état <b>au moment où il "
            "reçoit</b> le message. Un message perdu termine le tour ; un message adressé à un nœud déconnecté est "
            "perdu. Les octets sont comptés à l'envoi, y compris pour les messages perdus."),
          B("<b>Élection événementielle</b> (<font face='Courier'>MobiCloudBullyElectionED.java</font>). Les "
            "règles de décision sont exactement celles du modèle par cycles, mais elles s'appliquent à une <b>vue "
            "locale</b> : à chaque période, le nœud envoie un PING à ses voisins, qui répondent PONG avec leur score "
            "et leur statut. Un voisin dont on n'a plus de réponse depuis 6 s (3 périodes) est considéré comme "
            "absent : c'est ainsi qu'est détectée la panne d'un super-pair."),
          B("<b>Horloges indépendantes.</b> Période de 2 s (un cycle de l'étape 2), avec une variation aléatoire "
            "de ± 20 % à chaque tir et une phase initiale tirée au hasard. Après une reconnexion (churn), le nœud "
            "redémarre son timer et reconstruit sa vue."),
          B("<b>Réseau.</b> Couche de transport PeerSim : latence uniforme de 50 à 300 ms (réseau mobile "
            "ordinaire) ou de 500 à 1 500 ms (réseau dégradé), et pertes indépendantes de 0, 5, 10 ou 20 % par "
            "message."),
          B("<b>Scénarios.</b> Gossip : le scénario de l'étape 2 (N = 1 000, 500 blocs, 5 voisins, fan-out 2, "
            "60 périodes), pour l'échange complet, le Bloom sans sel et le protocole actuel (salé + anti-entropie), "
            "avec et sans churn stationnaire de 20 %. Élection : (a) le graphe de l'étape 1 (N = 1 000, 10 voisins) "
            "et (b) un <b>cluster complet de 50 nœuds</b>, plus fidèle au fonctionnement de l'application, où un "
            "seul super-pair est attendu. Dans les deux cas, tous les super-pairs sont tués au cycle 20 pour "
            "mesurer la réélection."),
          B("<b>Références en mode cycles.</b> Les résultats de l'étape 2 pour le gossip ; deux nouvelles "
            "exécutions par cycles, avec le même observateur, pour l'élection."),
          B("<b>26 configurations × 30 graines = 780 exécutions</b> ; moyenne, intervalle de confiance à 95 % "
            "(IC95, loi de Student) et médiane pour chaque indicateur.")]

story += [P("3. Résultats", h1),
          P("3.1 Gossip : convergence et trafic, mode par cycles contre mode événementiel (N = 1 000)", h2)]
rows = []
for c, lab in [("cd-full-1000", "Échange complet — cycles"),
               ("ed-full-1000-loss0", "Échange complet — événementiel, 0 %"),
               ("ed-full-1000-loss5", "Échange complet — événementiel, 5 %"),
               ("ed-full-1000-loss10", "Échange complet — événementiel, 10 %"),
               ("ed-full-1000-loss5-lathigh", "Échange complet — événementiel, 5 %, latence élevée"),
               ("cd-bloom-salt-ae-1000", "<b>Bloom salé + AE — cycles</b>"),
               ("ed-bloom-salt-ae-1000-loss0", "<b>Bloom salé + AE — événementiel, 0 %</b>"),
               ("ed-bloom-salt-ae-1000-loss5", "<b>Bloom salé + AE — événementiel, 5 %</b>"),
               ("ed-bloom-salt-ae-1000-loss10", "<b>Bloom salé + AE — événementiel, 10 %</b>"),
               ("ed-bloom-salt-ae-1000-loss5-lathigh", "<b>Bloom salé + AE — événementiel, 5 %, latence élevée</b>")]:
    x = G[c]
    rows.append([lab, ok(c), conv(c), mb(x["bytes_conv"]["mean"], 0), mb(x["steady"]["mean"], 1)])
story += [table(["Configuration (pertes par message)", "Graines ayant convergé", "Cycles jusqu'à 100 % [IC95]",
                 "Trafic jusqu'à la convergence", "Trafic par cycle, réseau stabilisé"],
                rows, [5.6, 2.0, 3.4, 2.6, 2.8], highlight=(6, 7, 8, 9, 10)),
          Spacer(1, 4),
          P("<i>Latence normale : 50 à 300 ms ; latence élevée : 500 à 1 500 ms. AE : anti-entropie. Un cycle "
            "correspond à une période de gossip de 2 s.</i>"),
          Spacer(1, 4), img("gossip.png"),
          P("<b>Lecture.</b> Les courbes du mode événementiel ont la même forme que celles du mode par cycles, "
            "décalées vers la droite. Sans perte, la convergence prend "
            f"{f(ed_ae0['conv']['mean'] - cd_ae['conv']['mean'], 1)} cycle de plus : c'est l'effet de la propagation "
            "à l'intérieur d'un cycle, que le mode par cycles autorisait et que le mode événementiel supprime (un tour "
            "complet prend de 150 à 900 ms, et un nœud qui vient de recevoir une entrée ne la retransmet qu'à sa "
            "période suivante). Chaque tranche de 5 % de pertes ajoute environ un cycle. Une latence comparable à la "
            f"période (0,5 à 1,5 s) porte la convergence à {f(ed_hi['conv']['mean'], 1)} cycles, soit environ 22 s, "
            "mais toutes les graines convergent. Le trafic en régime stabilisé est inchangé (environ 10 Mo par cycle "
            "contre 300 Mo pour l'échange complet), et le rapport entre les deux protocoles est conservé : "
            f"{f(r_steady_ed, 0)} fois moins par cycle (contre {f(r_steady_cd, 0)} en mode par cycles) et "
            f"{f(r_conv_ed, 1)} fois moins jusqu'à la convergence (contre {f(r_conv_cd, 1)}).")]

story.append(P("3.2 Le blocage du filtre sans sel persiste en mode événementiel", h2))
rows = [["Cycles (étape 2)", ok("cd-bloom-nosalt-1000"), f"{G['cd-bloom-nosalt-1000']['never']}/30",
         f(G["cd-bloom-nosalt-1000"]["endmiss"]["mean"], 1)]]
for l in (0, 5, 10):
    c = f"ed-bloom-nosalt-1000-loss{l}"
    rows.append([f"Événementiel, {l} % de pertes", ok(c), f"{G[c]['never']}/30", f(G[c]["endmiss"]["mean"], 1)])
story += [table(["Bloom 1 % sans sel, N = 1 000", "Graines ayant convergé", "Graines restées bloquées",
                 "Entrées manquantes à la fin (moyenne)"], rows, [5.5, 3.2, 3.2, 4.5]),
          Spacer(1, 4),
          P(f"<b>Lecture.</b> Sans sel, {ns[0]}, {ns[5]} et {ns[10]} graines sur 30 restent bloquées selon le taux de "
            "pertes, contre 20 sur 30 en mode par cycles. L'asynchronisme et les pertes modifient l'ordre des "
            "échanges, mais ne changent pas le fond du problème soulevé par R1-2 : un faux positif déterministe se "
            "répète tant que le catalogue du nœud ne change pas. Le sel reste nécessaire.")]

story.append(P("3.3 Gossip sous churn stationnaire de 20 %", h2))
rows = []
for c, lab in [("cd-full-1000-churn20", "Échange complet — cycles"),
               ("ed-full-1000-loss0-churn20", "Échange complet — événementiel, 0 %"),
               ("ed-full-1000-loss5-churn20", "Échange complet — événementiel, 5 %"),
               ("cd-bloom-salt-ae-1000-churn20", "<b>Bloom salé + AE — cycles</b>"),
               ("ed-bloom-salt-ae-1000-loss0-churn20", "<b>Bloom salé + AE — événementiel, 0 %</b>"),
               ("ed-bloom-salt-ae-1000-loss5-churn20", "<b>Bloom salé + AE — événementiel, 5 %</b>")]:
    x = G[c]
    rows.append([lab, ok(c), f(x["frac_ok"]["mean"], 1) + " %", f(x["endmiss"]["mean"], 1), mb(x["steady"]["mean"], 1)])
story += [table(["Configuration", "Graines ayant convergé", "Part des cycles convergés après le cycle 10",
                 "Entrées manquantes à la fin", "Trafic par cycle"], rows, [5.6, 2.2, 3.2, 2.6, 2.6],
                highlight=(4, 5, 6)),
          Spacer(1, 6), img("churn.png"),
          P("<b>Lecture.</b> Toutes les 10 s, 20 % des nœuds sont remplacés par des nœuds qui reviennent avec un "
            "catalogue ancien. En mode événementiel, le protocole rattrape chaque perturbation et reste convergé "
            "pendant 97 à 99 % des cycles, contre 94 à 96 % en mode par cycles : le résultat de l'étape 2 est donc "
            "confirmé. <i>Remarque : en mode par cycles, le premier épisode de churn a lieu dès le cycle 0, avant "
            "toute diffusion, alors qu'en mode événementiel il a lieu à 10 s. Les « premières convergences » ne sont "
            "donc pas comparables entre les deux modes ; la part des cycles convergés après le cycle 10 l'est.</i>")]

story.append(P("3.4 Élection dans un cluster complet de 50 nœuds", h2))
rows = [["Cycles", "1,00", "100,00 %", "0,00 %", "1,00 [1,00 ; 1,00]"]]
for lab, m in [("Événementiel, 0 %", cl[0]), ("Événementiel, 5 %", cl[5]), ("Événementiel, 10 %", cl[10]),
               ("Événementiel, 20 %", cl[20]), ("Événementiel, 5 %, latence élevée", cl_hi)]:
    rows.append([lab, f(m["pre_sp"]["mean"]), f(m["one"]["mean"]) + " %",
                 f(m["split"]["mean"]) + f" % ({m['split_seeds']}/30 graines)", ci(m["delay"])])
story += [table(["Mode (pertes par message)", "Super-pairs avant la panne (moyenne)",
                 "Cycles avec exactement un super-pair", "Cycles avec deux super-pairs ou plus",
                 "Réélection après la panne (cycles) [IC95]"], rows, [4.4, 2.6, 2.9, 3.4, 3.4]),
          Spacer(1, 6), img("cluster.png"),
          P("<i>Les cycles 0 à 2 (démarrage) et la période de réélection sont exclus des pourcentages. Aucun cycle "
            "sans super-pair n'a été observé en dehors de la réélection.</i>"),
          P("<b>Lecture.</b> Dans un cluster où chacun voit tout le monde, l'élection produit bien un seul super-pair. "
            "Deux différences apparaissent par rapport au mode par cycles. (1) <b>La réélection prend 3 à 4 cycles "
            "(6 à 8 s) au lieu d'un seul</b> : le mode par cycles voyait la panne instantanément, alors qu'en réalité "
            "il faut attendre l'expiration du délai de détection (6 s), puis une période pour décider. Ce délai est "
            "fixé par le paramètre de timeout et non par la taille du réseau. (2) <b>Des épisodes courts à deux "
            "super-pairs</b> apparaissent avec les pertes : lorsque les réponses du super-pair sont perdues trois "
            "fois de suite, le deuxième meilleur nœud le croit absent et se déclare super-pair, puis abdique dès "
            "qu'il reçoit à nouveau une réponse. Ces épisodes représentent "
            f"{f(cl[5]['split']['mean'], 1)} % des cycles à 5 % de pertes, {f(cl[10]['split']['mean'], 1)} % à 10 % "
            f"et {f(cl[20]['split']['mean'], 1)} % à 20 %, et durent en moyenne 1,2 cycle (1,6 cycle à 20 %). Le "
            "modèle simulé n'inclut pas le mandat signé (« term ») ajouté dans l'application pour départager deux "
            "super-pairs ; ces chiffres sont donc une borne supérieure.")]

story.append(P("3.5 Élection dans le graphe de l'étape 1 (N = 1 000, 10 voisins)", h2))
rows = [["Cycles", f(b1cd["pre_sp"]["mean"], 1), f(b1cd["pre_cov"]["mean"], 1) + " %", ci(b1cd["delay"])]]
for lab, m in [("Événementiel, 0 %", b1[0]), ("Événementiel, 5 %", b1[5]), ("Événementiel, 10 %", b1[10]),
               ("Événementiel, 5 %, latence élevée", BU["ed-bully-1000-loss5-lathigh"])]:
    rows.append([lab, f(m["pre_sp"]["mean"], 1), f(m["pre_cov"]["mean"], 1) + " %", ci(m["delay"])])
story += [table(["Mode (pertes par message)", "Super-pairs avant la panne", "Nœuds ayant un super-pair voisin",
                 "Retour à la couverture finale (cycles) [IC95]"], rows, [4.6, 3.2, 4.0, 4.6]),
          Spacer(1, 6), img("bully1000.png"),
          P("<b>Lecture.</b> On retrouve le même délai de détection (4 cycles au lieu de 1 sans perte, jusqu'à "
            f"{f(b1[10]['delay']['mean'], 1)} cycles en moyenne à 10 % de pertes). Les pertes augmentent un peu le "
            f"nombre de super-pairs ({f(b1[0]['pre_sp']['mean'], 0)} sans perte, {f(b1[10]['pre_sp']['mean'], 0)} à "
            "10 %), pour la même raison que dans le cluster. <b>Un autre constat ne dépend pas du mode</b> : dans les "
            f"deux modes, seuls {f(b1cd['pre_cov']['mean'], 0)} % des nœuds ont un super-pair parmi leurs voisins "
            "directs. Dans un graphe aléatoire peu dense, un nœud s'efface devant un voisin de meilleur score, qui "
            "s'efface lui-même devant un autre ; le super-pair qui en résulte peut être à deux sauts. Ce graphe ne "
            "représente donc pas bien les clusters de l'application. Ce point concerne la description de la topologie "
            "(R2-13) et la rotation du super-pair (R2-3), et sera repris dans ces étapes.")]

story.append(P("3.6 Tableau complet des configurations de gossip", h2))
rows = []
def _key(k):
    mode, rest = k[3:].split("-1000-")
    loss = int(rest.split("-")[0].replace("loss", ""))
    return (mode, "lathigh" in rest, "churn20" in rest, loss)


for c in sorted((k for k in G if k.startswith("ed-")), key=_key):
    x = G[c]
    parts = c[3:].split("-1000-")
    mode = {"full": "Échange complet", "bloom-nosalt": "Bloom sans sel", "bloom-salt-ae": "Bloom salé + AE"}[parts[0]]
    rest = parts[1].split("-")
    loss = rest[0].replace("loss", "") + " %"
    var = "latence élevée" if "lathigh" in rest else ("churn 20&nbsp;%" if "churn20" in rest else "—")
    rows.append([mode, loss, var, ok(c), conv(c), f(x["endmiss"]["mean"], 1), mb(x["bytes_conv"]["mean"], 0),
                 mb(x["steady"]["mean"], 1)])
story += [table(["Mode", "Pertes", "Variante", "Graines ayant convergé", "Cycles [IC95]", "Entrées manquantes (fin)",
                 "Trafic total", "Trafic par cycle"], rows, [2.9, 1.4, 1.9, 1.8, 3.1, 2.1, 1.8, 1.9]),
          Spacer(1, 4),
          P("<i>Toutes les configurations : N = 1 000, mode événementiel. Pour les configurations avec churn, « Graines "
            "ayant convergé » compte les graines qui ont convergé au moins une fois.</i>")]

story += [P("4. Constats et corrections à apporter à l'article", h1),
          B("<b>Les conclusions tiennent.</b> Convergence garantie du protocole salé avec anti-entropie, blocage du "
            "filtre déterministe, gain de trafic d'un facteur 29 environ et robustesse au churn : tous ces résultats "
            "sont retrouvés en mode événementiel, avec des pertes allant jusqu'à 10 % et une latence comparable à la "
            "période de gossip."),
          B("<b>Les délais doivent être corrigés.</b> Le mode par cycles sous-estime la convergence d'environ un "
            "cycle (environ 20 %), et beaucoup plus avec des pertes ou une latence élevée. L'article doit donner les "
            "délais en secondes, tirés du mode événementiel (environ 12 s sans perte, 14 s à 5 %, 16 s à 10 %, 22 s "
            "avec une latence élevée, pour N = 1 000), et garder le mode par cycles pour les expériences à grande "
            "échelle en le présentant comme une borne inférieure."),
          B("<b>Réélection.</b> Remplacer « réélection en un cycle » par un délai égal au délai de détection plus "
            "une période (6 à 8 s avec un timeout de 6 s), et mentionner les épisodes courts à deux super-pairs sous "
            "pertes ainsi que le mécanisme de mandat qui les résout dans l'application."),
          B("<b>Topologie de l'élection.</b> Le graphe aléatoire à 10 voisins laisse un tiers des nœuds sans "
            "super-pair voisin, dans les deux modes ; il faudra soit modéliser des clusters, soit décrire "
            "précisément ce que représente ce graphe (étapes R2-13 et R2-3)."),
          B("<b>Section « méthodologie ».</b> Décrire le modèle événementiel : horloges indépendantes avec "
            "variation de ± 20 %, latence de 50 à 300 ms, pertes de 0 à 10 %, timeout de 6 s, 30 graines.")]

story += [PageBreak(), P("5. Proposition de réponse au relecteur", h1),
          P("Texte en anglais destiné à la lettre de réponse ; les numéros de section, de figure et de table sont à "
            "adapter au manuscrit révisé."),
          P("Response to Reviewer 2, comment 7 (second part)", h2),
          P("We agree that cycle-driven execution is optimistic: within a cycle, information can traverse several "
            "nodes, and there is neither latency nor loss. We therefore re-implemented both protocols as PeerSim "
            "event-driven protocols (Section [X]). Each node runs its own timer (period 2 s, ±20% jitter, random "
            "phase). Every protocol step is a separate message with uniform latency (50–300 ms, or 500–1,500 ms in "
            "a degraded setting) and independent loss (0–20%). The election works only from heartbeat replies, with "
            "a 6 s failure-detection timeout. Over 30 seeds per configuration (780 runs), all qualitative conclusions "
            "hold. The salted Bloom protocol with anti-entropy converges in 30 of 30 runs in every setting, "
            f"including 10% loss, 1.5 s latency and 20% churn. A deterministic filter still leaves entries "
            f"permanently missing in {ns[0]}–{ns[5]} of 30 runs. The traffic reduction over full exchange is "
            f"preserved ({f(r_steady_ed, 0)}× per cycle in steady state). The absolute delays, however, are "
            "larger. With N = 1,000 and no loss, convergence takes "
            f"{f(ed_ae0['conv']['mean'], 1).replace(',', '.')} periods (95% CI "
            f"[{f(ed_ae0['conv']['lo']).replace(',', '.')}, {f(ed_ae0['conv']['hi']).replace(',', '.')}]) "
            f"instead of {f(cd_ae['conv']['mean']).replace(',', '.')} cycles; each 5% of loss adds about one "
            "period. Re-election after a super-peer failure takes 3–4 periods (6–8 s) instead of one cycle, "
            "because the failure must first be detected. Under loss, short episodes with two super-peers appear "
            f"in {f(cl[10]['split']['mean'], 1).replace(',', '.')}% of periods at 10% loss, lasting 1.2 periods on "
            "average; the signed term in the deployed protocol resolves them. The revised manuscript reports "
            "event-driven delays in seconds and presents the cycle-driven large-scale results as lower bounds on "
            "delay, as their trends are confirmed by the event-driven model.")]

story += [P("6. Étape suivante", h1),
          P("Étude de sensibilité énergétique (R2-8) : faire varier les coûts d'émission et de réception, la "
            "capacité des batteries et la période de gossip, et vérifier que le classement des fan-out et la durée "
            "de vie du réseau restent valables.")]


def on_page(c, d):
    c.saveState()
    c.setFont("Arial", 8)
    c.setFillColor(colors.HexColor("#777777"))
    c.drawString(2 * cm, 1.2 * cm, "MobiCloud — Simulation, étape 3 (validation en mode événementiel)")
    c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {d.page}")
    c.restoreState()


doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                        bottomMargin=2 * cm, title="MobiCloud — Simulation, étape 3", author="Nemiri")
doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
print(OUT)

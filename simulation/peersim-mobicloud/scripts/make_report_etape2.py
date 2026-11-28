#!/usr/bin/env python3
"""Build the step-2 PDF report (Bloom-filter gossip) from results/bloom/metrics.json."""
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
M = json.loads((ROOT / "results" / "bloom" / "metrics.json").read_text(encoding="utf-8"))
FIG = ROOT / "results" / "figures" / "etape2"
OUT = ROOT / "Rapport_Etape2_Bloom.pdf"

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
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def mb(x, d=1):
    return "—" if x != x else f(x / 1e6, d) + " Mo"


def conv(c):
    m = M[c]
    if m["conv"]["n"] == 0:
        return "jamais"
    return f"{f(m['conv']['mean'])} [{f(m['conv']['lo'])} ; {f(m['conv']['hi'])}]"


def ok(c):
    m = M[c]
    return f"{m['seeds'] - m['never']}/{m['seeds']}"


LAB = {"full": "Échange complet (modèle d'origine)", "bloom-fixed": "Bloom fixe 1024 bits, k = 3, sans sel",
       "bloom-nosalt": "Bloom 1 %, sans sel", "bloom-salt": "Bloom 1 %, salé",
       "bloom-salt-ae": "<b>Bloom 1 %, salé + anti-entropie (code actuel)</b>"}
MODES = ["full", "bloom-fixed", "bloom-nosalt", "bloom-salt", "bloom-salt-ae"]

story = [Spacer(1, 1.2 * cm),
         P("Simulation PeerSim — Étape 2 : gossip avec filtre de Bloom", title),
         P("Réponse aux remarques R1-2, R1-2b et R2-6 · 27 novembre 2026 · Responsable : Nemiri", sub),
         Spacer(1, 0.5 * cm)]

full, salt_ae, nosalt = M["full-1000"], M["bloom-salt-ae-1000"], M["bloom-nosalt-1000"]
ratio_conv = full["bytes_conv"]["mean"] / salt_ae["bytes_conv"]["mean"]
ratio_steady = full["steady"]["mean"] / salt_ae["steady"]["mean"]

story += [P("Résumé", h2),
          P("Le simulateur reproduit désormais le gossip réellement implémenté dans l'application : échange "
            "push-pull fondé sur un filtre de Bloom, sel aléatoire à chaque tour et anti-entropie exacte tous "
            "les 10 tours. Ce protocole a été comparé à quatre variantes sur 30 graines aléatoires (seeds) par "
            "configuration. Les résultats confirment la critique des relecteurs : <b>avec un filtre "
            "déterministe, certaines entrées ne sont jamais transmises</b> "
            f"({nosalt['never']} graines sur 30 restent bloquées pour N = 1 000, et 25 sur 30 pour N = 5 000). "
            "Le protocole corrigé converge dans <b>30 graines sur 30</b>, aussi vite que l'échange complet "
            f"({f(salt_ae['conv']['mean'])} cycles contre {f(full['conv']['mean'])}), tout en transférant "
            f"{f(ratio_conv, 1)} fois moins de données jusqu'à la convergence et {f(ratio_steady, 0)} fois moins "
            "une fois le réseau stabilisé.")]

story += [P("1. Contexte : ce que demandent les relecteurs", h1),
          P("R1-2 (extrait)", h2),
          P("« If a missing identifier is a false positive, the sender suppresses precisely the entry that the "
            "requester is missing. […] with a deterministic Bloom filter, a false positive can persist across "
            "subsequent rounds, thereby preventing that entry from ever being transferred. This conflicts with "
            "proposition 3. […] There is also an inconsistency between Algorithm 2 and the large-scale "
            "experiments regarding the phi value. »", quote),
          P("R2-6 (extrait)", h2),
          P("« Please describe how missed entries are eventually detected (for example, through periodic full "
            "synchronization or another anti-entropy mechanism) and measure convergence and traffic with the "
            "Bloom-filter path enabled. »", quote),
          P("<b>Point de départ.</b> Le simulateur utilisé dans l'article échangeait la DHT <b>complète</b> à "
            "chaque tour ; le commentaire du code l'indiquait explicitement (« pas de Bloom filter — échange "
            "complet »). Les résultats publiés ne testaient donc pas le mécanisme de filtre de Bloom critiqué "
            "par les relecteurs.")]

story += [P("2. Ce qui a été fait", h1),
          B("<b>Filtre de Bloom dans le simulateur</b> (<font face='Courier'>BloomSim.java</font>), identique à "
            "celui de l'application (<font face='Courier'>BloomFilter.kt</font>) : taille m = −n·ln p / (ln 2)², "
            "nombre de fonctions de hachage k = (m/n)·ln 2, taille comprise entre 1 024 bits et 4 Mbit, hachage "
            "avec ou sans sel."),
          B("<b>Protocole push-pull</b> (<font face='Courier'>MobiCloudGossipDht.java</font>), qui reprend les "
            "cinq étapes de <font face='Courier'>GossipSyncUseCase.kt</font> : A envoie son filtre à B ; B "
            "renvoie les entrées qui manquent à A, accompagnées de son propre résumé ; A renvoie à son tour les "
            "entrées qui manquent à B. Comme dans l'application, l'échange s'arrête tôt lorsque les deux filtres "
            "sont identiques, et les clés sont versionnées (bloc | horodatage | hôte)."),
          B("<b>Cinq modes comparés</b> : (1) échange complet, modèle de l'article ; (2) filtre fixe d'origine "
            "(1 024 bits, k = 3, sans sel) ; (3) filtre dimensionné pour 1 % de faux positifs, sans sel ; "
            "(4) filtre dimensionné et salé ; (5) filtre salé avec anti-entropie, c'est-à-dire envoi de la liste "
            "exacte des clés un tour sur dix (protocole actuel de l'application)."),
          B("<b>Mesure du trafic</b> en octets, avec les mêmes hypothèses pour tous les modes : 150 octets par "
            "entrée, 90 octets par clé exacte, 120 octets d'en-tête par message, plus la taille réelle de chaque "
            "filtre."),
          B("<b>Scénario</b> : 500 blocs créés sur des nœuds tirés au hasard, graphe aléatoire où chaque nœud a "
            "5 voisins, 60 cycles par exécution. Variantes : taille du réseau N = 100, 1 000 et 5 000 ; fan-out "
            "φ = 2 ou φ = ceil(log<sub>2</sub>N) ; churn de 20 % tous les 5 cycles."),
          B("<b>Correction du modèle de churn.</b> L'ancien modèle ne reconnectait que la moitié des nœuds "
            "déconnectés : la population passait de 1 000 à environ 13 nœuds en 60 cycles, ce qui empêchait "
            "toute convergence, même avec l'échange complet. Une option de churn stationnaire a été ajoutée "
            "(autant de reconnexions que de déconnexions), et la convergence est désormais mesurée par rapport "
            "aux entrées réellement détenues par les nœuds en ligne. Les configurations de l'étape 1 ne sont pas "
            "modifiées : leurs résultats ont été vérifiés à l'identique."),
          B("<b>18 configurations × 30 graines = 540 exécutions.</b> Pour chaque indicateur : moyenne, "
            "intervalle de confiance à 95 % (IC95, loi de Student), médiane et écart interquartile.")]

story += [P("3. Résultats", h1),
          P("3.1 Convergence et trafic selon le mode (N = 1 000, sans churn)", h2)]
rows = []
for m in MODES:
    c = f"{m}-1000"; x = M[c]
    rows.append([LAB[m], ok(c), conv(c), f(x["endmiss"]["mean"], 1), mb(x["bytes_conv"]["mean"], 0),
                 mb(x["steady"]["mean"], 2)])
story += [table(["Mode", "Graines ayant convergé", "Cycles jusqu'à 100 % [IC95]", "Entrées manquantes à la fin",
                 "Trafic jusqu'à la convergence", "Trafic par cycle, réseau stabilisé"],
                rows, [3.9, 2.0, 3.0, 2.3, 2.6, 2.7], highlight=(5,)),
          Spacer(1, 6), img("missing.png"),
          P("<i>Échelle logarithmique ; la ligne du bas correspond à zéro entrée manquante. La courbe de l'échange "
            "complet est confondue avec celle du protocole salé avec anti-entropie.</i>"),
          P("<b>Lecture.</b> Le filtre d'origine (1 024 bits pour 500 entrées, soit environ 45 % de faux positifs "
            "en fin de convergence) bloque définitivement environ 14 % des entrées : aucun nœud ne converge. Un "
            "filtre correctement dimensionné mais <b>déterministe</b> laisse encore des entrées bloquées pour "
            f"toujours dans {nosalt['never']} graines sur 30 : dès qu'un nœud ne reçoit plus rien d'autre, son "
            "filtre ne change plus et le même faux positif se répète à chaque tour, exactement comme le décrit "
            "R1-2. Avec un sel tiré à chaque tour, les faux positifs deviennent indépendants d'un tour à l'autre "
            "et toutes les graines convergent, en autant de cycles que l'échange complet.")]

story += [img("bytes.png"),
          P("<b>Trafic.</b> Une fois le réseau stabilisé, l'échange complet renvoie toute la DHT à chaque tour "
            f"({mb(full['steady']['mean'], 0)} par cycle). Le protocole salé n'échange plus que les filtres "
            f"({mb(M['bloom-salt-1000']['steady']['mean'], 2)} par cycle). L'anti-entropie ajoute, un tour sur dix, "
            f"la liste exacte des clés : {mb(salt_ae['steady']['mean'], 1)} par cycle, soit {f(ratio_steady, 0)} fois "
            "moins que l'échange complet. C'est le prix d'une garantie de convergence déterministe ; ce coût peut "
            "être réduit en espaçant les tours d'anti-entropie.")]

story.append(P("3.2 Passage à l'échelle", h2))
rows = []
for n in (100, 1000, 5000):
    rows.append([f"{n:,}".replace(",", " "), ok(f"bloom-nosalt-{n}"), conv(f"bloom-salt-ae-{n}"),
                 ok(f"bloom-salt-ae-{n}"), conv(f"full-{n}"), mb(M[f"bloom-salt-ae-{n}"]["steady"]["mean"], 1),
                 mb(M[f"full-{n}"]["steady"]["mean"], 0)])
story += [table(["N", "Sans sel : graines ayant convergé", "Protocole actuel : cycles [IC95]",
                 "Protocole actuel : graines ayant convergé", "Échange complet : cycles [IC95]",
                 "Protocole actuel : trafic par cycle", "Échange complet : trafic par cycle"],
                rows, [1.3, 2.2, 2.8, 2.4, 2.7, 2.3, 2.3]),
          Spacer(1, 4),
          P("<b>Lecture.</b> Le problème du filtre déterministe s'aggrave avec la taille du réseau : 12 graines "
            "sur 30 restent bloquées pour N = 100, 20 sur 30 pour N = 1 000 et 25 sur 30 pour N = 5 000. Plus "
            "il y a de nœuds, plus il est probable que l'un d'eux conserve un faux positif permanent. Le "
            "protocole corrigé converge dans tous les cas, en un nombre de cycles qui croît comme log N "
            "(4,0 → 5,1 → 6,0).")]

story.append(P("3.3 Fan-out : φ = 2 contre φ = ceil(log<sub>2</sub>N) = 10 (R1-2b)", h2))
rows = []
for c, lab in [("bloom-salt-ae-1000", "Protocole actuel, φ = 2"), ("bloom-salt-ae-1000-fanoutlog", "Protocole actuel, φ = 10"),
               ("full-1000", "Échange complet, φ = 2"), ("full-1000-fanoutlog", "Échange complet, φ = 10")]:
    x = M[c]
    rows.append([lab, conv(c), mb(x["bytes_conv"]["mean"], 0), mb(x["steady"]["mean"], 1)])
story += [table(["Configuration", "Cycles jusqu'à 100 % [IC95]", "Trafic jusqu'à la convergence",
                 "Trafic par cycle, réseau stabilisé"], rows, [5, 4, 3.5, 3.5]),
          Spacer(1, 4),
          P("<b>Lecture.</b> Avec φ = ceil(log<sub>2</sub>N), la convergence gagne deux cycles (3 au lieu de 5), "
            "mais le trafic est 2,5 fois plus élevé une fois le réseau stabilisé, et 24 % plus élevé jusqu'à la "
            "convergence. Or le réseau reste stabilisé pendant toute la durée de vie du système, alors que la "
            "convergence initiale ne dure que quelques cycles : φ = 2 est donc le meilleur compromis, ce qui est "
            "cohérent avec la campagne énergétique. L'article doit présenter φ comme un paramètre et indiquer que "
            "la valeur déployée est 2.")]

story.append(P("3.4 Sous churn stationnaire de 20 % (N = 1 000)", h2))
rows = []
for m in MODES:
    c = f"{m}-1000-churn20"; x = M[c]
    rows.append([LAB[m], f"{x['seeds'] - 0}/30" if False else f"{30 - x['never']}/30",
                 conv(c), f(x["frac_ok"]["mean"], 1) + " %", f(x["endmiss"]["mean"], 1), mb(x["steady"]["mean"], 2)])
story += [table(["Mode", "Graines ayant convergé au moins une fois", "Première convergence (cycles) [IC95]",
                 "Part des cycles convergés après le cycle 10", "Entrées manquantes à la fin", "Trafic par cycle"],
                rows, [3.9, 2.4, 3.0, 2.5, 2.4, 2.3], highlight=(5,)),
          Spacer(1, 6), img("churn.png"),
          P("<b>Lecture.</b> Tous les 5 cycles, 20 % des nœuds sont remplacés par des nœuds qui reviennent avec "
            "un catalogue ancien, d'où les pics visibles sur la figure. Le protocole corrigé rattrape chaque "
            "perturbation en quelques cycles et termine convergé dans 30 graines sur 30, comme l'échange "
            "complet. Sans sel, 5 graines sur 30 se terminent avec des entrées bloquées : le churn « débloque » "
            "parfois un faux positif en modifiant le contenu des nœuds, mais sans aucune garantie. Le filtre fixe "
            "d'origine reste bloqué dans tous les cas.")]

story.append(P("3.5 Tableau complet des 18 configurations", h2))
NAME = {"full": "Échange complet", "bloom-fixed": "Bloom fixe", "bloom-nosalt": "Bloom sans sel",
        "bloom-salt": "Bloom salé", "bloom-salt-ae": "Bloom salé + AE"}
rows = []
for c in sorted(M, key=lambda k: (MODES.index(next(m for m in sorted(MODES, key=len, reverse=True) if k.startswith(m + "-"))),
                                  int(k.split("-")[-1]) if k.split("-")[-1].isdigit() else 1000, k)):
    mode = next(m for m in sorted(MODES, key=len, reverse=True) if c.startswith(m + "-"))
    rest = c[len(mode) + 1:].split("-")
    n = rest[0]
    var = "churn 20&nbsp;%" if "churn20" in rest else ("φ = 10" if "fanoutlog" in rest else "—")
    x = M[c]
    rows.append([NAME[mode], n.replace("000", " 000") if n != "100" else n, var, ok(c), conv(c),
                 f(x["endmiss"]["mean"], 1), mb(x["bytes_conv"]["mean"], 0), mb(x["steady"]["mean"], 2)])
story += [table(["Mode", "N", "Variante", "Graines ayant convergé", "Cycles [IC95]", "Entrées manquantes (fin)",
                 "Trafic total jusqu'à convergence", "Trafic par cycle"],
                rows, [2.6, 1.2, 1.9, 1.9, 3.0, 2.1, 2.2, 1.9]),
          Spacer(1, 4),
          P("<i>AE : anti-entropie. « jamais » : aucune graine n'atteint la convergence complète. Pour les "
            "configurations avec churn, « Graines ayant convergé » compte les graines qui ont convergé au moins "
            "une fois.</i>")]

story += [P("4. Constats et corrections à apporter à l'article", h1),
          B("<b>Proposition 3 et affirmation « un faux positif retarde une entrée d'un tour ».</b> Elles sont "
            "fausses pour un filtre déterministe : la simulation montre des entrées qui ne sont jamais "
            "transmises. Elles deviennent vraies avec le sel : un identifiant masqué au tour r l'est encore au "
            "tour r+1 avec une probabilité d'environ p, donc d'environ p<super>r</super> après r tours "
            "(convergence avec probabilité 1). L'anti-entropie exacte, un tour sur dix, borne le délai de façon "
            "déterministe."),
          B("<b>Algorithme 2.</b> Décrire le push-pull réel (dans les deux sens), le sel tiré à chaque tour, "
            "l'anti-entropie et les clés versionnées ; présenter φ comme un paramètre dont la valeur déployée "
            "est 2."),
          B("<b>Évaluation.</b> Remplacer les résultats obtenus avec l'échange complet par ceux du protocole à "
            "filtre de Bloom (sections 3.1 à 3.5), en précisant les hypothèses sur la taille des messages."),
          B("<b>Filtre d'origine.</b> Indiquer que le filtre fixe de 1 024 bits atteignait environ 20 % de faux "
            "positifs avec 300 entrées et ne convergeait pas avec 500 entrées, et qu'il a été remplacé par un "
            "filtre dimensionné."),
          B("<b>Limite.</b> La simulation reste en mode « par cycles » (cycle-driven) ; la validation en mode "
            "événementiel fait l'objet de l'étape suivante (R2-7).")]

story += [PageBreak(), P("5. Proposition de réponse aux relecteurs", h1),
          P("Texte en anglais destiné à la lettre de réponse ; les numéros de section, de figure et de table sont "
            "à adapter au manuscrit révisé."),
          P("Response to Reviewer 1, comment 2", h2),
          P("We thank the reviewer for this precise observation, which is correct. With a deterministic Bloom "
            "filter, a false positive for a missing identifier recurs in every round once the requester's "
            "catalogue stops changing, so the entry may never be transferred; Proposition 3 and the "
            "\"one-round delay\" statement did not hold. We have changed both the protocol and the analysis. "
            "(i) Each round now uses a fresh random salt, so false positives are independent across rounds: an "
            "identifier masked in round r is still masked in round r+1 with probability about p, hence about "
            "p<super>r</super> after r rounds, and convergence holds with probability 1. (ii) Every tenth "
            "incoming round carries the exact key list (anti-entropy), which bounds the delay deterministically. "
            "(iii) The exchange is now a genuine two-way push-pull, the filter is sized for p = 1%, and keys are "
            "versioned so that updates propagate. Proposition 3 and its proof have been revised accordingly "
            "(Section [X]). The simulator previously exchanged full catalogues and therefore did not exercise the "
            "Bloom path; it now implements the deployed protocol. Over 30 seeds with N = 1,000 and 500 catalogue "
            f"entries, a deterministic 1% filter leaves entries permanently missing in {nosalt['never']} of 30 "
            "runs (25 of 30 at N = 5,000), whereas the salted protocol with anti-entropy converges in all 30 "
            f"runs, in {f(salt_ae['conv']['mean']).replace(',', '.')} cycles (95% CI "
            f"[{f(salt_ae['conv']['lo']).replace(',', '.')}, {f(salt_ae['conv']['hi']).replace(',', '.')}]), "
            "as fast as full exchange (Table [X], Figure [Y]). Regarding φ, Algorithm 2 now treats the fan-out as "
            "a parameter and states that the deployed value is φ = 2. Using φ = ⌈log<sub>2</sub>N⌉ = 10 saves two "
            "cycles of convergence but multiplies steady-state traffic by 2.5, which, together with the energy "
            "campaign, motivates φ = 2; the large-scale experiments use this value consistently."
            .replace("⌈log<sub>2</sub>N⌉", "ceil(log<sub>2</sub>N)")),
          P("Response to Reviewer 2, comment 6", h2),
          P("We agree that a false positive can recur when the filter is rebuilt from the same catalogue. Missed "
            "entries are now recovered by two mechanisms: a fresh random salt in every round, which makes false "
            "positives independent across rounds, and a periodic anti-entropy round (one in ten) that exchanges "
            "the exact key list. As requested, we measured convergence and traffic with the Bloom-filter path "
            "enabled, in a simulator that now implements the deployed protocol (Section [X]). Over 30 seeds at "
            "N = 1,000, the salted protocol with anti-entropy reaches full convergence in all runs, in the same "
            f"number of cycles as full exchange, while transferring {f(ratio_conv, 1).replace(',', '.')}× less data "
            f"until convergence and {f(ratio_steady, 0)}× less per cycle in steady state. Without salt, entries "
            "remain permanently missing in two thirds of the runs. Under 20% stationary churn, the protocol still "
            "converges in all 30 runs. We also report the traffic cost of anti-entropy (about 7× the steady-state "
            "traffic of salted Bloom digests alone), which is the price of a deterministic bound on the delay."),
          ]

story += [P("6. Étape suivante", h1),
          P("Validation en mode événementiel (seconde partie de R2-7) : réécrire le gossip sous forme "
            "d'<font face='Courier'>EDProtocol</font> avec des latences aléatoires, puis vérifier que les "
            "conclusions sur la convergence (étape 1) et sur le churn (étape 2) restent valables sans propagation "
            "à l'intérieur d'un même cycle.")]


def on_page(c, d):
    c.saveState()
    c.setFont("Arial", 8)
    c.setFillColor(colors.HexColor("#777777"))
    c.drawString(2 * cm, 1.2 * cm, "MobiCloud — Simulation, étape 2 (gossip avec filtre de Bloom)")
    c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {d.page}")
    c.restoreState()


doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                        bottomMargin=2 * cm, title="MobiCloud — Simulation, étape 2", author="Nemiri")
doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
print(OUT)

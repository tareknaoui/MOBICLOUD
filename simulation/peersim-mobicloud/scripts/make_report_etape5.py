#!/usr/bin/env python3
"""Build the step-5 PDF report (baselines, R2-1) from results/baselines/metrics.json."""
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
M = json.loads((ROOT / "results" / "baselines" / "metrics.json").read_text(encoding="utf-8"))
A, IX = M["storage"], M["index"]
FIG = ROOT / "results" / "figures" / "etape5"
OUT = ROOT / "Rapport_Etape5_Comparaisons.pdf"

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
cell = ParagraphStyle("c", parent=base, fontSize=8.6, leading=10.5, alignment=0, spaceAfter=0)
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


def pct(m, d=2, ci=True):
    lo = max(m["lo"], 0)
    s = f(100 * m["mean"], d) + " %"
    return s + f" [{f(100 * lo, d)} ; {f(100 * m['hi'], d)}]" if ci else s


def cf(t): return f"<font face='Courier' size='8'>{t}</font>"


LAB = {"rep3": "Réplication ×3 (aléatoire)", "past": "PAST (réplication ×3, DHT)",
       "dhash": "DHash (codage 7 sur 14, DHT)", "rs42": "RS(4,2) fixe (aléatoire)",
       "mobi_oracle": "MobiCloud, score parfait", "mobi_hist": "MobiCloud, score observé",
       "mobi_noisy": "MobiCloud, score bruité saturant"}
MAIN = ["rep3", "past", "dhash", "rs42", "mobi_hist"]
HOP = 175.0
n_runs = sum(v["seeds"] for v in A.values()) * 7
C5 = A["bimodal-c05-n100"]


def lat(s, n=100):
    h = C5[s]["lookup_hops"]["mean"] if n == 100 else A[f"bimodal-c05-n{n}"][s]["lookup_hops"]["mean"]
    return (h * HOP if h else 0) + 2 * HOP


mh, r3, dh = C5["mobi_hist"], C5["rep3"], C5["dhash"]

story = [Spacer(1, 1.2 * cm),
         P("Simulation — Étape 5 : comparaison avec des références", title),
         P("Réponse à la remarque R2-1 · 1<super>er</super> décembre 2026 · Responsable : Nemiri", sub),
         Spacer(1, 0.5 * cm)]

story += [P("1. Contexte", h1),
          P("Texte du relecteur 2, remarque 1 :"),
          P("The paper presents several mechanisms (reliability-aware election, Bloom-filter gossip, and adaptive "
            "erasure coding) but does not sufficiently establish their benefit over existing mobile or peer-to-peer "
            "storage designs. Please strengthen the comparison with relevant baselines, including replication and at "
            "least one established mobile or P2P approach, using comparable assumptions and reporting operational "
            "costs such as availability, bandwidth, energy, and latency.", quote),
          P("Le relecteur demande donc : (1) une comparaison avec la <b>réplication</b> ; (2) avec <b>au moins une "
            "approche P2P établie</b> ; (3) <b>sous des hypothèses communes</b> ; (4) en chiffrant la "
            "<b>disponibilité</b>, la <b>bande passante</b>, l'<b>énergie</b> et la <b>latence</b>. La parité "
            "adaptative elle-même (cible 0,999, Poisson-binomiale) est déjà traitée dans le manuscrit pour R1-5 et "
            "R2-9 et n'est pas refaite ici : elle est seulement confrontée aux références.")]

story += [P("2. Ce qui a été fait", h1),
          P("Deux comparaisons, une par mécanisme concerné :"),
          B("<b>Stockage</b> (codage adaptatif et placement selon la fiabilité) : MobiCloud contre la réplication ×3, "
            "RS(4,2) fixe et deux systèmes P2P publiés reposant sur une DHT Chord, <b>PAST</b> (réplication sur les "
            "successeurs de la clé) et <b>DHash</b> (codage à effacement 7 sur 14 sur les successeurs). Simulation "
            "Monte-Carlo à temps discret, en Python."),
          B("<b>Index des blocs</b> (gossip Bloom) : le gossip de MobiCloud, mesuré à l'étape 2, contre la "
            "maintenance d'un anneau Chord, calculée à partir du protocole avec la même période et la même taille "
            "d'en-tête."),
          P("<b>Hypothèses communes.</b> Pour chaque graine, une seule trace de nœuds est générée (sessions en ligne "
            "et hors ligne, départs définitifs), puis rejouée à l'identique pour chaque approche : les écarts "
            "viennent uniquement de l'approche. Les paramètres sont les mêmes pour toutes :"),
          table(["Paramètre", "Valeur"], [
              ["Nœuds", "100 (et 30, 300 pour l'effet de taille)"],
              ["Disponibilité propre p<sub>i</sub> de chaque nœud", "uniforme 0,3–0,99 ; bimodale (70 % entre 0,85 et "
               "0,99, 30 % entre 0,2 et 0,5) ; Beta(5, 2). Disponibilité moyenne 0,64 à 0,75"],
              ["Sessions", "chaîne de Markov à deux états, session en ligne de 4 h en moyenne"],
              ["Départs définitifs", "1, 5 ou 10 % des nœuds par jour ; données perdues, remplacés par un nouveau nœud"],
              ["Détection d'une perte", "fragment injoignable depuis 12 h, puis reconstruit ailleurs ; une copie qui "
               "revient est réintégrée ou supprimée"],
              ["Fichiers", "2 par nœud, 4 Mo chacun ; capacité de 50 Mo par nœud"],
              ["Durée", "7 jours d'historique, puis 30 jours de mesure ; pas de 15 min"],
              ["Graines", f"30 par configuration ; 11 configurations ; {n_runs} simulations au total"],
          ], [5.2, 11.8]),
          Spacer(1, 0.3 * cm),
          table(["Approche", "Codage", "Placement", "Recherche d'un bloc"], [
              ["Réplication ×3", "3 copies (×3)", "aléatoire", "index local (gossip)"],
              ["PAST", "3 copies (×3)", "3 successeurs de la clé sur l'anneau", "DHT Chord, ½ log<sub>2</sub> N sauts"],
              ["DHash", "7 sur 14 (×2)", "14 successeurs de la clé", "DHT Chord, ½ log<sub>2</sub> N sauts"],
              ["RS(4,2) fixe", "4 + 2 (×1,5)", "aléatoire", "index local (gossip)"],
              ["MobiCloud", "4 + m, m adaptatif, ≤ ×3", "meilleurs scores", "index local (gossip)"],
          ], [3.0, 3.4, 5.4, 5.2]),
          P("MobiCloud reproduit exactement le code de l'application : m est le plus petit entier tel que la "
            "probabilité Poisson-binomiale d'avoir au moins 4 hôtes joignables parmi les 4 + m de meilleur score "
            "atteigne 0,999, avec m ≤ 8 (" + cf("ParityPolicy.kt") + "), et les fragments vont aux pairs de meilleur "
            "score (" + cf("SelectOptimalPeersUseCase.kt") + "). Le score est testé sous trois formes : la "
            "disponibilité observée (fraction du temps vu en ligne sur 7 jours, valeur de référence), le score "
            "parfait (la vraie disponibilité p<sub>i</sub>) et un score bruité qui sature à 1.")]

rows = []
for s in MAIN:
    m = C5[s]
    rows.append([LAB[s], pct(m["unavail"]), f(m["lost_pct"]["mean"], 2) + " %", f(m["overhead"]["mean"], 2),
                 f(m["traffic_mb_day"]["mean"], 2), f(m["tx_max_day"]["mean"], 1),
                 f(100 * m["load_top10"]["mean"], 0) + " %", f(lat(s), 0)])
story += [P("3. Résultats", h1), P("3.1 Scénario de référence : fiabilités bimodales, 5 % de départs par jour", h2),
          P(f"Avec {f(mh['overhead']['mean'])} fois la taille du fichier, MobiCloud a une indisponibilité de "
            f"{pct(mh['unavail'], 2, False)}, contre {pct(r3['unavail'], 2, False)} pour la réplication qui stocke 3 fois "
            f"le fichier, et {pct(dh['unavail'], 2, False)} pour DHash à ×2. DHash atteint cette disponibilité au prix "
            f"d'un trafic de réparation {f(dh['traffic_mb_day']['mean'] / mh['traffic_mb_day']['mean'], 1)} fois plus "
            "élevé, car chaque fragment reconstruit demande d'en télécharger 7. RS(4,2) fixe est hors course : deux "
            "fragments de parité ne suffisent pas avec des téléphones disponibles 75 % du temps en moyenne."),
          img("baselines_tradeoff.png", 15.5),
          P("<i>Figure 1 : indisponibilité en fonction du surcoût de stockage (moyenne sur 30 graines, IC95).</i>", sub),
          table(["Approche", "Indisponibilité [IC95]", "Perdus", "Stockage", "Trafic de réparation "
                 "(Mo par nœud et par jour)", "Émission max. d'un nœud (Mo/jour)", "Part des 10 % plus chargés",
                 "Latence (ms)"],
                rows, [3.1, 2.8, 1.5, 1.7, 2.0, 2.0, 1.9, 1.6], highlight=(5,)),
          P("<i>Tableau 1 : bimodale, 5 % de départs par jour, 100 nœuds. Perdus : fichiers perdus définitivement ; "
            "stockage en multiple de la taille du fichier ; latence : recherche du bloc plus un aller-retour vers "
            "l'hôte, 175 ms par saut (latences de l'étape 3).</i>", sub)]

dists = [("uniform", "Uniforme"), ("bimodal", "Bimodale"), ("beta", "Beta(5,2)")]
rows = []
for d, dl in dists:
    for c in (1, 5, 10):
        M_ = A[f"{d}-c{c:02d}-n100"]
        rows.append([dl, f"{c} %"] + [pct(M_[s]["unavail"], 2, False) for s in MAIN])
story += [P("3.2 Effet du churn et de la distribution des fiabilités", h2),
          P("La figure 2 et le tableau 2 donnent l'indisponibilité pour les 9 combinaisons. À 1 % de départs par "
            "jour, MobiCloud est la meilleure approche dans deux distributions sur trois et proche de la cible "
            "0,999 dans toutes, avec 25 à 40 % de stockage en moins que la réplication. À 5 %, il reste meilleur "
            "que la réplication et PAST partout. <b>À 10 %, l'avantage disparaît</b> : la cible n'est plus tenue, "
            "MobiCloud passe derrière la réplication et PAST avec la distribution bimodale et perd des fichiers "
            "dans quelques graines ; DHash est alors le plus disponible. DHash souffre en revanche quand beaucoup "
            "de nœuds sont peu fiables : avec la distribution uniforme, il est moins disponible que la réplication "
            "à tous les niveaux de churn, car il lui faut 7 fragments joignables sur 14."),
          img("baselines_churn.png", 15.5),
          P("<i>Figure 2 : indisponibilité selon le taux de départs définitifs, distribution bimodale (IC95).</i>", sub),
          table(["Distribution", "Départs / jour"] + [LAB[s].split(" (")[0] for s in MAIN], rows,
                [2.2, 1.8, 2.6, 2.6, 2.6, 2.6, 2.6]),
          P("<i>Tableau 2 : indisponibilité moyenne (30 graines). « MobiCloud » : score observé.</i>", sub),
          P("<b>Pourquoi MobiCloud se dégrade sous fort churn.</b> La formule de " + cf("ParityPolicy") + " suppose des "
            "hôtes indépendants et une disponibilité stationnaire : elle ignore les départs définitifs et le délai "
            "de 12 h avant réparation. De plus, tous les fichiers vont aux mêmes pairs fiables (les 10 % les plus "
            "chargés portent environ un tiers des données, contre un cinquième en placement aléatoire), si bien que "
            "le départ d'un seul de ces pairs touche des dizaines de fichiers à la fois. Le score parfait fait même "
            "moins bien que le score observé, parce qu'il est plus optimiste et conduit à moins de parité. La "
            "cible 0,999 est donc atteinte sous faible churn, mais sous-estimée quand les départs sont "
            "fréquents.")]

rows = []
for s in MAIN:
    m = C5[s]
    rows.append([LAB[s], f(m["traffic_mb_day"]["mean"], 2), f(m["migr_mb_day"]["mean"], 2),
                 f(m["tx_mean_day"]["mean"], 2), f(m["tx_max_day"]["mean"], 1)])
story += [P("3.3 Bande passante et énergie", h2),
          P("Le trafic de réparation est la principale dépense radio liée au stockage. MobiCloud consomme presque "
            f"deux fois plus que la réplication ({f(mh['traffic_mb_day']['mean'])} contre {f(r3['traffic_mb_day']['mean'])} Mo par "
            "nœud et par jour), parce que reconstruire un fragment demande d'en télécharger 4. Il consomme un peu moins "
            "que PAST, dont le trafic est gonflé par les migrations imposées par la DHT à chaque arrivée de nœud, et "
            f"{f(dh['traffic_mb_day']['mean'] / mh['traffic_mb_day']['mean'], 1)} fois moins que DHash. En revanche, la "
            "charge n'est pas répartie : le pair le plus sollicité émet environ 4 fois plus que dans la réplication, "
            "et ce sont les téléphones les plus fiables qui portent cette charge. Avec le modèle d'énergie de "
            "l'étape 4 (coût proportionnel au trafic), l'énergie suit ce trafic : même ordre que les colonnes du "
            "tableau 3."),
          img("baselines_traffic.png", 15.5),
          P("<i>Figure 3 : trafic de réparation selon le taux de départs, distribution bimodale.</i>", sub),
          table(["Approche", "Trafic total (Mo/nœud/jour)", "dont migrations DHT", "Émission moyenne par nœud "
                 "(Mo/jour)", "Émission du nœud le plus chargé (Mo/jour)"], rows, [4.2, 3.2, 2.8, 3.4, 3.4],
                highlight=(5,)),
          P("<i>Tableau 3 : bimodale, 5 % de départs par jour.</i>", sub)]

rows = []
for n in (30, 100, 300):
    M_ = A[f"bimodal-c05-n{n}"]
    rows.append([str(n)] + [pct(M_[s]["unavail"], 2, False) for s in ("rep3", "dhash", "mobi_hist")]
                + [f(M_["mobi_hist"]["overhead"]["mean"], 2), f(lat("past", n), 0)])
story += [KeepTogether([P("3.4 Taille du cluster", h2),
          P("Le classement ne dépend pas de la taille du groupe de nœuds : de 30 à 300 nœuds, MobiCloud reste à peu "
            "près au niveau de DHash et devant la réplication, avec le même surcoût. Seule la latence des approches "
            "DHT augmente avec la taille (½ log<sub>2</sub> N sauts)."),
          table(["Nœuds", "Réplication ×3", "DHash", "MobiCloud", "Stockage MobiCloud (×)",
                 "Latence DHT (ms)"], rows, [1.6, 2.8, 2.8, 2.8, 3.2, 3.0]),
          P("<i>Tableau 4 : indisponibilité, bimodale, 5 % de départs par jour.</i>", sub)])]

rows = []
for n in ("100", "1000", "5000"):
    b = IX[n]
    rows.append([f"{int(n):,}".replace(",", " "), f(b["gossip_msgs"], 1), f(b["gossip_bytes"] / 1000, 1),
                 f(b["chord_msgs"], 1), f(b["chord_bytes"] / 1000, 1), f(b["lookup_msgs"], 1), f(b["lookup_ms"], 0)])
b1 = IX["1000"]
story += [P("3.5 Index des blocs : gossip Bloom contre DHT Chord", h2),
          P("MobiCloud réplique l'index des blocs sur chaque nœud par gossip ; une DHT le répartit et le consulte "
            "par une recherche. Par nœud et par période de 2 s, en régime stabilisé :"),
          table(["N", "Gossip : messages", "Gossip : Ko", "Chord : messages", "Chord : Ko",
                 "Chord : messages par recherche", "Chord : latence d'une recherche (ms)"],
                rows, [1.6, 2.2, 2.0, 2.2, 2.0, 3.4, 3.6]),
          P("<i>Tableau 5 : gossip mesuré à l'étape 2 (Bloom salé + anti-entropie, 500 entrées) ; un message par "
            "échange en régime stabilisé, trois lors de l'anti-entropie (un échange sur dix). Chord : stabilize, "
            "notify, check_predecessor et une entrée de fix_fingers par période, 150 octets par message.</i>", sub),
          img("index_cost.png", 15),
          P("<i>Figure 4 : coût de maintenance de l'index par nœud et par période.</i>", sub),
          P(f"Le gossip envoie <b>{f(b1['chord_msgs'] / b1['gossip_msgs'], 1)} fois moins de messages</b> que Chord, mais "
            f"<b>{f(b1['gossip_bytes'] / b1['chord_bytes'], 1)} fois plus d'octets</b>, surtout à cause de l'anti-entropie "
            "qui échange la liste complète des clés. En échange, une recherche est locale (0 saut) au lieu de "
            f"{f(b1['hops'], 1)} sauts, soit environ {f(b1['lookup_ms'], 0)} ms pour N = 1 000, et l'index reste "
            "consultable sans réseau. En octets, Chord reste moins cher tant qu'il y a moins de "
            f"{f(b1['lookups_to_match_bytes'], 0)} recherches par nœud et par période, ce qui couvre tous les usages "
            "réalistes. En énergie, le résultat dépend du modèle : si l'envoi d'un message coûte autant que "
            f"l'envoi d'environ {f(b1['msg_equiv_bytes'] / 1000, 1)} Ko de données, les deux approches s'équilibrent ; "
            "au-delà (coût fixe par message dominant, cas fréquent pour de petits messages radio), le gossip est "
            "moins coûteux. Cette valeur sera à confronter aux mesures sur téléphone.")]

rows = []
for s in ("mobi_hist", "mobi_oracle", "mobi_noisy"):
    m = C5[s]
    rows.append([LAB[s], f(m["overhead"]["mean"], 2), pct(m["unavail"], 2, False), f(m["lost_pct"]["mean"], 1) + " %",
                 f"{m['lost_seeds']}/30"])
story += [KeepTogether([P("3.6 Le score de fiabilité est décisif", h2),
          P(cf("ParityPolicy") + " traite le score comme une probabilité d'être joignable. Si le score sature à 1, "
            "la politique conclut qu'un hôte ne tombe jamais et choisit m = 1. Le score actuel de l'application "
            "(0,4 × batterie + 0,4 × durée depuis le démarrage + 0,2 × réseau) vaut exactement 1 pour un téléphone "
            "chargé, en Wi-Fi et allumé depuis 24 h. Le cas « score bruité saturant » montre la conséquence : "
            "une parité minimale et des pertes massives."),
          table(["Score donné à ParityPolicy", "Stockage (×)", "Indisponibilité", "Fichiers perdus",
                 "Graines avec pertes"], rows, [5.4, 2.2, 3.0, 3.0, 3.4], highlight=(1,)),
          P("<i>Tableau 6 : bimodale, 5 % de départs par jour.</i>", sub)]),
          P("<b>Recommandation pour le code et l'article</b> : alimenter " + cf("ParityPolicy") + " avec une "
            "disponibilité observée (fraction du temps où le pair a été joignable), bornée strictement sous 1, et "
            "non avec le score composite actuel ; et ajouter une marge pour le churn (par exemple la probabilité "
            "qu'un hôte parte pendant le délai de réparation). Ces deux changements ne sont pas faits ici.")]

story += [P("4. Constats", h1),
          B("<b>Contre la réplication</b> : sous un churn faible à modéré (1 à 5 % de départs par jour), MobiCloud "
            "est plus disponible que la réplication ×3 avec 25 à 40 % de stockage en moins, pour un trafic de "
            "réparation 1,1 à 2,4 fois plus élevé. Sous fort churn (10 %), l'avantage disparaît avec la "
            "distribution bimodale."),
          B("<b>Contre les approches P2P établies</b> : MobiCloud fait mieux que PAST sauf à 10 % de départs "
            "avec la distribution bimodale. Sous churn faible ou modéré, il est au moins aussi disponible que DHash "
            "(nettement plus avec les distributions uniforme et Beta), avec un stockage proche, 3 à 10 fois moins de "
            "trafic de réparation et des recherches locales au lieu de 3 à 6 sauts. DHash est plus robuste sous fort "
            "churn quand la plupart des nœuds sont fiables (distribution bimodale)."),
          B("<b>Parité fixe</b> : RS(4,2) n'atteint jamais une disponibilité acceptable, ce qui justifie la parité "
            "adaptative."),
          B("<b>Index</b> : le gossip envoie 4 à 5 fois moins de messages qu'une DHT Chord mais 6 à 7 fois plus "
            "d'octets ; il offre des recherches locales et un index consultable hors ligne."),
          B("<b>Limites de MobiCloud révélées par la comparaison</b> : la cible 0,999 n'est tenue que sous "
            "faible churn (1 % de départs par jour), la charge se concentre sur les pairs fiables, et un score saturant est dangereux. Ces limites "
            "doivent apparaître dans l'article."),
          P("<b>Ce qui n'est pas comparé</b> : l'élection du super-pair n'est pas confrontée à un autre algorithme "
            "publié (son coût et sa réélection sont mesurés à l'étape 3) ; aucune approche mobile spécifique "
            "(par exemple fondée sur un cloud de proximité) n'est simulée ; le coût de Chord est calculé à partir "
            "du protocole et non simulé, et ne compte ni les échecs de recherche sous churn ni le stockage des "
            "métadonnées dans la DHT ; les disponibilités sont indépendantes d'un nœud à l'autre (pas de pannes "
            "corrélées, par exemple une coupure Wi-Fi commune). Tous ces résultats sont <b>simulés</b>.")]

story += [P("5. Réponse au relecteur (R2-1)", h1),
          P("Texte proposé pour la lettre de réponse et pour l'article :"),
          P("<i>We added a comparison with four baselines under common assumptions: random 3-way replication, "
            "fixed RS(4,2), and two established DHT-based P2P storage designs, PAST (replication on the key's "
            "successors) and DHash (7-of-14 erasure coding on the successors). All schemes are replayed on the "
            "same node traces (heterogeneous availability, permanent departures of 1–10 % of the nodes per day, "
            "12 h repair timeout, 30 seeds per setting), and we report unavailability, file loss, storage "
            "overhead, repair bandwidth, per-node transmit load (energy) and lookup latency. With churn up to "
            "5 % per day, MobiCloud's adaptive parity is more available than 3-way replication while storing "
            "25–40 % less (at 1.1–2.4× the repair traffic), is at least as available as DHash with 3–10× less repair traffic, and needs no "
            "multi-hop lookup. The 0.999 target is met only at low churn (1 % per day); it is missed at higher churn, and under "
            "10 % daily departures MobiCloud loses its advantage over replication, because the Poisson-binomial "
            "model ignores permanent departures during the repair window and reliability-aware placement "
            "concentrates fragments on the same hosts; DHash is then more robust when most nodes are reliable, "
            "but less available than replication when many nodes are unreliable. We also compared the Bloom-filter "
            "gossip index with Chord maintenance: it sends 4–5× fewer messages but 6–7× more bytes, in exchange for "
            "local lookups. Finally, the comparison shows that the parity policy must be fed an observed "
            "availability estimate bounded below 1: a saturating composite score leads to minimal parity and "
            "data loss. These limitations are now stated in the paper; all results are labelled Simulated.</i>",
            eng)]

story += [P("6. Fichiers", h1),
          P("Tous les chemins sont relatifs au dossier <font face='Courier'>simulation/peersim-mobicloud</font> du "
            "dépôt GitHub (branche <font face='Courier'>main</font>)."),
          table(["Fichier", "Rôle"], [
              [cf("scripts/baselines_sim.py"), "Simulateur : génère la trace commune des nœuds pour une graine et "
               "y rejoue les 7 approches (réplication, PAST, DHash, RS(4,2), MobiCloud avec trois scores)."],
              [cf("scripts/run_baselines.py"), "Lance les 11 configurations sur 30 graines et écrit "
               f"{cf('results/baselines/&lt;config&gt;/seed-NN.json')}."],
              [cf("scripts/analyze_baselines.py"), "Calcule les moyennes et IC95, le coût de l'index (à partir de "
               f"{cf('results/bloom/metrics.json')}), écrit {cf('results/baselines/metrics.json')}, les figures du "
               f"rapport ({cf('results/figures/etape5/')}) et celles de l'article ({cf('paper_figures/')})."],
              [cf("scripts/make_report_etape5.py"), f"Produit ce rapport ({cf('Rapport_Etape5_Comparaisons.pdf')})."],
          ], [5.6, 11.4]),
          Spacer(1, 0.3 * cm),
          P("<b>Noms des configurations</b> : " + cf("bimodal-c05-n100") + " = distribution bimodale, 5 % de départs "
            "par jour, 100 nœuds. Les paramètres communs (durée, délai de 12 h, capacité, taille des fichiers) sont "
            "en tête de " + cf("baselines_sim.py") + "."),
          P("<b>Figures pour l'article</b> (8 pouces, PDF vectoriel, sans titre interne) : "
            + cf("fig_baselines_tradeoff.pdf") + ", " + cf("fig_baselines_churn.pdf") + ", "
            + cf("fig_baselines_traffic.pdf") + " et " + cf("fig_index_cost.pdf") + ".")]

story += [KeepTogether([P("7. Étape suivante", h1),
          P("Rotation du super-pair (R2-3) : ajouter au simulateur le retrait souple du code actuel et mesurer la "
            "répartition du rôle de coordinateur. En parallèle, si les co-auteurs le souhaitent, corriger "
            + cf("ParityPolicy") + " selon la recommandation de la section 3.6 et relancer cette étape.")])]


def on_page(c, d):
    c.saveState()
    c.setFont("Arial", 8)
    c.setFillColor(colors.HexColor("#777777"))
    c.drawString(2 * cm, 1.2 * cm, "MobiCloud — Simulation, étape 5 (comparaison avec des références)")
    c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {d.page}")
    c.restoreState()


doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                        bottomMargin=2 * cm, title="MobiCloud — Simulation, étape 5", author="Nemiri")
doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
print(OUT)

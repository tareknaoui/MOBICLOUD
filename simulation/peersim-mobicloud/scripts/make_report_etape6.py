#!/usr/bin/env python3
"""Build the step-6 PDF report (super-peer rotation, R2-3) from results/rotation/metrics.json."""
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
M = json.loads((ROOT / "results" / "rotation" / "metrics.json").read_text(encoding="utf-8"))
A = M
FIG = ROOT / "results" / "figures" / "etape6"
OUT = ROOT / "Rapport_Etape6_Rotation.pdf"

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




def ci(m, d=2):
    hi = min(m["hi"], 1.0) if d == 3 else m["hi"]
    return f"{f(m['mean'], d)} [{f(m['lo'], d)} ; {f(hi, d)}]"


LAB = {"none": "Sans rotation", "naive": "Mandat naïf (sans retrait)",
       "cooldown": "Ancien cooldown strict (5 min)", "soft": "Règle actuelle (retrait souple)"}
POL = ["none", "naive", "cooldown", "soft"]
ENVS = ("stable", "realistic", "volatile")
n_runs = sum(v["seeds"] for v in A.values()) * 4


def g(cfg, p, k):
    return A[cfg][p][k]


R5 = "realistic-n5-x3"
reel_naive = [g(f"{e}-n{n}-x3", "naive", "reelect_rate")["mean"] for e in ENVS for n in (3, 5, 10)]
reel_soft = [g(f"{e}-n{n}-x3", "soft", "reelect_rate")["mean"] for e in ENVS for n in (3, 5, 10)]
jain3 = [g(f"{e}-n3-x3", "soft", "jain")["mean"] for e in ENVS]

story = [Spacer(1, 1.2 * cm),
         P("Simulation — Étape 6 : rotation du super-pair", title),
         P("Réponse à la remarque R2-3 · 1<super>er</super> décembre 2026 · Responsable : Nemiri", sub),
         Spacer(1, 0.5 * cm)]

story += [P("1. Contexte", h1),
          P("Texte du relecteur 2, remarque 3 :"),
          P("The bounded rotating mandate does not appear to guarantee rotation: after lease expiry, the same "
            "highest-scoring node can be re-elected immediately, as the score need not have changed. Please explain "
            "what mechanism prevents repeated election of the outgoing coordinator, and evaluate the resulting "
            "distribution of coordinator duty under realistic, changing battery and link conditions.", quote),
          P("Le relecteur demande deux choses : <b>expliquer le mécanisme</b> qui empêche la réélection immédiate du "
            "super-pair sortant, et <b>évaluer la répartition du rôle</b> de coordinateur quand la batterie et les "
            "liens changent.")]

story += [P("2. Le mécanisme (code actuel)", h1),
          P("La règle est dans " + cf("MandateRotationPolicy.kt") + " (commit " + cf("4c4b812") + ") :"),
          B("<b>Mandat de 30 min.</b> À son expiration, le super-pair n'abdique que si au moins un autre membre du "
            "cluster est actif ; sinon il renouvelle son mandat. Cela supprime le bug de l'ancienne version, où un "
            "super-pair seul abdiquait et laissait le cluster sans coordinateur."),
          B("<b>Retrait souple de 2 mandats (60 min).</b> Pendant ce retrait, le sortant ne répond pas ALIVE aux "
            "messages ELECTION et retarde sa propre candidature de 20 s, soit plus que la durée d'une élection "
            "normale (6 s + 8 s). Tant qu'un autre candidat existe, ce candidat gagne : le sortant ne peut donc pas "
            "être réélu, <b>même si son score est resté le plus élevé</b>. S'il est seul, il reprend le rôle "
            "après 20 s : le cluster ne reste jamais sans coordinateur."),
          B("<b>Deux mandats</b> plutôt qu'un : avec un seul, le rôle alternerait entre les deux meilleurs scores. "
            "Avec deux, il passe par au moins trois nœuds quand le cluster en compte assez.")]

story += [P("3. Ce qui a été fait", h1),
          P("Simulation à temps discret (pas de 5 s, 3 jours) d'un cluster de téléphones dont la batterie et les "
            "liens changent. Pour chaque graine, l'environnement (sessions réseau, recharges, redémarrages) est "
            "généré une fois puis rejoué pour chaque politique ; seule la batterie dépend de qui est super-pair."),
          table(["Élément", "Modèle"], [
              ["Taille du cluster", "3 nœuds (valeur déployée : " + cf("MAX_CLUSTER_SIZE = 3") + "), 5 et 10"],
              ["Batterie", "consommation propre de 2 à 6 %/h selon le téléphone, plus 3 %/h quand il est super-pair "
               "(8 %/h dans le cas « batterie sous stress ») ; recharge de nuit (6 à 9 h) et recharges aléatoires "
               "dans la journée ; à 0 % le téléphone s'éteint jusqu'à la recharge"],
              ["Liens", "Wi-Fi, 4G ou coupure, durées moyennes selon l'environnement : stable (Wi-Fi 6 h, coupure "
               "5 min), réaliste (Wi-Fi 2 h, 4G 1,5 h, coupure 15 min), instable (40 min, 40 min, 20 min)"],
              ["Redémarrages", "environ un tous les 4 jours ; l'uptime repart de 0"],
              ["Score", "0,4 × batterie + 0,4 × uptime (plafonné à 24 h) + 0,2 × réseau, recalculé toutes les "
               "30 s, comme dans " + cf("ReliabilityScoreProviderImpl.kt")],
              ["Élection", "Bully sur le score, 15 s ; panne du super-pair détectée après 120 s "
               "(" + cf("SP_TIMEOUT_MS") + ")"],
              ["Graines", f"30 par configuration ; 11 configurations ; {n_runs} simulations"],
          ], [3.4, 13.6]),
          Spacer(1, 0.3 * cm),
          P("Quatre politiques sont comparées sur les mêmes environnements :"),
          table(["Politique", "À l'expiration du mandat"], [
              [LAB["none"], "pas de mandat : le super-pair reste jusqu'à ce qu'il se déconnecte"],
              [LAB["naive"], "il abdique et une élection a lieu aussitôt ; il est candidat comme les autres "
               "(cas décrit par le relecteur)"],
              [LAB["cooldown"], "il abdique même s'il est seul, puis ne peut plus se présenter pendant 5 min "
               "(version désactivée avant le commit 4c4b812)"],
              [LAB["soft"], "rotation seulement si un successeur est actif, puis retrait souple de 2 mandats"],
          ], [5.0, 12.0])]

story += [P("4. Résultats", h1), P("4.1 Réélection du super-pair sortant", h2),
          P(f"Le relecteur a raison pour un mandat naïf : le sortant est réélu dans <b>{f(100 * min(reel_naive), 0)} à "
            f"{f(100 * max(reel_naive), 0)} %</b> des fins de mandat, parce que son score n'a pas changé. Avec la "
            f"règle actuelle, ce taux tombe à <b>{f(100 * min(reel_soft), 1)} à {f(100 * max(reel_soft), 1)} %</b> : "
            "les seuls cas sont ceux où le sortant se retrouve seul en ligne pendant l'élection et reprend alors le "
            "rôle après 20 s, comme prévu."),
          img("rotation_reelect.png", 15),
          P("<i>Figure 1 : part des fins de mandat où le sortant est réélu, cluster de 5 nœuds (IC95).</i>", sub)]

rows = []
for n in (3, 5, 10):
    for p in POL:
        m = A[f"realistic-n{n}-x3"][p]
        rows.append([str(n), LAB[p], ci(m["jain"], 3), f(100 * m["max_share"]["mean"], 0) + " %",
                     f(100 / n, 0) + " %", f(m["distinct_per_day"]["mean"], 1)])
story += [P("4.2 Répartition du rôle", h2),
          P("La figure 2 montre une journée type dans un cluster de 5 nœuds. Sans rotation, un téléphone garde le "
            "rôle pendant des heures. Avec le mandat naïf, le même nœud revient souvent. L'ancien cooldown de "
            "5 min fait alterner le rôle entre les deux meilleurs scores. La règle actuelle le fait passer par les "
            "5 téléphones."),
          img("rotation_timeline.png", 16),
          P("<i>Figure 2 : super-pair au cours d'une journée, cluster de 5 nœuds, liens réalistes (graine 1). "
            "Chaque couleur est un téléphone.</i>", sub),
          P("L'indice de Jain mesure l'équité : 1 si chaque nœud a la même part du rôle, 1/n si un seul nœud a tout. "
            f"Dans le cluster déployé (3 nœuds), la règle actuelle atteint <b>{f(min(jain3), 3)} à {f(max(jain3), 3)}"
            "</b> : chaque téléphone porte un tiers du rôle. L'équité baisse quand le cluster grandit, car un retrait "
            "de 2 mandats n'écarte que les 2 derniers super-pairs : à 10 nœuds, les téléphones les mieux notés "
            "restent favorisés (17 % du rôle pour le premier, contre 10 % pour une répartition parfaite). La règle "
            "actuelle reste la plus équitable dans toutes les tailles."),
          img("rotation_fairness.png", 15),
          P("<i>Figure 3 : équité du rôle selon la taille du cluster, liens réalistes (IC95).</i>", sub),
          table(["Nœuds", "Politique", "Indice de Jain [IC95]", "Part du plus sollicité", "Part équitable",
                 "Super-pairs différents par jour"], rows, [1.6, 4.5, 3.6, 2.3, 2.0, 3.0],
                highlight=(4, 8, 12)),
          P("<i>Tableau 1 : liens réalistes, 3 %/h de consommation supplémentaire pour le super-pair.</i>", sub)]

rows = []
for e, el in (("stable", "Stables"), ("realistic", "Réalistes"), ("volatile", "Instables")):
    for p in ("naive", "cooldown", "soft"):
        m = A[f"{e}-n5-x3"][p]
        rows.append([el, LAB[p], f(m["jain"]["mean"], 3), f(100 * m["reelect_rate"]["mean"], 1) + " %",
                     f(100 * m["no_sp"]["mean"], 2) + " %"])
story += [KeepTogether([P("4.3 Effet des conditions de lien", h2),
          P("Plus les liens sont instables, plus les déconnexions redistribuent le rôle d'elles-mêmes : même le "
            "mandat naïf devient plus équitable. La règle actuelle reste la meilleure dans les trois "
            "environnements, et le temps sans coordinateur dépend surtout de l'instabilité des liens, pas de la "
            "politique."),
          table(["Liens", "Politique", "Indice de Jain", "Réélection du sortant", "Temps sans super-pair"], rows,
                [2.2, 5.6, 2.8, 3.2, 3.2], highlight=(3, 6, 9)),
          P("<i>Tableau 2 : cluster de 5 nœuds.</i>", sub)])]

rows = []
for x in (3, 8):
    for p in POL:
        m = A[f"realistic-n3-x{x}"][p]
        rows.append([f"{x} %/h", LAB[p], f(m["sp_mean_battery"]["mean"], 0) + " %",
                     f(100 * m["lowbat_share"]["mean"], 2) + " %", f(m["sp_deaths"]["mean"], 2)])
s8 = A["realistic-n3-x8"]
story += [KeepTogether([P("4.4 Effet de la batterie", h2),
          P("Le score contient la batterie (40 %), donc le rôle va en priorité aux téléphones chargés : avec la "
            f"règle actuelle, la batterie moyenne du super-pair reste de {f(s8['soft']['sp_mean_battery']['mean'], 0)} % "
            "même quand le rôle consomme 8 %/h. La rotation a un coût : en imposant l'alternance, elle donne parfois "
            "le rôle à un téléphone moins chargé que le sortant. Sous forte consommation, le super-pair passe "
            f"{f(100 * s8['soft']['lowbat_share']['mean'], 1)} % de son temps sous 20 % de batterie, contre "
            f"{f(100 * s8['naive']['lowbat_share']['mean'], 1)} % avec le mandat naïf, et on compte "
            f"{f(s8['soft']['sp_deaths']['mean'], 2)} extinction de super-pair en 3 jours, contre "
            f"{f(s8['naive']['sp_deaths']['mean'], 2)}. Sans rotation, ce chiffre monte à "
            f"{f(s8['none']['sp_deaths']['mean'], 2)}, car le même téléphone s'épuise."),
          table(["Surcoût du rôle", "Politique", "Batterie moyenne du super-pair",
                 "Temps du super-pair sous 20 %", "Extinctions du super-pair (3 jours)"], rows,
                [2.8, 5.2, 3.0, 3.0, 3.0], highlight=(4, 8)),
          P("<i>Tableau 3 : cluster de 3 nœuds, liens réalistes.</i>", sub)])]

m5 = A[R5]
story += [P("4.5 Coût de la rotation", h2),
          P(f"La rotation ajoute environ {f(m5['soft']['elections_per_h']['mean'], 1)} élections par heure (une par "
            f"mandat), contre {f(m5['none']['elections_per_h']['mean'], 1)} sans rotation. Chaque abdication est "
            "annoncée aux membres, qui lancent l'élection sans attendre le délai de 120 s : le temps sans "
            f"coordinateur passe de {f(100 * m5['none']['no_sp']['mean'], 2)} % à "
            f"{f(100 * m5['soft']['no_sp']['mean'], 2)} % du temps, soit environ 15 s toutes les 30 min.")]

story += [P("5. Constats", h1),
          B("<b>Le relecteur avait raison pour un mandat naïf</b> : sans mécanisme supplémentaire, le sortant est "
            f"réélu dans {f(100 * min(reel_naive), 0)} à {f(100 * max(reel_naive), 0)} % des cas."),
          B("<b>Le retrait souple empêche cette réélection</b> "
            f"({f(100 * min(reel_soft), 0)} à {f(100 * max(reel_soft), 0)} %, uniquement quand le sortant est seul) "
            "sans jamais laisser le cluster sans coordinateur."),
          B("<b>Répartition</b> : dans le cluster déployé de 3 nœuds, chaque téléphone porte un tiers du rôle "
            f"(indice de Jain ≥ {f(min(jain3), 3)} quelles que soient les conditions de lien). Dans des clusters plus "
            "grands, la répartition reste la plus équitable des politiques testées, mais favorise les téléphones les "
            "mieux notés."),
          B("<b>Batterie</b> : le rôle va surtout aux téléphones chargés, mais imposer l'alternance le donne parfois "
            "à un téléphone moins chargé ; sous forte consommation, cela coûte un peu plus d'extinctions de "
            "super-pair que le mandat naïf, et moins que l'absence de rotation."),
          B("<b>Coût</b> : environ 2 élections par heure et 0,8 % de temps sans coordinateur en plus."),
          P("<b>Limites</b> : simulation et non mesure ; consommation du rôle de super-pair postulée (3 et 8 %/h) ; "
            "l'élection est modélisée à l'échelle de la seconde, sans pertes de messages (la robustesse de Bully aux "
            "délais et aux pertes est étudiée à l'étape 3) ; les membres et le super-pair restent dans le même "
            "cluster (pas de migration entre clusters).")]

story += [P("6. Réponse au relecteur (R2-3)", h1),
          P("Texte proposé pour la lettre de réponse et pour l'article :"),
          P("<i>We agree that a plain lease does not guarantee rotation: in our simulation, the outgoing coordinator "
            f"is re-elected at {100 * min(reel_naive):.0f}–{100 * max(reel_naive):.0f} % of lease expiries when it "
            "simply stands again. The implementation now uses a soft yield. At lease expiry (30 min) the "
            "coordinator abdicates only if another member is active, otherwise it renews its lease. After "
            "abdicating, it enters a yield period of two leases during which it does not answer ELECTION messages "
            "and delays its own candidacy by 20 s, longer than a normal election, so any other candidate wins first; "
            "if it is alone, it resumes the role after 20 s. We evaluated the resulting duty distribution in a "
            "simulation with heterogeneous battery drain, nightly and opportunistic charging, Wi-Fi/cellular/offline "
            "link changes and reboots, using the same reliability score as the application (30 seeds, 3 days, "
            "clusters of 3, 5 and 10 phones). The outgoing coordinator is re-elected at "
            f"{100 * min(reel_soft):.1f}–{100 * max(reel_soft):.1f} % of expiries (only when it is alone). In the "
            f"deployed 3-phone clusters, each phone carries one third of the duty (Jain index {min(jain3):.3f}–"
            f"{max(jain3):.3f}); in larger clusters the rule remains the fairest of the policies tested but still "
            "favours the best-scored phones. The cost is about two elections per hour and 0.8 % more time without "
            "a coordinator.</i>", eng)]

story += [P("7. Fichiers", h1),
          P("Tous les chemins sont relatifs au dossier <font face='Courier'>simulation/peersim-mobicloud</font> du "
            "dépôt GitHub (branche <font face='Courier'>main</font>)."),
          table(["Fichier", "Rôle"], [
              [cf("scripts/rotation_sim.py"), "Simulateur : génère l'environnement d'une graine (liens, recharges, "
               "redémarrages) et y rejoue les 4 politiques ; constantes de l'application en tête du fichier."],
              [cf("scripts/run_rotation.py"), "Lance les 11 configurations sur 30 graines et écrit "
               f"{cf('results/rotation/&lt;config&gt;/seed-NN.json')}."],
              [cf("scripts/analyze_rotation.py"), f"Calcule les moyennes et IC95, écrit {cf('results/rotation/metrics.json')}, "
               f"les figures du rapport ({cf('results/figures/etape6/')}) et celles de l'article ({cf('paper_figures/')})."],
              [cf("scripts/make_report_etape6.py"), f"Produit ce rapport ({cf('Rapport_Etape6_Rotation.pdf')})."],
          ], [5.6, 11.4]),
          Spacer(1, 0.3 * cm),
          P("<b>Noms des configurations</b> : " + cf("realistic-n5-x3") + " = liens réalistes, 5 nœuds, 3 %/h de "
            "consommation supplémentaire pour le super-pair."),
          P("<b>Figures pour l'article</b> (8 pouces, PDF vectoriel, sans titre interne) : "
            + cf("fig_rotation_timeline.pdf") + ", " + cf("fig_rotation_fairness.pdf") + " et "
            + cf("fig_rotation_reelect.pdf") + ".")]

story += [KeepTogether([P("8. Étape suivante", h1),
          P("Topologie réelle (R2-13) : modéliser des clusters de taille bornée (3 nœuds), un super-pair par cluster "
            "et le relais comme nœud à capacité limitée, et corriger la couverture de 67 % observée à l'étape 3.")])]


def on_page(c, d):
    c.saveState()
    c.setFont("Arial", 8)
    c.setFillColor(colors.HexColor("#777777"))
    c.drawString(2 * cm, 1.2 * cm, "MobiCloud — Simulation, étape 6 (rotation du super-pair)")
    c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {d.page}")
    c.restoreState()


doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                        bottomMargin=2 * cm, title="MobiCloud — Simulation, étape 6", author="Nemiri")
doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
print(OUT)

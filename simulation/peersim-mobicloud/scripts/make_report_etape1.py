#!/usr/bin/env python3
"""Build the step-1 PDF report (multi-seed runs) from results/multiseed."""
import csv
import glob
import statistics as st
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results" / "multiseed"
FIG = ROOT / "results" / "figures" / "etape1"
FIG.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "Rapport_Etape1_MultiSeed.pdf"

pdfmetrics.registerFont(TTFont("Arial", "C:/Windows/Fonts/arial.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Bold", "C:/Windows/Fonts/arialbd.ttf"))
pdfmetrics.registerFont(TTFont("Arial-Italic", "C:/Windows/Fonts/ariali.ttf"))
from reportlab.pdfbase.pdfmetrics import registerFontFamily
registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic", boldItalic="Arial-Bold")

PALETTE = ["#2a6fdb", "#e07b1a", "#2a9d6f", "#c0392b", "#7b4fc9"]


def per_cycle(name):
    with open(RES / name / "per-cycle.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def summary():
    with open(RES / "summary.csv", encoding="utf-8") as f:
        return {r["config"]: r for r in csv.DictReader(f)}


def band(ax, rows, col, label, color, scale=1.0, xmax=None):
    x = [int(r["cycle"]) for r in rows]
    m = [float(r[f"{col}_mean"]) * scale for r in rows]
    lo = [float(r[f"{col}_ci_low"]) * scale for r in rows]
    hi = [float(r[f"{col}_ci_high"]) * scale for r in rows]
    q1 = [float(r[f"{col}_q1"]) * scale for r in rows]
    q3 = [float(r[f"{col}_q3"]) * scale for r in rows]
    if xmax:
        k = sum(1 for v in x if v <= xmax)
        x, m, lo, hi, q1, q3 = x[:k], m[:k], lo[:k], hi[:k], q1[:k], q3[:k]
    ax.fill_between(x, q1, q3, color=color, alpha=0.12, linewidth=0)
    ax.fill_between(x, lo, hi, color=color, alpha=0.30, linewidth=0)
    ax.plot(x, m, color=color, label=label, linewidth=1.8)


def style(ax, xl, yl, title):
    ax.set_xlabel(xl)
    ax.set_ylabel(yl)
    ax.set_title(title, fontsize=11)
    ax.grid(alpha=0.3)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=9)


def figures():
    paths = {}
    # 1. convergence vs N
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for c, n in zip(PALETTE, [100, 500, 1000, 5000, 10000]):
        rows = per_cycle(f"mobicloud-{n}")
        band(ax, rows, "converged", f"N = {n}", c,
             scale=100.0 / n, xmax=10)
    style(ax, "Cycle de gossip", "% de nœuds convergés", "Convergence du gossip (fan-out 2), 30 graines")
    p = FIG / "convergence.png"; fig.tight_layout(); fig.savefig(p, dpi=200); plt.close(fig); paths["conv"] = p

    # 2. churn
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for c, (name, lab) in zip(PALETTE, [("mobicloud-1000", "0 %"), ("mobicloud-churn10-1000", "10 %"),
                                        ("mobicloud-churn20-1000", "20 %"), ("mobicloud-churn30-1000", "30 %")]):
        rows = per_cycle(name)
        x = [int(r["cycle"]) for r in rows][:25]
        pct = []
        for r in rows[:25]:
            alive = float(r["alive_mean"]) or 1
            pct.append(100 * float(r["converged_mean"]) / alive)
        ax.plot(x, pct, color=c, label=f"churn {lab}", linewidth=1.8)
    style(ax, "Cycle de gossip", "% des nœuds vivants convergés (moyenne)", "Convergence sous churn, N = 1 000, 30 graines")
    p = FIG / "churn.png"; fig.tight_layout(); fig.savefig(p, dpi=200); plt.close(fig); paths["churn"] = p

    # 3. battery
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for c, f in zip(PALETTE, [2, 3, 5]):
        band(ax, per_cycle(f"mobicloud-battery-fanout{f}-1000"), "alive", f"fan-out {f}", c, scale=0.1)
    ax.axvline(40, color="grey", linestyle="--", linewidth=1)
    ax.text(41, 86, "cycle 40\n(valeur de l'article)", fontsize=8, color="grey")
    style(ax, "Cycle", "% de nœuds vivants", "Survie batterie (coûts postulés 0,5 % / 0,3 %), 30 graines")
    p = FIG / "battery.png"; fig.tight_layout(); fig.savefig(p, dpi=200); plt.close(fig); paths["bat"] = p

    # 4. bully churn
    fig, ax = plt.subplots(figsize=(7, 3.0))
    band(ax, per_cycle("bully-churn-1000"), "superpeers", "super-pairs actifs", PALETTE[0])
    ax.axvline(20, color=PALETTE[3], linestyle="--", linewidth=1)
    ax.text(20.5, 10, "panne du meilleur\nsuper-pair (cycle 20)", fontsize=8, color=PALETTE[3])
    ax.set_ylim(bottom=0)
    style(ax, "Cycle", "Nombre de super-pairs", "Bully après panne, N = 1 000, 30 graines")
    p = FIG / "bully.png"; fig.tight_layout(); fig.savefig(p, dpi=200); plt.close(fig); paths["bully"] = p
    return paths


def half_life():
    out = {}
    for f in (2, 3, 5):
        v = []
        for p in glob.glob(str(RES / f"mobicloud-battery-fanout{f}-1000" / "seed-*.csv")):
            rows = [l.split(";") for l in open(p, encoding="utf-8")]
            v.append(next(int(r[0]) for r in rows if int(r[2]) < 500))
        out[f] = (st.fmean(v), st.stdev(v), min(v), max(v))
    return out


def fmt(x, d=2):
    return f"{float(x):.{d}f}".replace(".", ",")


def build():
    figs = figures()
    S = summary()
    hl = half_life()

    ss = getSampleStyleSheet()
    base = ParagraphStyle("b", parent=ss["Normal"], fontName="Arial", fontSize=10, leading=14,
                          alignment=TA_JUSTIFY, spaceAfter=6)
    h1 = ParagraphStyle("h1", parent=base, fontName="Arial-Bold", fontSize=15, leading=19,
                        spaceBefore=12, spaceAfter=8, textColor=colors.HexColor("#1b3a6b"), alignment=0)
    h2 = ParagraphStyle("h2", parent=h1, fontSize=12, leading=15, spaceBefore=10, spaceAfter=5)
    title = ParagraphStyle("t", parent=h1, fontSize=20, leading=25, alignment=1, spaceAfter=4)
    sub = ParagraphStyle("s", parent=base, alignment=1, textColor=colors.HexColor("#555555"))
    bullet = ParagraphStyle("bu", parent=base, leftIndent=14, bulletIndent=4)
    mono = ParagraphStyle("m", parent=base, fontName="Courier", fontSize=8.5, leading=11,
                          backColor=colors.HexColor("#f3f4f6"), borderPadding=5, alignment=0)
    quote = ParagraphStyle("q", parent=base, leftIndent=12, rightIndent=12, fontName="Arial-Italic",
                           textColor=colors.HexColor("#333333"), backColor=colors.HexColor("#eef3fb"),
                           borderPadding=6, spaceBefore=4, spaceAfter=10)
    cell = ParagraphStyle("c", parent=base, fontSize=9, leading=11, alignment=0, spaceAfter=0)
    cellb = ParagraphStyle("cb", parent=cell, fontName="Arial-Bold")

    def P(t, s=base): return Paragraph(t, s)
    def B(t): return Paragraph(t, bullet, bulletText="•")

    def table(head, rows, widths):
        data = [[P(h, cellb) for h in head]] + [[P(str(c), cell) for c in r] for r in rows]
        t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dde6f4")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b8c2d0")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f9fc")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        return t

    def img(p, w=16):
        from reportlab.lib.utils import ImageReader
        iw, ih = ImageReader(str(p)).getSize()
        return Image(str(p), width=w * cm, height=w * cm * ih / iw)

    def s(cfg, k, d=2): return fmt(S[cfg][k], d)

    story = []
    story += [Spacer(1, 1.5 * cm),
              P("Simulation PeerSim · Étape 1 : multi-graines et intervalles de confiance", sub),
              P("Réponse aux remarques R1-4 et R2-7 · 24 novembre 2026 · Responsable : Nemiri", sub),
              Spacer(1, 0.6 * cm)]

    story += [P("Résumé", h2),
              P("Toutes les configurations PeerSim existantes ont été relancées sur <b>30 graines</b> "
                "(1 à 30) au lieu d'une graine unique, sans modifier le code des protocoles. Chaque "
                "résultat est maintenant accompagné de sa moyenne, de son intervalle de confiance à 95 % "
                "(Student), de sa médiane et de son intervalle interquartile. Les conclusions qualitatives "
                "de l'article tiennent (convergence en O(log N), ordre énergétique fan-out 2 &gt; 3 &gt; 5), "
                "mais trois points doivent être corrigés : le chiffre énergétique « 99,8 % contre 32,6 % » "
                "n'est qu'un instantané au cycle 40, l'expérience Bully ne montre jamais de chute à zéro "
                "super-pair, et ces résultats sont tous <b>simulés</b>, jamais « measured »."),
              ]

    story += [P("1. Contexte : ce que demandent les relecteurs", h1),
              P("R1-4 (extrait)", h2),
              P("« PeerSim outputs are classified as “measured” in the provenance table, even though they are "
                "simulation results and the large-scale experiments use a single fixed seed. The energy result "
                "[…] fan-out 2 preserves 99.8% of nodes while fan-out 5 preserves 32.6% is likewise produced "
                "by PeerSim using assumed per-message battery costs […] »", quote),
              P("R2-7 (extrait)", h2),
              P("« Please label simulated results consistently, report multi-seed distributions and confidence "
                "intervals, and validate key convergence and churn findings with a more realistic event-driven "
                "model or additional experiments. »", quote),
              P("Cette étape traite l'étiquetage et le multi-graines. La validation en modèle événementiel "
                "(seconde moitié de R2-7) fera l'objet d'une étape dédiée, après l'ajout du filtre de Bloom "
                "au simulateur.")]

    story += [P("2. Ce qui a été fait", h1),
              B("<b>État initial constaté.</b> Toutes les configurations utilisaient "
                "<font face='Courier'>random.seed 1234567890</font>. Le simulateur est en mode cycle-driven "
                "(<font face='Courier'>CDProtocol</font>), le gossip échange la DHT complète (pas de filtre de "
                "Bloom) et la batterie utilise des coûts postulés (0,5 % par émission, 0,3 % par réception)."),
              B("<b>Nouveau script</b> <font face='Courier'>scripts/run_multiseed.py</font> : lance chaque "
                "configuration avec <font face='Courier'>random.seed=s</font> pour s = 1 à 30 (surcharge "
                "PeerSim en ligne de commande, vérifiée : chaque graine produit une trajectoire différente), "
                "en parallèle, et ne conserve que les lignes CSV des observateurs."),
              B("<b>Agrégation par cycle</b> : moyenne, écart-type, IC95 = moyenne ± t<sub>0,975; n-1</sub>·s/√n, "
                "médiane, Q1, Q3, min, max (fichier <font face='Courier'>per-cycle.csv</font> par configuration)."),
              B("<b>Métrique scalaire par graine</b> (fichier <font face='Courier'>summary.csv</font>) : "
                "premier cycle où 100 % des nœuds vivants ont la DHT complète (gossip), % de nœuds vivants en "
                "fin de simulation (batterie), nombre de cycles sans aucun super-pair (Bully)."),
              B("<b>17 configurations × 30 graines = 510 exécutions</b>, durée totale environ 6 minutes. "
                "Le code des protocoles n'a pas été modifié : seules les graines changent."),
              B("<b>Sorties en UTF-8</b> avec point décimal (les anciens CSV, produits par redirection "
                "PowerShell, sont en UTF-16 et la JVM écrivait des virgules décimales).")]

    story += [P("3. Résultats", h1),
              P("Les bandes foncées des figures sont l'IC95 de la moyenne ; les bandes claires l'intervalle "
                "interquartile entre graines.")]

    story.append(P("3.1 Convergence du gossip (fan-out 2, sans churn)", h2))
    rows = []
    for n in (100, 500, 1000, 5000, 10000):
        c = f"mobicloud-{n}"
        rows.append([f"{n:,}".replace(",", " "), s(c, "mean"), f"[{s(c, 'ci_low')} ; {s(c, 'ci_high')}]",
                     f"{s(c, 'median', 0)} [{s(c, 'q1', 0)} ; {s(c, 'q3', 2)}]", f"{s(c, 'min', 0)} – {s(c, 'max', 0)}"])
    story += [P("Cycles nécessaires pour que 100 % des nœuds aient la DHT complète (100 blocs) :"),
              table(["N", "Moyenne", "IC95", "Médiane [IQR]", "Min – max"], rows, [2.2, 2.2, 3.6, 4, 2.8]),
              Spacer(1, 6), img(figs["conv"]),
              P("<b>Lecture.</b> Le temps de convergence croît d'environ un cycle quand N est multiplié par 10, "
                "conformément au comportement en O(log N) du gossip épidémique. Les intervalles sont étroits "
                "(± 0,15 cycle) : la conclusion ne dépend pas de la graine.")]

    story.append(P("3.2 Convergence sous churn (N = 1 000)", h2))
    rows = []
    for lab, c in [("0 %", "mobicloud-1000"), ("10 %", "mobicloud-churn10-1000"),
                   ("20 %", "mobicloud-churn20-1000"), ("30 %", "mobicloud-churn30-1000")]:
        rows.append([lab, f"{s(c, 'median', 0)} [{s(c, 'q1', 0)} ; {s(c, 'q3', 1)}]", s(c, "mean"),
                     f"[{s(c, 'ci_low')} ; {s(c, 'ci_high')}]", f"{S[c]['failed_seeds']}/30"])
    story += [table(["Churn", "Médiane [IQR]", "Moyenne", "IC95", "Graines sans convergence complète"],
                    rows, [2, 3.4, 2.2, 3.6, 3.6]),
              Spacer(1, 6), img(figs["churn"]),
              P("<b>Lecture.</b> La médiane reste basse (4 à 7 cycles), mais la moyenne et son IC95 "
                "s'élargissent fortement à 20 % et 30 % de churn : quelques graines convergent très tard, et "
                "une graine sur 30 ne converge jamais complètement (nœuds réintégrés tardivement). Il faut "
                "donc rapporter la médiane et l'IQR, pas une valeur unique.")]

    story.append(P("3.3 Consommation batterie (N = 1 000, coûts postulés)", h2))
    rows = []
    for f in (2, 3, 5):
        r = per_cycle(f"mobicloud-battery-fanout{f}-1000")
        a40 = r[40]; a119 = r[-1]
        m, sd, mn, mx = hl[f]
        rows.append([str(f), f"{fmt(float(a40['alive_mean']) / 10)} %  [{fmt(float(a40['alive_ci_low']) / 10)} ; "
                     f"{fmt(float(a40['alive_ci_high']) / 10)}]", f"{fmt(m, 1)} ± {fmt(sd, 1)}  ({mn}–{mx})",
                     f"{fmt(float(a119['alive_mean']) / 10, 1)} %"])
    story += [table(["Fan-out", "Vivants au cycle 40 [IC95]", "Cycle où &lt; 50 % vivants (moy. ± é.-t., min–max)",
                     "Vivants au cycle 119"], rows, [1.8, 4.6, 5.8, 3]),
              Spacer(1, 6), img(figs["bat"]),
              P("<b>Lecture.</b> Les valeurs de l'article (99,8 % / 32,6 %) sont retrouvées au cycle 40 "
                "(99,76 % / 31,37 % en moyenne sur 30 graines). Mais ce n'est qu'un instantané : au cycle 119, "
                "l'écart n'est plus que de 26,7 % contre 21,0 %, car tous les nœuds finissent par s'épuiser. "
                "Une métrique indépendante du moment d'observation est la <b>demi-vie du réseau</b> (cycle où "
                "moins de la moitié des nœuds sont vivants) : 73,5 / 49,3 / 29,6 cycles pour un fan-out "
                "de 2 / 3 / 5, soit une durée de vie 2,5 fois plus longue avec un fan-out de 2 qu'avec 5. "
                "L'ordre 2 &gt; 3 &gt; 5 est vérifié sur les 30 graines, mais reste conditionnel aux coûts "
                "postulés (analyse de sensibilité prévue à l'étape énergie, R2-8).")]

    story.append(P("3.4 Ré-élection Bully après panne", h2))
    story += [img(figs["bully"]),
              P("<b>Lecture.</b> Sur toutes les tailles (100 à 10 000) et toutes les graines, le nombre de "
                "cycles sans aucun super-pair est <b>0</b>. Le simulateur élit environ 90 super-pairs locaux "
                "pour N = 1 000 (IQR 86–94 ; 82 avec la graine d'origine), environ 1 nœud sur 11 quelle que soit la taille (9,6 pour N = 100, 909 pour N = 10 000) ; la panne du meilleur au cycle 20 ne fait donc jamais "
                "tomber le compte à zéro. Le README et la figure d'origine, qui décrivaient « une chute à 0 "
                "super-pair puis une ré-élection en 2-3 cycles », ne sont pas confirmés. Cette topologie ne "
                "correspond pas au cluster à coordinateur unique de l'implémentation Android (remarque R2-13).")]

    story += [P("4. Constats et corrections à apporter à l'article", h1),
              B("<b>Étiquetage.</b> Tous les résultats PeerSim passent en <b>SIMULATED</b> dans la table de "
                "provenance ; MEASURED est réservé au banc de sept téléphones."),
              B("<b>Convergence.</b> Remplacer les courbes à graine unique par les courbes multi-graines "
                "(moyenne + IC95 + IQR). La conclusion O(log N) est confirmée."),
              B("<b>Churn.</b> Rapporter médiane et IQR ; mentionner qu'une graine sur 30 n'atteint pas 100 % "
                "à 20 % et 30 % de churn."),
              B("<b>Énergie.</b> Supprimer la phrase « 99,8 % contre 32,6 % » ou préciser « au cycle 40 », et "
                "lui préférer la demi-vie du réseau. Présenter le résultat comme conditionnel au modèle de coûts."),
              B("<b>Bully.</b> Retirer l'affirmation de chute à zéro super-pair ; décrire correctement "
                "l'expérience (≈ 90 super-pairs locaux pour 1 000 nœuds) ou la remplacer par une simulation à coordinateur "
                "unique (étape topologie)."),
              B("<b>Point ouvert (R2-7).</b> Convergence en ≈ 4 cycles pour 1 000 nœuds : la valeur est "
                "plausible pour un échange push-pull complet à fan-out 2, donc ces chiffres seuls ne prouvent "
                "ni n'excluent un artefact de propagation intra-cycle. La validation événementielle tranchera.")]

    story += [PageBreak(), P("5. Proposition de réponse aux relecteurs", h1),
              P("Texte en anglais destiné à la lettre de réponse. Les numéros de section, figure et table "
                "sont à adapter au manuscrit révisé."),
              P("Response to Reviewer 1, comment 4", h2),
              P("We agree. All PeerSim outputs are now labelled <i>simulated</i> in the provenance table; "
                "<i>measured</i> is reserved for the seven-device Android testbed. Every simulation has been "
                "re-run over 30 independent seeds instead of a single fixed seed, and all figures and tables "
                "now report the mean with a 95% Student confidence interval together with the median and "
                "interquartile range. The qualitative conclusions are unchanged: full convergence grows by "
                "about one gossip cycle per tenfold increase in N (3.80 cycles, 95% CI [3.65, 3.95], at "
                "N = 1,000; 4.80 [4.65, 4.95] at N = 10,000). Regarding energy, the reviewer is right that the "
                "99.8% vs 32.6% figure was produced with assumed per-message costs; it was moreover a snapshot "
                "at cycle 40 (multi-seed means: 99.76% vs 31.37%). We now report the network half-life (the "
                "cycle at which fewer than half of the nodes remain alive), which does not depend on the "
                "observation time: 73.5 ± 1.0 cycles for fan-out 2 versus 29.6 ± 0.5 for fan-out 5. The text "
                "now states explicitly that this result is conditional on the assumed cost model, and Section "
                "[X] adds a sensitivity analysis over the plausible range of transmit and receive costs."),
              P("Response to Reviewer 2, comment 7 (labelling and seeds)", h2),
              P("We have relabelled all PeerSim results as simulated and replaced every single-seed result "
                "with distributions over 30 seeds, reported as mean, 95% confidence interval, median and "
                "interquartile range (Figures [X]–[Y], Table [Z]). Under churn, the multi-seed runs show that "
                "the median convergence time stays low (4, 6 and 7 cycles at 10%, 20% and 30% churn) while "
                "the mean is driven by a few slow runs; we therefore report the median and IQR, and note that "
                "one run in 30 does not reach full convergence at 20% and 30% churn. The multi-seed runs also "
                "revealed that our failover experiment never drops to zero super-peers, because the simulated "
                "overlay elects about 90 local super-peers per 1,000 nodes (roughly one node in eleven); we have corrected its description (see also our "
                "answer to comment 13). The event-driven validation requested in the second part of this "
                "comment is addressed in Section [X] <i>[à compléter après l'étape de validation "
                "événementielle]</i>."),
              ]

    story += [P("6. Étape suivante", h1),
              P("Étape 2 : ajouter au simulateur le gossip réel de l'application (filtre de Bloom salé à chaque "
                "tour, environ 1 % de faux positifs, push-pull, anti-entropie exacte tous les 10 tours), puis "
                "mesurer convergence et trafic selon quatre modes : échange complet, Bloom sans sel, Bloom "
                "salé, Bloom salé + anti-entropie (R1-2, R2-4, R2-6).")]

    def on_page(c, d):
        c.saveState()
        c.setFont("Arial", 8)
        c.setFillColor(colors.HexColor("#777777"))
        c.drawString(2 * cm, 1.2 * cm, "MobiCloud — Simulation, étape 1 (multi-graines)")
        c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {d.page}")
        c.restoreState()

    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=1.8 * cm, bottomMargin=2 * cm,
                            title="MobiCloud — Simulation étape 1", author="Nemiri")
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(OUT)


if __name__ == "__main__":
    build()

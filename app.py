"""
app.py - FuzzySpot: SPK Pemilihan Tempat Nongkrong (Tsukamoto, Sugeno, Mamdani)

UI v3 "Indigo Ink":
  - Header (hero) rapi dengan ringkasan langsung: metode aktif, tempat terbaik, ukuran data.
  - Sidebar berisi pilihan metode dan tempat (kartu yang bisa diklik).
  - Saat sidebar ditutup, area utama bergeser ke tengah dengan animasi (lihat style.css).
  - Tanpa emoji. Hanya SVG dan glif tipografi.
"""

import inspect
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from membership import (
    mu_rendah,
    mu_tinggi,
    mu_output_tidak_layak,
    mu_output_layak,
)
from rules import CRITERIA_NAMES, DEFAULT_WEIGHTS
from tsukamoto import calculate_tsukamoto
from sugeno import calculate_sugeno
from mamdani import calculate_mamdani
from compare import evaluate_all, DEFAULT_DATASET, calculate_sensitivity

# ---------------------------------------------------------------------------
# Konfigurasi halaman
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).parent
_icon = BASE_DIR / "assets" / "logo" / "web" / "favicon-32.png"

st.set_page_config(
    page_title="FuzzySpot - Pilih Tempat Nongkrong",
    page_icon=str(_icon) if _icon.exists() else None,
    layout="wide",
    initial_sidebar_state="expanded",
)

_css = BASE_DIR / "style.css"
if _css.exists():
    st.markdown(f"<style>{_css.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

# Streamlit versi baru memakai width="stretch", versi lama use_container_width=True
STRETCH = (
    {"width": "stretch"}
    if "width" in inspect.signature(st.button).parameters
    else {"use_container_width": True}
)

# ---------------------------------------------------------------------------
# Konstanta tampilan
# ---------------------------------------------------------------------------
FONT = "Plus Jakarta Sans, system-ui, sans-serif"
CRITERIA_SHORT = ["Harga", "Fasilitas", "Jarak", "Kenyamanan", "Jam Buka"]
CRITERIA_LONG = ["Harga (C1)", "Fasilitas (C2)", "Jarak (C3)", "Kenyamanan (C4)", "Jam Operasional (C5)"]
ALT_NAMES = list(DEFAULT_DATASET.keys())
N_CRIT = len(CRITERIA_SHORT)

METHODS = {
    "Tsukamoto": {
        "label": "Tsukamoto",
        "tag": "Utama",
        "color": "#4F46E5",
        "desc": "Tiap aturan menghasilkan satu nilai z, lalu dirata-rata sesuai kekuatan aturannya.",
    },
    "Sugeno": {
        "label": "Sugeno Orde-0",
        "tag": "Konstanta",
        "color": "#0D9488",
        "desc": "Aturan Layak bernilai 75 dan Tidak Layak 25, lalu dirata-rata terbobot.",
    },
    "Mamdani": {
        "label": "Mamdani Centroid",
        "tag": "Titik Berat",
        "color": "#D97706",
        "desc": "Semua aturan digabung menjadi satu bidang, lalu dicari titik beratnya.",
    },
}

COL_RENDAH = "#F43F5E"
COL_TINGGI = "#4F46E5"
COL_LAYAK = "#059669"


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------
def md(html: str) -> None:
    """Render HTML tanpa baris kosong dan indentasi, supaya tidak dibaca sebagai blok kode."""
    clean = "\n".join(line.strip() for line in html.strip().splitlines() if line.strip())
    st.markdown(clean, unsafe_allow_html=True)


def num(x: float, n: int = 2) -> str:
    """Angka dengan koma desimal (format Indonesia)."""
    return f"{x:.{n}f}".replace(".", ",")


def rank_label(rank: int) -> str:
    return f"#{int(rank)}"


def alt_slug(name: str) -> str:
    return "".join(ch.lower() if ch.isalnum() else "_" for ch in name).strip("_")


ICON_INFO = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
    '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/>'
    '<line x1="12" y1="8" x2="12.01" y2="8"/></svg>'
)


def logo_mark(size: int = 28, a: str = "#FB7185", b: str = "#A5B4FC") -> str:
    """Dua fungsi keanggotaan yang bersilangan; titik temunya adalah 'spot' keputusan."""
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 32 32" fill="none" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="M5 7 L27 25" stroke="{a}" stroke-width="3"/>'
        f'<path d="M5 25 L27 7" stroke="{b}" stroke-width="3"/>'
        f'<circle cx="16" cy="16" r="3.6" fill="#FFFFFF"/></svg>'
    )


def intro(title: str, text: str) -> None:
    md(f"""
    <div class="intro">
      <div class="intro-title">{title}</div>
      <div class="intro-text">{text}</div>
    </div>
    """)


def hint(text: str, kind: str = "") -> None:
    md(f'<div class="hint {kind}">{ICON_INFO}<div>{text}</div></div>')


def card_head(title: str, sub: str = "", badge: str = "", dot: str = "") -> None:
    dot_html = f'<span class="dot" style="background:{dot}"></span>' if dot else ""
    sub_html = f'<div class="card-sub">{sub}</div>' if sub else ""
    md(f"""
    <div class="card-head">
      <div>
        <div class="card-title">{dot_html}<span>{title}</span></div>
        {sub_html}
      </div>
      {badge}
    </div>
    """)


def style_fig(fig: go.Figure, height: int = 320) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=48, r=16, t=12, b=56),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=12, color="#667085"),
        legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="center", x=0.5),
        hoverlabel=dict(font=dict(family=FONT)),
    )
    fig.update_xaxes(gridcolor="#EEF0F7", zeroline=False, linecolor="#E4E7F2")
    fig.update_yaxes(gridcolor="#EEF0F7", zeroline=False, linecolor="#E4E7F2")
    return fig


def show_chart(fig: go.Figure) -> None:
    st.plotly_chart(fig, config={"displayModeBar": False}, **STRETCH)


def run_method(method: str, scores, weights, a, b) -> dict:
    fn = {"Tsukamoto": calculate_tsukamoto, "Sugeno": calculate_sugeno, "Mamdani": calculate_mamdani}[method]
    return fn(scores, weights=weights, a=a, b=b)


def winners_of(df: pd.DataFrame, key: str) -> list:
    return df.loc[df[f"Rank_{key}"] == 1, "Alternatif"].tolist()


def gauge_html(score: float, color: str) -> str:
    pct = max(0.0, min(100.0, score))
    return f"""
    <div class="gauge" style="--mc:{color}">
      <div class="gauge-fill" style="width:{pct:.2f}%"></div>
    </div>
    """


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
ss = st.session_state
ss.setdefault("selected_method", "Tsukamoto")
ss.setdefault("selected_alt", "Kalis Donut")
ss.setdefault("param_a", 1.0)
ss.setdefault("param_b", 5.0)
ss.setdefault("crit_idx", 0)
for _n, _vals in DEFAULT_DATASET.items():
    for _j, _v in enumerate(_vals):
        ss.setdefault(f"cell_{_n}_{_j}", float(_v))


def load_sample() -> None:
    for n, vals in DEFAULT_DATASET.items():
        for j, v in enumerate(vals):
            ss[f"cell_{n}_{j}"] = float(v)


def reset_all() -> None:
    load_sample()
    ss["param_a"] = 1.0
    ss["param_b"] = 5.0
    ss["selected_method"] = "Tsukamoto"
    ss["selected_alt"] = "Kalis Donut"
    ss["crit_idx"] = 0


def reset_ab() -> None:
    ss["param_a"] = 1.0
    ss["param_b"] = 5.0


def reset_whatif() -> None:
    for k in [k for k in ss.keys() if str(k).startswith("wi_")]:
        del ss[k]


def select_method(m: str) -> None:
    ss["selected_method"] = m


def select_alt(name: str) -> None:
    ss["selected_alt"] = name


# Nilai terbaru dibaca dari key widget, jadi hasil tidak tertinggal satu langkah
dataset = {n: [float(ss[f"cell_{n}_{j}"]) for j in range(N_CRIT)] for n in ALT_NAMES}
weights = list(DEFAULT_WEIGHTS)
a_par = float(ss["param_a"])
b_par = float(ss["param_b"])

# Sanitasi jika nilai session_state terbawa string hasil format_func ketika opsi radio berubah
if ss.get("selected_method") not in METHODS:
    ss["selected_method"] = next(
        (m for m, meta in METHODS.items() if str(ss.get("selected_method", "")).startswith(meta["label"])),
        "Tsukamoto",
    )
if ss.get("selected_alt") not in ALT_NAMES:
    ss["selected_alt"] = next(
        (n for n in ALT_NAMES if n in str(ss.get("selected_alt", ""))),
        ALT_NAMES[0],
    )

method = ss["selected_method"]
sel_alt = ss["selected_alt"]
mcolor = METHODS[method]["color"]

df = evaluate_all(dataset, weights, a=a_par, b=b_par)
rank_col = f"Rank_{method}"
df_sorted = df.sort_values([rank_col, "Alternatif"]).reset_index(drop=True)
score_of = dict(zip(df["Alternatif"], df[method]))
rank_of = dict(zip(df["Alternatif"], df[rank_col]))
best_names = winners_of(df, method)
best_score = float(df.loc[df["Alternatif"] == best_names[0], method].iloc[0])


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    alt_options = df_sorted["Alternatif"].tolist()
    mcolor_on = {"Tsukamoto": "#818CF8", "Sugeno": "#2DD4BF", "Mamdani": "#FBBF24"}[method]
    row_vars = [f'section[data-testid="stSidebar"] {{ --active-method: {mcolor}; }}']
    for n in alt_options:
        slug = alt_slug(n)
        pct = max(0.0, min(100.0, float(score_of[n])))
        if int(rank_of[n]) == 1:
            r_bg, r_fg = "#E6F7F0", "#059669"
            r_bg_on, r_fg_on = "rgba(52, 211, 153, .22)", "#6EE7B7"
        else:
            r_bg, r_fg = "#EEF0F7", "#667085"
            r_bg_on, r_fg_on = "rgba(255, 255, 255, .14)", "#C7CBF5"
        row_vars.append(
            f".st-key-side_alt_{slug} {{"
            f"--score-pct:{pct:.1f}%;"
            f"--row-accent:{mcolor};"
            f"--row-accent-on:{mcolor_on};"
            f"--rank-bg:{r_bg};"
            f"--rank-fg:{r_fg};"
            f"--rank-bg-on:{r_bg_on};"
            f"--rank-fg-on:{r_fg_on};}}"
        )

    md(f"""
    <style>{"".join(row_vars)}</style>
    <div class="side-brand">
      <div class="mark">{logo_mark(20)}</div>
      <div class="brand-copy">
        <div class="name">FuzzySpot</div>
        <div class="tag">SPK Tempat Nongkrong</div>
      </div>
    </div>
    """)

    md('<div class="side-sec-head"><span>Metode inferensi</span></div>')
    with st.container(key="side_method_group"):
        for m_key, meta in METHODS.items():
            st.button(
                f"**{meta['label']}** `{meta['tag']}`",
                key=f"side_method_{m_key}",
                type="primary" if m_key == method else "secondary",
                on_click=select_method,
                args=(m_key,),
                **STRETCH,
            )
    md(f'<div class="side-desc">{METHODS[method]["desc"]}</div>')

    md("""
    <div class="side-sec-head">
      <span>Tempat nongkrong</span>
      <span class="side-sec-meta">Skor</span>
    </div>
    """)
    with st.container(key="side_alt_group"):
        for n in alt_options:
            st.button(
                f"`{rank_label(rank_of[n])}` **{n}** *{num(score_of[n])}*",
                key=f"side_alt_{alt_slug(n)}",
                type="primary" if n == sel_alt else "secondary",
                on_click=select_alt,
                args=(n,),
                **STRETCH,
            )
    md('<div class="side-hint">Dipakai pada tab Kurva, Proses, dan What-If.</div>')

    md('<div class="side-divider"></div>')
    st.button(
        "Kembalikan ke data awal",
        icon=":material/restart_alt:",
        on_click=reset_all,
        key="btn_reset_all",
        **STRETCH,
    )


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
tie_note = " (seri)" if len(best_names) > 1 else ""
best_text = " & ".join(best_names)

md(f"""
<div class="hero">
  <svg class="hero-art" viewBox="0 0 900 140" preserveAspectRatio="xMaxYMid slice" fill="none" aria-hidden="true">
    <path d="M520 128 L880 12" stroke="#FB7185" stroke-opacity=".35" stroke-width="3" stroke-linecap="round"/>
    <path d="M520 12 L880 128" stroke="#A5B4FC" stroke-opacity=".45" stroke-width="3" stroke-linecap="round"/>
    <circle cx="700" cy="70" r="7" fill="#FFFFFF" fill-opacity=".55"/>
    <circle cx="700" cy="70" r="20" stroke="#FFFFFF" stroke-opacity=".18" stroke-width="2"/>
  </svg>
  <div class="hero-left">
    <div class="logo-mark">{logo_mark(30)}</div>
    <div>
      <div class="hero-title">FuzzySpot</div>
      <div class="hero-sub">Bandingkan tempat nongkrong untuk mengerjakan tugas, dihitung dengan logika fuzzy.</div>
    </div>
  </div>
  <div class="hero-chips">
    <div class="chip"><span class="dot" style="background:{mcolor}"></span><span class="chip-k">Metode</span><b>{METHODS[method]["label"]}</b></div>
    <div class="chip"><span class="chip-k">Terbaik</span><b>{best_text}{tie_note}</b><span>{num(best_score)}</span></div>
    <div class="chip"><span class="chip-k">Data</span><b>{len(ALT_NAMES)} tempat, {N_CRIT} kriteria</b></div>
  </div>
</div>
""")

tabs = st.tabs(["Data & Bobot", "Kurva Fuzzy", "Proses Hitung", "Hasil & What-If", "Perbandingan", "Analisis & Validasi"])


# ---------------------------------------------------------------------------
# TAB 1 - Data & Bobot
# ---------------------------------------------------------------------------
with tabs[0]:
    intro(
        "Data tempat dan bobot kriteria",
        "Beri skor 1 sampai 5 untuk setiap tempat. Skor 5 selalu berarti paling baik, termasuk untuk harga "
        "(5 = paling murah) dan jarak (5 = paling dekat). Hasil dihitung ulang otomatis setiap kali angka berubah.",
    )

    col_data, col_w = st.columns([1.55, 1.0], gap="large")

    with col_data:
        with st.container(key="card_data"):
            card_head(
                "Skor tiap tempat",
                "Ketik angka atau pakai tombol plus dan minus.",
                '<span class="badge gray">Skala 1 sampai 5</span>',
                dot="#4F46E5",
            )
            hdr = st.columns([1.5, 1, 1, 1, 1, 1])
            hdr[0].markdown('<div class="th left">Tempat</div>', unsafe_allow_html=True)
            for j in range(N_CRIT):
                hdr[j + 1].markdown(
                    f'<div class="th">C{j + 1}<small>{CRITERIA_SHORT[j]}</small></div>',
                    unsafe_allow_html=True,
                )

            for n in ALT_NAMES:
                row = st.columns([1.5, 1, 1, 1, 1, 1])
                sel_cls = "selected" if n == sel_alt else ""
                row[0].markdown(
                    f'<div class="alt-name {sel_cls}"><span class="dot"></span><span>{n}</span></div>',
                    unsafe_allow_html=True,
                )
                for j in range(N_CRIT):
                    row[j + 1].number_input(
                        f"{n} - {CRITERIA_SHORT[j]}",
                        min_value=1.0,
                        max_value=5.0,
                        step=0.5,
                        format="%g",
                        key=f"cell_{n}_{j}",
                        label_visibility="collapsed",
                    )

            st.write("")
            st.button("Muat data contoh", on_click=load_sample, key="btn_load_sample")

    with col_w:
        with st.container(key="card_weights"):
            card_head(
                "Bobot kriteria",
                "Seberapa penting tiap kriteria. Total selalu 100%.",
                f'<span class="badge good">Total {sum(weights) * 100:.0f}%</span>',
                dot="#059669",
            )
            rows = ""
            for j, w in enumerate(weights):
                rows += f"""
                <div>
                  <div class="w-top"><span>{CRITERIA_LONG[j]}</span><span><span class="pct">{w * 100:.0f}%</span><small>w = {num(w)}</small></span></div>
                  <div class="w-bar"><div class="w-fill" style="width:{w / max(weights) * 92:.1f}%"></div></div>
                </div>
                """
            md(f'<div class="weights">{rows}</div>')
            hint(
                "Bobot dipakai untuk menentukan hasil tiap aturan: sebuah kombinasi dianggap <b>Layak</b> bila "
                "total bobot kriteria yang bernilai Tinggi lebih dari 50%.",
            )


# ---------------------------------------------------------------------------
# TAB 2 - Kurva Fuzzy
# ---------------------------------------------------------------------------
with tabs[1]:
    intro(
        "Kurva fuzzy",
        "Kurva ini mengubah skor 1 sampai 5 menjadi dua derajat: seberapa Rendah dan seberapa Tinggi. "
        f"Titik dan garis putus pada grafik menunjukkan nilai <b>{sel_alt}</b>.",
    )

    top_l, top_r = st.columns([1.0, 2.0], vertical_alignment="bottom")
    with top_l:
        st.selectbox(
            "Kriteria yang ditampilkan",
            options=list(range(N_CRIT)),
            format_func=lambda i: CRITERIA_LONG[i],
            key="crit_idx",
        )
    crit_idx = int(ss["crit_idx"])
    crit_name = CRITERIA_LONG[crit_idx]
    x_val = dataset[sel_alt][crit_idx]
    mu_r = mu_rendah(x_val, a_par, b_par)
    mu_t = mu_tinggi(x_val, a_par, b_par)
    diff = (b_par - a_par) or 1.0

    c_in, c_out = st.columns(2, gap="large")

    with c_in:
        with st.container(key="card_curve_in"):
            card_head(
                "Input: Rendah dan Tinggi",
                crit_name,
                f'<span class="badge gray">a = {a_par:g}, b = {b_par:g}</span>',
                dot=COL_TINGGI,
            )
            xs = np.linspace(max(0.0, a_par - 0.3), b_par + 0.3, 200)
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=xs, y=[mu_rendah(x, a_par, b_par) for x in xs], name="Rendah", mode="lines",
                line=dict(color=COL_RENDAH, width=3), fill="tozeroy", fillcolor="rgba(244,63,94,.07)",
                hovertemplate="x = %{x:.2f}<br>Rendah = %{y:.3f}<extra></extra>",
            ))
            fig.add_trace(go.Scatter(
                x=xs, y=[mu_tinggi(x, a_par, b_par) for x in xs], name="Tinggi", mode="lines",
                line=dict(color=COL_TINGGI, width=3), fill="tozeroy", fillcolor="rgba(79,70,229,.07)",
                hovertemplate="x = %{x:.2f}<br>Tinggi = %{y:.3f}<extra></extra>",
            ))
            fig.add_vline(x=x_val, line_dash="dot", line_color="#667085", line_width=1.5)
            fig.add_trace(go.Scatter(
                x=[x_val, x_val], y=[mu_r, mu_t], mode="markers", showlegend=False,
                marker=dict(size=11, color=[COL_RENDAH, COL_TINGGI], line=dict(color="#FFFFFF", width=2)),
                hovertemplate="x = %{x:g}<br>derajat = %{y:.3f}<extra></extra>",
            ))
            fig.add_annotation(
                x=x_val, y=1.0, text=f"<b>{sel_alt}</b>: {x_val:g}", showarrow=False, yshift=14,
                font=dict(size=11, color="#1B1F3B"),
            )
            fig.update_xaxes(title_text="Skor (x)", range=[xs[0], xs[-1]])
            fig.update_yaxes(title_text="Derajat keanggotaan", range=[-0.05, 1.12])
            show_chart(style_fig(fig))

            md(f"""
            <div class="formula">
              <div class="formula-row"><span class="k c-bad">Rendah(x)</span><code>({b_par:g} - x) / {diff:g}</code></div>
              <div class="formula-row"><span class="k c-primary">Tinggi(x)</span><code>(x - {a_par:g}) / {diff:g}</code></div>
              <div class="formula-row result"><span class="k">Untuk x = {x_val:g}</span>
                <code><span class="c-bad">Rendah = {num(mu_r, 3)}</span> dan <span class="c-primary">Tinggi = {num(mu_t, 3)}</span></code></div>
            </div>
            """)

    with c_out:
        with st.container(key="card_curve_out"):
            card_head(
                "Output: Tidak Layak dan Layak",
                f"Skor kelayakan 0 sampai 100, metode {METHODS[method]['label']}",
                '<span class="badge gray">Titik pisah 50</span>',
                dot=COL_LAYAK,
            )
            zs = np.linspace(0, 100, 201)
            fig2 = go.Figure()
            fig2.add_trace(go.Scatter(
                x=zs, y=[mu_output_tidak_layak(z, 0.0, 50.0) for z in zs], name="Tidak Layak", mode="lines",
                line=dict(color=COL_RENDAH, width=3), fill="tozeroy", fillcolor="rgba(244,63,94,.07)",
                hovertemplate="z = %{x:.1f}<br>Tidak Layak = %{y:.3f}<extra></extra>",
            ))
            fig2.add_trace(go.Scatter(
                x=zs, y=[mu_output_layak(z, 50.0, 100.0) for z in zs], name="Layak", mode="lines",
                line=dict(color=COL_LAYAK, width=3), fill="tozeroy", fillcolor="rgba(5,150,105,.07)",
                hovertemplate="z = %{x:.1f}<br>Layak = %{y:.3f}<extra></extra>",
            ))
            z_now = float(score_of[sel_alt])
            fig2.add_vline(x=z_now, line_dash="dot", line_color=mcolor, line_width=2)
            fig2.add_annotation(
                x=z_now, y=1.0, text=f"<b>{sel_alt}</b>: {num(z_now)}", showarrow=False, yshift=14,
                font=dict(size=11, color=mcolor),
            )
            fig2.update_xaxes(title_text="Skor kelayakan (z)", range=[-2, 102])
            fig2.update_yaxes(title_text="Derajat keanggotaan", range=[-0.05, 1.12])
            show_chart(style_fig(fig2))

            if method == "Tsukamoto":
                formula = """
                <div class="formula-row"><span class="k c-bad">Tidak Layak</span><code>z = 50 - 50 x alpha</code></div>
                <div class="formula-row"><span class="k c-good">Layak</span><code>z = 50 + 50 x alpha</code></div>
                <div class="formula-row result"><span class="k">Skor akhir</span><code>z* = jumlah(alpha x z) / jumlah(alpha)</code></div>
                """
            elif method == "Sugeno":
                formula = """
                <div class="formula-row"><span class="k c-bad">Tidak Layak</span><code>k = 25 (konstanta)</code></div>
                <div class="formula-row"><span class="k c-good">Layak</span><code>k = 75 (konstanta)</code></div>
                <div class="formula-row result"><span class="k">Skor akhir</span><code>z* = jumlah(alpha x k) / jumlah(alpha)</code></div>
                """
            else:
                formula = """
                <div class="formula-row"><span class="k">Luas</span><code>A = 25 x alpha x (2 - alpha)</code></div>
                <div class="formula-row"><span class="k">Momen</span><code>M dihitung per kelas, lalu dijumlah</code></div>
                <div class="formula-row result"><span class="k">Skor akhir</span><code>z* = (M1 + M2) / (A1 + A2)</code></div>
                """
            md(f'<div class="formula">{formula}</div>')

    with st.expander("Atur batas kurva input (a dan b)"):
        st.caption(
            "Batas bawah a dan batas atas b menentukan di skor berapa sebuah kriteria dianggap sepenuhnya "
            "Rendah atau sepenuhnya Tinggi. Bawaannya 1 dan 5, sama dengan skala penilaian."
        )
        p1, p2, p3 = st.columns([1, 1, 1], vertical_alignment="bottom")
        p1.number_input(
            "Batas bawah (a)", min_value=0.0, max_value=float(ss["param_b"]) - 0.5,
            step=0.5, format="%.1f", key="param_a",
        )
        p2.number_input(
            "Batas atas (b)", min_value=float(ss["param_a"]) + 0.5, max_value=10.0,
            step=0.5, format="%.1f", key="param_b",
        )
        with p3:
            st.button("Kembalikan ke 1 dan 5", key="btn_reset_ab", on_click=reset_ab)
        st.caption("Titik pisah output dikunci di 50 agar hasil Mamdani tetap sama dengan hitungan manual.")


# ---------------------------------------------------------------------------
# TAB 3 - Proses Hitung
# ---------------------------------------------------------------------------
with tabs[2]:
    intro(
        f"Proses hitung: {sel_alt}",
        f"Tiga tahap yang dilalui metode {METHODS[method]['label']}. Ganti tempat atau metode lewat sidebar.",
    )

    scores_now = dataset[sel_alt]
    res = run_method(method, scores_now, weights, a_par, b_par)

    md(f"""
    <div class="steps">
      <div class="step"><span class="n">1</span><div><b>Fuzzifikasi</b><span>Ubah tiap skor menjadi derajat Rendah dan Tinggi.</span></div></div>
      <div class="step"><span class="n">2</span><div><b>Evaluasi aturan</b><span>Dari 32 aturan, {res["active_count"]} aktif. Kekuatannya disebut alpha.</span></div></div>
      <div class="step"><span class="n">3</span><div><b>Defuzzifikasi</b><span>Gabungkan hasil aturan menjadi satu skor 0 sampai 100.</span></div></div>
    </div>
    """)

    with st.expander("Tahap 1: Fuzzifikasi", expanded=True):
        st.caption("Contoh: skor 3 dengan batas 1 sampai 5 berada tepat di tengah, jadi Rendah 0,5 dan Tinggi 0,5.")
        fz = pd.DataFrame({
            "Kriteria": CRITERIA_NAMES,
            "Skor (x)": scores_now,
            "Rendah": [mu_rendah(v, a_par, b_par) for v in scores_now],
            "Tinggi": [mu_tinggi(v, a_par, b_par) for v in scores_now],
        })
        st.dataframe(
            fz, hide_index=True, **STRETCH,
            column_config={
                "Skor (x)": st.column_config.NumberColumn(format="%g"),
                "Rendah": st.column_config.ProgressColumn(min_value=0.0, max_value=1.0, format="%.3f"),
                "Tinggi": st.column_config.ProgressColumn(min_value=0.0, max_value=1.0, format="%.3f"),
            },
        )

    with st.expander(f"Tahap 2: Evaluasi aturan ({res['active_count']} aktif dari {res['total_rules']})", expanded=True):
        st.caption(
            "Hanya aturan aktif (alpha lebih dari 0) yang ditampilkan. Alpha adalah nilai terkecil dari "
            "kelima derajat pada kondisi aturan itu."
        )
        rows = []
        for r in sorted(res["active_rules"], key=lambda r: -r["alpha"]):
            row = {
                "Aturan": f"R{r['rule_id']}",
                "Kondisi": ", ".join(f"C{i + 1} {lvl}" for i, lvl in enumerate(r["antecedents"])),
                "Hasil": r["consequent"],
                "Alpha": r["alpha"],
            }
            if "z_i" in r:
                row["z"] = r["z_i"]
                row["Alpha x z"] = r["alpha_z"]
            elif "k_i" in r:
                row["k"] = r["k_i"]
                row["Alpha x k"] = r["alpha_k"]
            rows.append(row)
        rules_df = pd.DataFrame(rows)
        cfg = {"Alpha": st.column_config.ProgressColumn(min_value=0.0, max_value=1.0, format="%.3f")}
        for col in ("z", "k", "Alpha x z", "Alpha x k"):
            if col in rules_df.columns:
                cfg[col] = st.column_config.NumberColumn(format="%.3f")
        st.dataframe(rules_df, hide_index=True, column_config=cfg, **STRETCH)
        if method == "Mamdani":
            st.caption(
                f"Mamdani hanya memakai alpha terbesar tiap kelas: Tidak Layak = {num(res['alpha_1'], 3)}, "
                f"Layak = {num(res['alpha_2'], 3)}. Rule lain tidak ikut menentukan hasil."
            )

    with st.expander("Tahap 3: Defuzzifikasi dan skor akhir", expanded=True):
        if method == "Tsukamoto":
            st.latex(
                r"z^* = \frac{\sum \alpha_i \cdot z_i}{\sum \alpha_i} = \frac{" + f"{res['sum_alpha_z']:.4f}"
                + r"}{" + f"{res['sum_alpha']:.4f}" + r"} = " + f"{res['score']:.2f}"
            )
        elif method == "Sugeno":
            st.latex(
                r"z^* = \frac{\sum \alpha_i \cdot k_i}{\sum \alpha_i} = \frac{" + f"{res['sum_alpha_k']:.4f}"
                + r"}{" + f"{res['sum_alpha']:.4f}" + r"} = " + f"{res['score']:.2f}"
            )
        else:
            st.latex(
                r"z^* = \frac{M_1 + M_2}{A_1 + A_2} = \frac{" + f"{res['total_moment']:.4f}"
                + r"}{" + f"{res['total_area']:.4f}" + r"} = " + f"{res['score']:.2f}"
            )
        verdict = "Layak" if res["score"] > 50 else "Tidak Layak"
        badge_cls = "good" if res["score"] > 50 else "bad"
        md(f"""
        <div style="display:flex;align-items:center;gap:.7rem;margin-top:.5rem">
          <span style="font-weight:800;font-size:1.25rem">Skor {num(res["score"])} / 100</span>
          <span class="badge {badge_cls}">{verdict}</span>
        </div>
        """)


# ---------------------------------------------------------------------------
# TAB 4 - Hasil & What-If
# ---------------------------------------------------------------------------
with tabs[3]:
    intro(
        "Hasil dan simulasi what-if",
        "Peringkat di kiri mengikuti metode yang dipilih. Di kanan, geser skor untuk melihat apa yang terjadi "
        "kalau sebuah tempat berubah.",
    )

    col_res, col_wi = st.columns([1.35, 1.0], gap="large")

    with col_res:
        with st.container(key="card_winner"):
            top = best_names[0]
            contrib = sorted(
                zip(CRITERIA_SHORT, dataset[top], weights), key=lambda t: t[1] * t[2], reverse=True
            )[:2]
            if len(best_names) > 1:
                joined = " dan ".join(best_names)
                if method == "Mamdani":
                    why = (
                        f"{joined} mendapat skor yang sama pada metode Mamdani. Agregasi max hanya memakai "
                        "alpha terbesar tiap kelas, sehingga selisih kecil antar tempat ikut hilang. "
                        "Lihat metode Tsukamoto untuk pembeda."
                    )
                else:
                    why = f"{joined} mendapat skor yang sama."
            else:
                why = (
                    f"Sumbangan terbesar datang dari {contrib[0][0]} (skor {contrib[0][1]:g}) dan "
                    f"{contrib[1][0]} (skor {contrib[1][1]:g}), setelah dikalikan bobot."
                )
            md(f"""
            <div class="winner-label">Rekomendasi metode {METHODS[method]["label"]}</div>
            <div class="winner-name">{" & ".join(best_names)}</div>
            <div class="winner-text">{why}</div>
            <div class="gauge-wrap">
              {gauge_html(best_score, mcolor)}
              <div class="gauge-scale"><span>0 Tidak Layak</span><b style="color:var(--ink)">{num(best_score)}</b><span>Layak 100</span></div>
            </div>
            """)

        st.write("")
        with st.container(key="card_ranking"):
            card_head("Peringkat lengkap", "Garis tegak di tengah batang adalah skor 50, batas antara Tidak Layak dan Layak.")
            rows_html = ""
            for _, r in df_sorted.iterrows():
                n = r["Alternatif"]
                first = "first" if int(r[rank_col]) == 1 else ""
                sel = "sel" if n == sel_alt else ""
                rows_html += f"""
                <div class="rank-row {sel}">
                  <div class="rank-no {first}">{int(r[rank_col])}</div>
                  <div class="rank-name">{n}</div>
                  <div class="gauge-col">{gauge_html(float(r[method]), mcolor)}</div>
                  <div class="rank-score">{num(float(r[method]))}</div>
                </div>
                """
            md(f'<div class="rank-list">{rows_html}</div>')

    with col_wi:
        with st.container(key="card_whatif"):
            card_head(
                f"What-if: {sel_alt}",
                "Geser skor untuk mencoba skenario. Data asli tidak berubah.",
                dot="#D97706",
            )
            base = dataset[sel_alt]
            sim = []
            for j in range(N_CRIT):
                sim.append(st.slider(
                    CRITERIA_LONG[j], 1.0, 5.0, float(base[j]), 0.1,
                    key=f"wi_{sel_alt}_{j}_{base[j]:g}",
                ))
            st.button("Samakan dengan data asli", on_click=reset_whatif, key="btn_reset_wi")

            sim_ds = {k: list(v) for k, v in dataset.items()}
            sim_ds[sel_alt] = sim
            sim_df = evaluate_all(sim_ds, weights, a=a_par, b=b_par)
            sim_row = sim_df[sim_df["Alternatif"] == sel_alt].iloc[0]
            old_row = df[df["Alternatif"] == sel_alt].iloc[0]

            tiles = ""
            for m_key, meta in METHODS.items():
                new_v = float(sim_row[m_key])
                delta = new_v - float(old_row[m_key])
                if abs(delta) < 0.005:
                    d_cls, d_txt = "same", "tidak berubah"
                else:
                    d_cls = "up" if delta > 0 else "down"
                    d_txt = f"{'naik' if delta > 0 else 'turun'} {num(abs(delta))}"
                tiles += f"""
                <div class="tile">
                  <div class="m"><span class="dot" style="background:{meta['color']}"></span>{meta['label'].split()[0]}</div>
                  <div class="v">{num(new_v)}</div>
                  <div class="d {d_cls}">{d_txt}</div>
                </div>
                """
            md(f'<div class="tiles">{tiles}</div>')

            old_rank = int(old_row[rank_col])
            new_rank = int(sim_row[rank_col])
            if new_rank == old_rank:
                hint(f"Peringkat {sel_alt} tetap <b>#{new_rank}</b> pada metode {METHODS[method]['label']}.")
            else:
                word = "naik" if new_rank < old_rank else "turun"
                hint(
                    f"Peringkat {sel_alt} {word} dari <b>#{old_rank}</b> menjadi <b>#{new_rank}</b> "
                    f"pada metode {METHODS[method]['label']}.",
                    "good" if new_rank < old_rank else "warn",
                )


# ---------------------------------------------------------------------------
# TAB 5 - Perbandingan
# ---------------------------------------------------------------------------
with tabs[4]:
    intro(
        "Perbandingan metode",
        "Tiga metode fuzzy memakai rule dan kurva input yang sama, jadi selisih skor murni berasal dari cara "
        "menggabungkan hasil aturan. SAW disertakan sebagai pembanding dari tugas sebelumnya.",
    )

    with st.container(key="card_cmp_chart"):
        card_head("Skor tiap metode fuzzy", "Skala 0 sampai 100. Warna tiap metode sama di seluruh aplikasi.")
        figc = go.Figure()
        for m_key, meta in METHODS.items():
            figc.add_trace(go.Bar(
                x=df["Alternatif"], y=df[m_key], name=meta["label"], marker_color=meta["color"],
                text=[num(v) for v in df[m_key]], textposition="outside",
                hovertemplate="%{x}<br>" + meta["label"] + ": %{y:.2f}<extra></extra>",
            ))
        figc.add_hline(y=50, line_dash="dash", line_color="#C9CEE3", annotation_text="batas Layak 50",
                       annotation_position="bottom right", annotation_font=dict(size=11, color="#667085"))
        figc.update_layout(barmode="group", bargap=0.28, bargroupgap=0.06)
        figc.update_yaxes(title_text="Skor kelayakan", range=[0, 100])
        show_chart(style_fig(figc, 360))

    st.write("")
    cols_champ = st.columns(5)
    champs = [
        ("Tsukamoto", "Tsukamoto"), ("Sugeno", "Sugeno"), ("Mamdani", "Mamdani"),
        ("SAW terkoreksi", "SAW_Terkoreksi"), ("SAW deck asli", "SAW_Deck_Asli"),
    ]
    for col, (lbl, key) in zip(cols_champ, champs):
        names = winners_of(df, key)
        col.markdown(
            f'<div class="tile"><div class="m">{lbl}</div>'
            f'<div class="v" style="font-size:1.05rem">{" & ".join(names)}</div>'
            f'<div class="d same">juara</div></div>',
            unsafe_allow_html=True,
        )

    st.write("")
    t1, t2 = st.columns([1.5, 1.0], gap="large")
    with t1:
        with st.container(key="card_cmp_score"):
            card_head("Tabel skor", "Fuzzy skala 0 sampai 100, SAW skala 0 sampai 1.")
            score_df = df[["Alternatif", "Tsukamoto", "Sugeno", "Mamdani", "SAW_Terkoreksi", "SAW_Deck_Asli"]].rename(
                columns={"SAW_Terkoreksi": "SAW terkoreksi", "SAW_Deck_Asli": "SAW deck asli"}
            )
            st.dataframe(
                score_df, hide_index=True, **STRETCH,
                column_config={
                    "Tsukamoto": st.column_config.NumberColumn(format="%.2f"),
                    "Sugeno": st.column_config.NumberColumn(format="%.2f"),
                    "Mamdani": st.column_config.NumberColumn(format="%.2f"),
                    "SAW terkoreksi": st.column_config.NumberColumn(format="%.3f"),
                    "SAW deck asli": st.column_config.NumberColumn(format="%.3f"),
                },
            )
    with t2:
        with st.container(key="card_cmp_rank"):
            card_head("Tabel peringkat", "Angka 1 berarti terbaik.")
            rank_df = df[["Alternatif", "Rank_Tsukamoto", "Rank_Sugeno", "Rank_Mamdani",
                          "Rank_SAW_Terkoreksi", "Rank_SAW_Deck_Asli"]].rename(columns={
                "Rank_Tsukamoto": "Tsukamoto", "Rank_Sugeno": "Sugeno", "Rank_Mamdani": "Mamdani",
                "Rank_SAW_Terkoreksi": "SAW terkoreksi", "Rank_SAW_Deck_Asli": "SAW deck asli",
            })
            st.dataframe(rank_df, hide_index=True, **STRETCH)

    st.write("")
    n1, n2 = st.columns(2, gap="large")
    with n1:
        hint(
            "<b>Mengapa Mamdani bisa seri?</b> Agregasi max hanya memakai alpha terbesar untuk tiap kelas "
            "(Layak dan Tidak Layak). Informasi dari aturan lain tidak ikut dihitung, sehingga dua tempat "
            "dengan alpha terbesar yang sama mendapat skor yang sama."
        )
    with n2:
        hint(
            "<b>SAW terkoreksi vs deck asli.</b> Skor di deck sudah searah (5 selalu terbaik), jadi Harga dan "
            "Jarak seharusnya diperlakukan sebagai benefit. Deck asli memperlakukan keduanya sebagai cost, "
            "sehingga urutannya berbeda.",
            "warn",
        )


# ---------------------------------------------------------------------------
# TAB 6 - Analisis & Validasi
# ---------------------------------------------------------------------------
REFERENCE = {  # tabel hasil uji pada PRD bagian 6.5 (dibulatkan 1 desimal)
    "Tsukamoto": {"Anindita": 57.5, "Cosan": 52.1, "Kalis Donut": 65.0, "Torte": 60.0},
    "Sugeno": {"Anindita": 65.0, "Cosan": 51.4, "Kalis Donut": 70.0, "Torte": 60.0},
    "Mamdani": {"Anindita": 50.0, "Cosan": 50.0, "Kalis Donut": 59.0, "Torte": 59.0},
}


@st.cache_data(show_spinner=False)
def cached_sensitivity(ds_items: tuple, crit: int, w: tuple) -> pd.DataFrame:
    ds = {n: list(v) for n, v in ds_items}
    return calculate_sensitivity(ds, criterion_idx=crit, weights=list(w), steps=21)


with tabs[5]:
    intro(
        "Analisis dan validasi",
        "Cek apakah hasil aplikasi cocok dengan hitungan manual, lalu lihat seberapa mudah juara berganti "
        "kalau satu kriteria berubah.",
    )

    is_default = (
        all(dataset[n] == [float(v) for v in DEFAULT_DATASET[n]] for n in ALT_NAMES)
        and a_par == 1.0 and b_par == 5.0
    )

    with st.container(key="card_validation"):
        card_head(
            "Validasi terhadap hitungan manual",
            "Dibandingkan dengan tabel hasil uji pada dokumen PRD (dibulatkan 1 desimal, toleransi 0,05).",
            dot="#059669",
        )
        if not is_default:
            hint("Validasi hanya berlaku untuk data dan batas bawaan. Klik <b>Kembalikan ke data awal</b> di sidebar.", "warn")
        else:
            rows, ok_all = [], True
            for m_key in METHODS:
                for n in ALT_NAMES:
                    app_v = float(df.loc[df["Alternatif"] == n, m_key].iloc[0])
                    ref_v = REFERENCE[m_key][n]
                    d = abs(app_v - ref_v)
                    ok = d <= 0.05
                    ok_all &= ok
                    rows.append({"Metode": METHODS[m_key]["label"], "Tempat": n, "Aplikasi": app_v,
                                 "Referensi": ref_v, "Selisih": d, "Status": "Sesuai" if ok else "Beda"})

            # Hitungan tangan Kalis Donut (Tsukamoto): jumlah alpha = 2,5 ; jumlah alpha x z = 162,5 ; z = 65,0
            kd = calculate_tsukamoto(dataset["Kalis Donut"], weights=weights, a=a_par, b=b_par)
            hand_ok = (
                abs(kd["sum_alpha"] - 2.5) < 0.001
                and abs(kd["sum_alpha_z"] - 162.5) < 0.001
                and abs(kd["score"] - 65.0) < 0.001
                and kd["active_count"] == 8
            )
            ok_all &= hand_ok

            if ok_all:
                hint(
                    f"<b>Seluruh {len(rows)} skor sesuai referensi.</b> Hitungan tangan Kalis Donut dengan Tsukamoto "
                    "(8 rule aktif, jumlah alpha 2,5, jumlah alpha x z 162,5, skor 65,0) juga cocok dengan selisih di bawah 0,001.",
                    "good",
                )
            else:
                hint("Ada skor yang berbeda dari referensi. Periksa baris bertanda Beda pada tabel.", "warn")
            st.dataframe(
                pd.DataFrame(rows), hide_index=True, **STRETCH,
                column_config={
                    "Aplikasi": st.column_config.NumberColumn(format="%.4f"),
                    "Referensi": st.column_config.NumberColumn(format="%.1f"),
                    "Selisih": st.column_config.NumberColumn(format="%.4f"),
                },
            )

    st.write("")
    with st.container(key="card_sensitivity"):
        card_head(
            "Analisis sensitivitas",
            f"Satu kriteria digeser dari 1 sampai 5, metode {METHODS[method]['label']}. "
            "Titik tempat garis berpotongan adalah saat urutan berganti.",
            dot=mcolor,
        )
        s_idx = st.selectbox(
            "Kriteria yang digeser", options=list(range(N_CRIT)), index=1,
            format_func=lambda i: CRITERIA_LONG[i], key="sens_idx",
        )
        ds_items = tuple((n, tuple(v)) for n, v in dataset.items())
        sens = cached_sensitivity(ds_items, int(s_idx), tuple(weights))

        figs = go.Figure()
        palette = ["#4F46E5", "#0D9488", "#D97706", "#E11D48"]
        for color, n in zip(palette, ALT_NAMES):
            sub = sens[sens["Alternatif"] == n]
            figs.add_trace(go.Scatter(
                x=sub["Nilai_Kriteria"], y=sub[method], name=n, mode="lines",
                line=dict(color=color, width=3),
                hovertemplate=n + "<br>nilai = %{x:g}<br>skor = %{y:.2f}<extra></extra>",
            ))
        figs.update_xaxes(title_text=f"Skor {CRITERIA_LONG[s_idx]} (nilai yang sama dipakai untuk semua tempat)")
        figs.update_yaxes(title_text="Skor kelayakan")
        show_chart(style_fig(figs, 340))

        piv = sens.pivot(index="Nilai_Kriteria", columns="Alternatif", values=method)
        leader = piv.idxmax(axis=1)
        changes = leader[leader != leader.shift()].iloc[1:]
        if changes.empty:
            hint(f"Juara tetap <b>{leader.iloc[0]}</b> di seluruh rentang 1 sampai 5 untuk kriteria ini.", "good")
        else:
            parts = ", ".join(f"mulai skor {idx:g} menjadi {nm}" for idx, nm in changes.items())
            hint(f"Juara awal <b>{leader.iloc[0]}</b>; berganti {parts}.", "warn")
        st.caption("Sensitivitas dihitung dengan batas kurva bawaan (a = 1, b = 5).")

    st.write("")
    with st.container(key="card_export"):
        card_head("Ekspor hasil", "Unduh seluruh skor dan peringkat sebagai berkas CSV.")
        st.download_button(
            "Unduh hasil CSV",
            data=df.to_csv(index=False).encode("utf-8"),
            file_name="fuzzyspot_hasil.csv",
            mime="text/csv",
            type="primary",
            key="dl_csv",
        )

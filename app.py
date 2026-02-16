import streamlit as st
import pandas as pd
import pdfplumber
import re
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from shapely.geometry import Polygon

# --- KONFIGURACJA STRONY ---
st.set_page_config(page_title="Deweloper AI: Master", layout="wide")

# --- FUNKCJE POMOCNICZE ---

def extract_planning_data(text):
    data = {}
    text = text.lower()
    density_match = re.search(r'zabudowy.*?(\d{1,3})%', text)
    if density_match: data['density'] = int(density_match.group(1))
    bio_match = re.search(r'czynne.*?(\d{1,3})%', text)
    if bio_match: data['bio'] = int(bio_match.group(1))
    height_match = re.search(r'wysokość.*?(\d{1,2}[.,]?\d{0,2})\s?m', text)
    if height_match: data['height'] = float(height_match.group(1).replace(',', '.'))
    intensity_match = re.search(r'intensywnoś.*?(\d{1}[.,]\d{1,2})', text)
    if intensity_match: data['intensity'] = float(intensity_match.group(1).replace(',', '.'))
    return data

def read_pdf(file):
    text = ""
    with pdfplumber.open(file) as pdf:
        for page in pdf.pages:
            text += page.extract_text() or ""
    return text

def parse_coordinates(coord_text):
    points = []
    try:
        raw_points = re.split(r'[;\n]', coord_text)
        for p in raw_points:
            p = p.strip()
            if p:
                x, y = map(float, p.replace(',', '.').split())
                points.append((x, y))
    except:
        return []
    return points

def draw_polygon_situation(plot_poly, build_poly):
    fig, ax = plt.subplots(figsize=(8, 8))
    if not plot_poly.is_empty:
        minx, miny, maxx, maxy = plot_poly.bounds
        ax.set_xlim(minx - 5, maxx + 5)
        ax.set_ylim(miny - 5, maxy + 5)
        ax.set_aspect('equal')

        # 1. Działka
        x, y = plot_poly.exterior.xy
        ax.fill(x, y, alpha=0.2, fc='#E8F5E9', ec='#2E7D32', linewidth=3, label='Działka')

        # 2. Obszar Zabudowy
        if not build_poly.is_empty:
            if build_poly.geom_type == 'MultiPolygon':
                geoms = build_poly.geoms
            else:
                geoms = [build_poly]
                
            for geom in geoms:
                xb, yb = geom.exterior.xy
                ax.fill(xb, yb, alpha=0.2, fc='#FFEBEE', ec='#C62828', linewidth=2, linestyle='--', hatch='//', label='Obszar Zabudowy')

        ax.set_title("Rzut Sytuacji")
        ax.grid(True, linestyle=':', alpha=0.5)
    plt.close(fig)
    return fig

# --- STAN ---
if 'form_density' not in st.session_state: st.session_state.form_density = 30
if 'form_bio' not in st.session_state: st.session_state.form_bio = 25
if 'form_height' not in st.session_state: st.session_state.form_height = 9.0
if 'form_intensity' not in st.session_state: st.session_state.form_intensity = 1.5
if 'extracted_text' not in st.session_state: st.session_state.extracted_text = ""

# --- SIDEBAR ---
st.sidebar.title("🛠️ Panel Sterowania")

# 1. PDF
uploaded_file = st.sidebar.file_uploader("Wgraj PDF (MPZP)", type=['pdf'])
if uploaded_file and st.sidebar.button("Analizuj PDF"):
    try:
        text = read_pdf(uploaded_file)
        st.session_state.extracted_text = text
        data = extract_planning_data(text)
        if 'density' in data: st.session_state.form_density = data['density']
        if 'bio' in data: st.session_state.form_bio = data['bio']
        if 'height' in data: st.session_state.form_height = data['height']
        if 'intensity' in data: st.session_state.form_intensity = data['intensity']
        st.sidebar.success("Dane zaktualizowane!")
    except: st.sidebar.error("Błąd PDF")

st.sidebar.markdown("---")

# 2. Geometria
mode = st.sidebar.radio("Kształt działki:", ["Prostokąt", "Nieregularny (Współrzędne)"])

if mode == "Prostokąt":
    plot_area_input = st.sidebar.number_input("Powierzchnia (m²)", 100, 50000, 1000)
    plot_width = st.sidebar.number_input("Szerokość (m)", 10, 500, 25)
    plot_depth = st.sidebar.number_input("Głębokość (m)", 10, 500, 40)
    plot_poly = Polygon([(0,0), (plot_width,0), (plot_width, plot_depth), (0, plot_depth)])
    plot_area = plot_area_input
else:
    default_coords = "0 0\n30 0\n40 25\n10 35"
    coords_input = st.sidebar.text_area("Punkty (X Y)", value=default_coords, height=100)
    points = parse_coordinates(coords_input)
    if len(points) >= 3:
        plot_poly = Polygon(points)
        plot_area = plot_poly.area
        st.sidebar.info(f"Obszar z punktów: {plot_area:.0f} m²")
    else:
        plot_poly = Polygon()
        plot_area = 0

# 3. Parametry
st.sidebar.header("MPZP")
max_density = st.sidebar.slider("Max. zabudowa (%)", 0, 100, key='form_density')
min_bio = st.sidebar.slider("Min. bio. (%)", 0, 100, key='form_bio')
max_height = st.sidebar.number_input("Max. wysokość (m)", value=9.0, key='form_height')
intensity = st.sidebar.number_input("Wskaźnik int.", value=1.5, key='form_intensity')

# 4. Finanse
st.sidebar.header("Finanse")
land_price_sqm = st.sidebar.number_input("Cena gruntu (zł/m²)", value=400, step=50)
const_cost_sqm = st.sidebar.number_input("Koszt budowy PUM (zł)", value=6500, step=100)
sell_price_sqm = st.sidebar.number_input("Sprzedaż PUM (zł)", value=11000, step=100)

# --- LOGIKA OBLICZEŃ ---

if plot_area > 0:
    # A. Geometria (Setback 4m)
    geo_poly = plot_poly.buffer(-4.0) # Odsunięcie 4m
    geo_area = geo_poly.area if not geo_poly.is_empty else 0

    # B. MPZP
    mpzp_area = plot_area * (max_density / 100)
    real_building_area = min(geo_area, mpzp_area)

    # C. Kubatura
    floors = int(max_height / 3.3)
    total_gross = real_building_area * floors

    # D. Intensywność
    limit_msg = "Geometria"
    if total_gross / plot_area > intensity:
        total_gross = plot_area * intensity
        limit_msg = "Intensywność zabudowy"
    elif geo_area > mpzp_area:
         limit_msg = "Procent zabudowy MPZP"

    pum = total_gross * 0.75

    # E. Finanse
    cost_land = plot_area * land_price_sqm
    cost_build = pum * const_cost_sqm
    total_invest = cost_land + cost_build
    revenue = pum * sell_price_sqm
    profit = revenue - total_invest
    roi = (profit / total_invest) * 100 if total_invest > 0 else 0

    # --- WIDOK (ZAKŁADKI) ---
    st.title("🏗️ Deweloper AI - Analiza Master")

    tab1, tab2, tab3 = st.tabs(["📐 Analiza i Rysunek", "💰 Finanse i ROI", "📄 Tekst PDF"])

    with tab1:
        c1, c2 = st.columns([1, 1.5])
        with c1:
            st.metric("PUM", f"{pum:,.0f} m²".replace(",", " "))
            st.metric("Pow. Zabudowy", f"{real_building_area:.1f} m²")
            st.metric("Kondygnacje", floors)
            st.warning(f"Limituje nas: {limit_msg}")
            
            df = pd.DataFrame({'Typ': ['Działka', 'Limit MPZP', 'Geometria', 'Realna'], 'm²': [plot_area, mpzp_area, geo_area, real_building_area]})
            st.bar_chart(df.set_index('Typ'))
        
        with c2:
            st.pyplot(draw_polygon_situation(plot_poly, geo_poly), use_container_width=True)

    with tab2:
        st.subheader("Wyniki Finansowe")
        k1, k2, k3 = st.columns(3)
        k1.metric("Zysk (Profit)", f"{profit:,.0f} zł".replace(",", " "))
        k2.metric("ROI", f"{roi:.1f} %", delta_color="normal" if roi > 20 else "inverse")
        k3.metric("Marża", f"{(profit/revenue)*100:.1f} %" if revenue > 0 else "0%")
        
        st.markdown("---")
        cf1, cf2 = st.columns(2)
        with cf1:
            st.write("**Struktura kosztów**")
            costs = pd.DataFrame({'Typ': ['Zakup Gruntu', 'Budowa'], 'PLN': [cost_land, cost_build]})
            st.bar_chart(costs.set_index('Typ'))
        
        with cf2:
            st.write("**Tabela zbiorcza**")
            summary = pd.DataFrame({
                'Pozycja': ['Przychód', 'Koszty Całkowite', 'Zysk'],
                'Kwota': [revenue, total_invest, profit]
            })
            st.dataframe(summary.style.format({"Kwota": "{:,.0f} zł"}))

    with tab3:
        st.write("Treść z pliku PDF:")
        st.text_area("", st.session_state.extracted_text, height=300)

else:
    st.warning("Podaj wymiary działki w panelu bocznym.")
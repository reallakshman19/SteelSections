# BS Oil & Gas Pipe Support & Foundation Designer (v5)

Web-based 3D structural, connection, and foundation design application for Oil & Gas secondary pipe supports built with **PyNite (3D FEA)**, **Streamlit**, **Plotly 3D**, and **ReportLab**.

## Key Engineering Fixes & Capabilities (v5)
- **True Physical Buckling Lengths (`core/frame_solver.py`, `core/bs5950_check.py`)**: Multi-pipe and knee-brace sub-segments preserve full physical in-plane (`Le_x_m`), out-of-plane (`Le_y_m`), and LTB (`L_ltb_m`) lengths so buckling checks are never understated.
- **Concurrent Combo-by-Combo Verification**: Evaluates BS 5950 members, baseplates/anchors, and BS 8110 foundations across each individual load combination (preserving concurrent forces, signed uplift, and base torsion `RxnMY`).
- **Orientation-Aware Baseplates & Anchors (`core/bs5950_baseplate.py`)**: Correctly maps floor posts (compression), Inverted Goalpost overhead hangers (direct tension), Cantilever wall brackets (horizontal axial + vertical shear), `rotate_post_90` axes, base torsion into welds, BS 8539 `Ac,N/Ac,N0` cone breakout, concrete pry-out, and optional welded shear lugs.
- **Exact No-Tension Footing Solver & Cl. 3.7.6.2 Punching (`core/bs8110_footing.py`)**: Exact uniaxial (75.0% contact at `e/L = 0.25`) and 2D iterative biaxial no-tension bearing pressure solver, BS 8110 Cl. 3.7.6.2 punching moment magnification (`V_eff`), orthogonal one-way beam shear (`d1`/`d2`), GWT buoyancy, and concrete pedestal starter bars.
- **Pinned Knee Braces & SCI P385 Warping (`core/frame_solver.py`, `core/bs5950_check.py`)**: Corner knee braces include pinned moment releases (`def_releases`) to behave as true axial struts/ties; open sections under torsion include restrained warping normal stress (`sigma_w`).
- **Cached UI, Actionable Auto-Sizer & Clean A4 PDF (`app.py`, `core/auto_sizer.py`, `core/report_generator.py`)**: `@st.cache_data` FEA caching, one-click *Apply Recommended Sections*, row-validated Batch CSV runner, and wrapped A4 PDF tables with zero horizontal overflow.

## Quick Start (Local)
```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -v                      # Or: python -m unittest discover -s tests -v
streamlit run app.py           # Launch web app
```

## Deploy via Docker or Render
```bash
docker build -t bs-pipe-support .
docker run -p 8501:8501 bs-pipe-support
```
Or push to GitHub and create a **New Blueprint** on Render pointing to `render.yaml`.

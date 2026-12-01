"""Run the web interface:  python -m webapp  [--port 5000] [--host 127.0.0.1]"""
import argparse

from . import create_app

ap = argparse.ArgumentParser(description="Geospatial Applicant Screener web interface")
ap.add_argument("--host", default="127.0.0.1", help="use 127.0.0.1 (this computer only). 0.0.0.0 exposes applicant data to your network")
ap.add_argument("--port", type=int, default=5000)
ap.add_argument("--config", help="rubric YAML (default config/profiles/gis_analyst.yaml)")
a = ap.parse_args()
create_app(a.config).run(host=a.host, port=a.port, debug=False)

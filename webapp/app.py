"""Flask web interface: upload an application, see the decision and every metric behind it."""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path

from flask import (Flask, Response, abort, flash, redirect, render_template, request, session, url_for)
from werkzeug.exceptions import RequestEntityTooLarge

from geospatial_screener import __version__
from geospatial_screener.config import load_rubric

from . import db
from .service import ALLOWED, UploadError, evaluate_upload

ROOT = Path(__file__).resolve().parent.parent
MAX_UPLOAD_MB = 40


def create_app(config_path: str | None = None, database: str | None = None) -> Flask:
    app = Flask(__name__)
    instance = Path(app.root_path) / "instance"
    instance.mkdir(exist_ok=True)
    app.config.update(
        DATABASE=database or os.environ.get("SCREENER_DB", str(instance / "screener.db")),
        MAX_CONTENT_LENGTH=MAX_UPLOAD_MB * 1024 * 1024,
        SECRET_KEY=os.environ.get("SCREENER_SECRET") or secrets.token_hex(32),
        LLM_CACHE=instance / "llm_cache",
    )
    rubric = load_rubric(config_path or os.environ.get("SCREENER_CONFIG", ROOT / "config" / "profiles" / "gis_analyst.yaml"))
    app.config["RUBRIC"] = rubric
    app.teardown_appcontext(db.close_db)

    def llm_ready() -> bool:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return False
        try:
            import anthropic  # noqa: F401
        except ImportError:
            return False
        return True

    # ---- CSRF (session token) -------------------------------------------------
    def csrf_token() -> str:
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    app.jinja_env.globals["csrf_token"] = csrf_token
    app.jinja_env.filters["fromjson"] = json.loads

    @app.before_request
    def check_csrf():
        if request.method == "POST" and not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
            abort(400, "Your session expired. Go back, reload the page, and try again.")

    @app.context_processor
    def inject():
        return {"app_version": __version__, "position": rubric["job"]["applied_position"], "rubric_hash": rubric.hash}

    @app.after_request
    def headers(resp):
        resp.headers["Cache-Control"] = "no-store"          # applicant data: do not cache in the browser
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    # ---- pages ----------------------------------------------------------------
    @app.route("/")
    def index():
        return render_template("index.html", counts=db.counts(), recent=db.list_applications()[:8],
                               allowed=", ".join(ALLOWED), max_mb=MAX_UPLOAD_MB, llm_ready=llm_ready(),
                               model=rubric["llm"]["model"], th=rubric["thresholds"])

    @app.route("/evaluate", methods=["POST"])
    def evaluate():
        use_llm = request.form.get("use_llm") == "on"
        if use_llm and not (llm_ready() and request.form.get("llm_consent") == "on"):
            flash("To use Claude, set ANTHROPIC_API_KEY and tick the privacy confirmation. Nothing was sent.", "warning")
            return redirect(url_for("index"))
        try:
            out = evaluate_upload(rubric, request.files.get("resume"), request.files.get("cover"),
                                  request.files.getlist("extras"), request.form.get("name", ""),
                                  use_llm=use_llm, llm_cache=app.config["LLM_CACHE"])
        except UploadError as e:
            flash(str(e), "danger")
            return redirect(url_for("index"))
        app_id = db.save_application(out.name, out.files, out.data, out.report_md)
        for n in out.notices:
            flash(n, "warning")
        return redirect(url_for("result", app_id=app_id))

    @app.route("/applications")
    def history():
        decision = request.args.get("decision")
        rows = db.list_applications(decision, request.args.get("q", "").strip() or None, request.args.get("sort", "new"))
        return render_template("history.html", rows=rows, decision=decision, q=request.args.get("q", ""),
                               sort=request.args.get("sort", "new"), counts=db.counts())

    def _load(app_id: int):
        row = db.get_application(app_id)
        if row is None:
            abort(404)
        return row, json.loads(row["data_json"])

    @app.route("/applications/<int:app_id>")
    def result(app_id: int):
        row, data = _load(app_id)
        return render_template("result.html", row=row, d=data, th=data["thresholds"])

    @app.route("/applications/<int:app_id>/report.md")
    def report(app_id: int):
        row, _ = _load(app_id)
        return Response(row["report_md"], mimetype="text/markdown",
                        headers={"Content-Disposition": f'attachment; filename="screening_report_{app_id}.md"'})

    @app.route("/applications/<int:app_id>/data.json")
    def data_json(app_id: int):
        row, _ = _load(app_id)
        return Response(row["data_json"], mimetype="application/json",
                        headers={"Content-Disposition": f'attachment; filename="screening_metrics_{app_id}.json"'})

    @app.route("/applications/<int:app_id>/delete", methods=["POST"])
    def delete(app_id: int):
        _load(app_id)
        db.delete_application(app_id)
        flash("Application result deleted.", "success")
        return redirect(url_for("history"))

    @app.route("/rubric")
    def rubric_page():
        return render_template("rubric.html", r=rubric, dims=rubric.dimensions)

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_e):
        flash(f"Those files are larger than the {MAX_UPLOAD_MB} MB limit.", "danger")
        return redirect(url_for("index"))

    return app

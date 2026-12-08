from urllib.parse import urlsplit

from flask import (
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from auth.app_design_presets import DESIGN_MESSAGES, DESIGN_NAME_LIMIT, DESIGN_PRESETS
from auth.app_preferences import (
    ACTIONS,
    BACKGROUNDS,
    COLOR_FIELDS,
    DEVICE_TILE_COLORS,
    ENV_TILE_COLORS,
    FONTS,
    app_design_draft,
    read_app_preferences,
)
from auth.csrf import rotate_csrf_token, validate_csrf_token
from auth.database import update_app_preferences, write_audit
from auth.decorators import login_required
from auth.service import authenticate


def _safe_next_url(value):
    if not value:
        return None

    parts = urlsplit(value)
    if parts.scheme or parts.netloc:
        return None

    if not value.startswith("/") or value.startswith("//"):
        return None

    return value


def register(app):
    @app.route("/login", methods=["GET", "POST"], endpoint="auth_login")
    def login():
        if g.get("current_user"):
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            if not validate_csrf_token(request.form.get("csrf_token")):
                abort(400, "Ungültiges CSRF-Token")

            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")

            user = authenticate(username, password)

            if not user:
                write_audit(
                    action="auth.login_failed",
                    details={"username": username},
                    ip_address=request.remote_addr,
                )
                flash("Benutzername oder Passwort ist falsch.", "error")
            else:
                next_url = _safe_next_url(
                    request.form.get("next") or request.args.get("next")
                )

                session.clear()
                session["user_id"] = user["id"]
                session["session_version"] = user["session_version"]
                session.permanent = True
                rotate_csrf_token()

                write_audit(
                    action="auth.login",
                    user_id=user["id"],
                    ip_address=request.remote_addr,
                )

                return redirect(next_url or url_for("dashboard"))

        return render_template(
            "auth/login.html",
            next_url=_safe_next_url(request.args.get("next")),
        )

    @app.route("/account/app", methods=["GET", "POST"], endpoint="app_preferences_page")
    @app.route("/account/design", methods=["GET", "POST"], endpoint="app_design_page")
    @login_required
    def account_preferences():
        design = request.endpoint == "app_design_page"
        title = "App-Design" if design else "App-Einstellungen"
        preferences = read_app_preferences(g.current_user)
        error = None
        if request.method == "POST":
            if not validate_csrf_token(request.form.get("csrf_token")):
                abort(400, "Ungültiges CSRF-Token")
            action = request.form.get("design_action", "save").partition(":")[0] if design else "save"
            try:
                update_app_preferences(g.current_user["id"], request.form, design=design)
            except ValueError as exc:
                error = str(exc)
                if design and action in {"save", "store"}:
                    preferences = app_design_draft(request.form, preferences)
            else:
                flash(DESIGN_MESSAGES.get(action, f"{title} gespeichert."), "success")
                return redirect(url_for(request.endpoint), code=303)

        return render_template(
            "auth/app_preferences.html", preferences=preferences,
            title=title, design=design,
            backgrounds=BACKGROUNDS, color_fields=COLOR_FIELDS,
            env_tile_colors=ENV_TILE_COLORS, device_tile_colors=DEVICE_TILE_COLORS,
            actions=ACTIONS, fonts=FONTS, error=error,
            design_presets=DESIGN_PRESETS, design_name_limit=DESIGN_NAME_LIMIT,
        ), 400 if error else 200

    @app.post("/logout", endpoint="auth_logout")
    @login_required
    def logout():
        if not validate_csrf_token(request.form.get("csrf_token")):
            abort(400, "Ungültiges CSRF-Token")

        user_id = g.current_user["id"]
        write_audit(
            action="auth.logout",
            user_id=user_id,
            ip_address=request.remote_addr,
        )

        session.clear()
        return redirect(url_for("auth_login"))

import os
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from flask_mail import Mail, Message
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / os.environ.get("DATABASE_NAME", "database.db")
UPLOAD_FOLDER = BASE_DIR / "static" / "uploads"
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)

UNIVERSITY_NAME = "Audisankara University"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "avif"}
STATUS_OPTIONS = ["Pending", "In Progress", "Resolved", "Rejected"]
SEVERITY_OPTIONS = ["Low", "Medium", "High"]
CATEGORY_OPTIONS = {"city": "City Issues", "university": f"{UNIVERSITY_NAME} Issues"}

PORTAL_CONFIG = {
    "citizen": {
        "label": "Citizen Portal",
        "role": "citizen",
        "category": "city",
        "description": "Report and track public city issues.",
    },
    "student": {
        "label": "Student Portal",
        "role": "student",
        "category": "university",
        "description": f"Report and track {UNIVERSITY_NAME} campus issues.",
    },
    "admin": {
        "label": "Admin Portal",
        "role": None,
        "category": None,
        "description": "Secure access for city admins, university admins, and heads.",
    },
}

ROLE_LABELS = {
    "citizen": "Citizen",
    "student": "Student",
    "city_admin": "City Admin",
    "university_admin": "University Admin",
    "super_admin": "Super Admin",
    "admin": "Legacy Admin",
    "user": "User",
}

ADMIN_ROLES = {"admin", "city_admin", "university_admin", "super_admin"}
USER_ROLES = {"user", "citizen", "student"}
ROLE_OPTIONS = ["citizen", "student", "city_admin", "university_admin", "super_admin"]


app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")
app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("MAX_UPLOAD_MB", "5")) * 1024 * 1024
app.config["MAIL_SERVER"] = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
app.config["MAIL_PORT"] = int(os.environ.get("MAIL_PORT", "587"))
app.config["MAIL_USE_TLS"] = os.environ.get("MAIL_USE_TLS", "true").lower() == "true"
app.config["MAIL_USERNAME"] = os.environ.get("MAIL_USERNAME")
app.config["MAIL_PASSWORD"] = os.environ.get("MAIL_PASSWORD")

mail = Mail(app)

db = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
db.row_factory = sqlite3.Row
cursor = db.cursor()


def init_db():
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'citizen'
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS complaints (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            complaint_id TEXT,
            title TEXT,
            description TEXT,
            location TEXT,
            status TEXT,
            severity TEXT,
            created_at TEXT,
            updated_at TEXT,
            image TEXT,
            user_email TEXT,
            priority INTEGER,
            category TEXT,
            admin_note TEXT
        )
        """
    )

    cursor.execute("PRAGMA table_info(complaints)")
    existing_columns = {row["name"] for row in cursor.fetchall()}
    required_columns = {
        "description": "TEXT DEFAULT ''",
        "location": "TEXT DEFAULT ''",
        "updated_at": "TEXT DEFAULT ''",
        "admin_note": "TEXT DEFAULT ''",
    }
    for column, definition in required_columns.items():
        if column not in existing_columns:
            cursor.execute(f"ALTER TABLE complaints ADD COLUMN {column} {definition}")

    db.commit()


def seed_super_admin_from_env():
    email = os.environ.get("SUPER_ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("SUPER_ADMIN_PASSWORD", "")
    name = os.environ.get("SUPER_ADMIN_NAME", "Super Admin").strip() or "Super Admin"

    if not email or not password:
        return

    cursor.execute("SELECT id FROM users WHERE LOWER(email) = LOWER(?)", (email,))
    existing = cursor.fetchone()
    password_hash = generate_password_hash(password)

    if existing:
        cursor.execute(
            "UPDATE users SET name = ?, password = ?, role = 'super_admin' WHERE email = ?",
            (name, password_hash, email),
        )
    else:
        cursor.execute(
            "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
            (name, email, password_hash, "super_admin"),
        )
    db.commit()


init_db()
seed_super_admin_from_env()


def current_time():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def calculate_priority(severity, created_at):
    severity_score = {"High": 3, "Medium": 2, "Low": 1}.get(severity, 1)
    if isinstance(created_at, str):
        created_at = datetime.fromisoformat(created_at)
    days_old = (datetime.now() - created_at).days
    return severity_score + max(days_old, 0)


def generate_complaint_id():
    return f"CMP-{uuid.uuid4().hex[:8].upper()}"


def admin_exists():
    placeholders = ",".join(["?"] * len(ADMIN_ROLES))
    cursor.execute(f"SELECT COUNT(*) FROM users WHERE role IN ({placeholders})", tuple(ADMIN_ROLES))
    return cursor.fetchone()[0] > 0


def is_admin_role(role):
    return role in ADMIN_ROLES


def can_manage_users(role):
    return role in {"admin", "super_admin"}


def forced_category_for_role(role):
    return {
        "citizen": "city",
        "student": "university",
        "city_admin": "city",
        "university_admin": "university",
    }.get(role)


def role_label(role):
    return ROLE_LABELS.get(role, role.replace("_", " ").title())


def category_label(category):
    if not category:
        return "All Systems"
    return CATEGORY_OPTIONS.get(category, "Unknown System")


def login_required():
    if not session.get("user"):
        return redirect(url_for("login"))
    return None


def current_role():
    return session.get("role", "").strip().lower()


def selected_category():
    role = current_role()
    forced_category = forced_category_for_role(role)
    if forced_category:
        session["category"] = forced_category
        return forced_category
    return session.get("category")


def user_can_access_category(role, category):
    forced_category = forced_category_for_role(role)
    return not forced_category or forced_category == category


def set_login_session(user):
    role = user["role"]
    session["user"] = user["name"]
    session["email"] = user["email"]
    session["role"] = role

    forced_category = forced_category_for_role(role)
    if forced_category:
        session["category"] = forced_category
    else:
        session.pop("category", None)


def redirect_after_login(role):
    if role in {"city_admin", "university_admin", "citizen", "student"}:
        return redirect(url_for("dashboard"))
    if role in {"admin", "super_admin"}:
        return redirect(url_for("dashboard"))
    return redirect(url_for("category"))


def complaint_scope_conditions(role, email, category):
    conditions = []
    params = []

    if is_admin_role(role):
        admin_category = forced_category_for_role(role) or category
        if admin_category:
            conditions.append("category = ?")
            params.append(admin_category)
    else:
        user_category = forced_category_for_role(role) or category
        conditions.extend(["user_email = ?", "category = ?"])
        params.extend([email, user_category])

    return conditions, params


def count_complaints(role, email, category, status=None):
    conditions, params = complaint_scope_conditions(role, email, category)
    if status:
        conditions.append("status = ?")
        params.append(status)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    cursor.execute(f"SELECT COUNT(*) FROM complaints {where_clause}", params)
    return cursor.fetchone()[0]


def dashboard_copy(role, category):
    if role == "citizen":
        return "Citizen Dashboard", "Submit and track your city/public complaints."
    if role == "student":
        return "Student Dashboard", f"Submit and track your {UNIVERSITY_NAME} campus complaints."
    if role == "city_admin":
        return "City Admin Dashboard", "Review and resolve public city complaints."
    if role == "university_admin":
        return f"{UNIVERSITY_NAME} Admin Dashboard", "Review and resolve campus complaints."
    if role == "super_admin":
        return "Executive Dashboard", "Monitor all systems and manage platform access."
    return "Admin Dashboard", "Review, filter, prioritize, and update complaints."


def send_resolution_email(complaint):
    if not app.config["MAIL_USERNAME"] or not app.config["MAIL_PASSWORD"]:
        return False

    message = Message(
        subject=f"Complaint {complaint['complaint_id']} resolved",
        sender=app.config["MAIL_USERNAME"],
        recipients=[complaint["user_email"]],
    )
    message.body = (
        "Your complaint has been marked as resolved.\n\n"
        f"Complaint ID: {complaint['complaint_id']}\n"
        f"Title: {complaint['title']}\n"
        f"Status: {complaint['status']}\n"
        f"Admin note: {complaint['admin_note'] or 'No note added'}\n"
    )

    mail.send(message)
    return True


@app.context_processor
def inject_globals():
    return {
        "university_name": UNIVERSITY_NAME,
        "role_label": role_label,
        "is_admin_role": is_admin_role,
        "can_manage_users": can_manage_users,
    }


@app.route("/")
def home():
    return render_template("home.html", portals=PORTAL_CONFIG, has_admin=admin_exists())


@app.route("/portal/<portal_name>")
def portal(portal_name):
    if portal_name not in PORTAL_CONFIG:
        abort(404)

    session["entry_portal"] = portal_name
    category = PORTAL_CONFIG[portal_name]["category"]
    if category:
        session["category"] = category

    if session.get("user"):
        return redirect_after_login(current_role())
    return redirect(url_for("login"))


@app.route("/admin")
def admin_portal():
    session["entry_portal"] = "admin"
    if session.get("user") and is_admin_role(current_role()):
        return redirect(url_for("dashboard"))
    return render_template("admin_portal.html", has_admin=admin_exists())


@app.route("/setup-admin", methods=["GET", "POST"])
def setup_admin():
    if admin_exists():
        flash("Admin setup is already complete. Please login through the Admin Portal.")
        return redirect(url_for("admin_portal"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            return render_template("setup_admin.html", error="All fields are required.")
        if not re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$", email):
            return render_template("setup_admin.html", error="Enter a valid email address.")

        password_hash = generate_password_hash(password)
        cursor.execute("SELECT id FROM users WHERE LOWER(email) = LOWER(?)", (email,))
        existing = cursor.fetchone()
        if existing:
            cursor.execute(
                "UPDATE users SET name = ?, password = ?, role = 'super_admin' WHERE email = ?",
                (name, password_hash, email),
            )
        else:
            cursor.execute(
                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                (name, email, password_hash, "super_admin"),
            )
        db.commit()

        cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
        user = cursor.fetchone()
        set_login_session(user)
        flash("Super admin created successfully.")
        return redirect(url_for("dashboard"))

    return render_template("setup_admin.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    portal_name = request.args.get("portal") or session.get("entry_portal")
    if portal_name in {"citizen", "student"}:
        session["entry_portal"] = portal_name

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        requested_role = request.form.get("role") or PORTAL_CONFIG.get(session.get("entry_portal"), {}).get("role")

        if requested_role not in {"citizen", "student"}:
            return render_template(
                "register.html",
                error="Choose Citizen Portal or Student Portal before creating an account.",
                portal_name=portal_name,
                portals=PORTAL_CONFIG,
            )

        if not name or not email or not password:
            return render_template("register.html", error="All fields are required.", portal_name=portal_name, portals=PORTAL_CONFIG)
        if not re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$", email):
            return render_template("register.html", error="Enter a valid email address.", portal_name=portal_name, portals=PORTAL_CONFIG)

        cursor.execute("SELECT id FROM users WHERE LOWER(email) = LOWER(?)", (email,))
        if cursor.fetchone():
            return render_template("register.html", error="Email already exists.", portal_name=portal_name, portals=PORTAL_CONFIG)

        cursor.execute(
            "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
            (name, email, generate_password_hash(password), requested_role),
        )
        db.commit()

        session["entry_portal"] = "student" if requested_role == "student" else "citizen"
        session["category"] = forced_category_for_role(requested_role)
        flash("Account created successfully. Please log in.")
        return redirect(url_for("login"))

    return render_template("register.html", portal_name=portal_name, portals=PORTAL_CONFIG)


@app.route("/login", methods=["GET", "POST"])
def login():
    portal_name = request.args.get("portal") or session.get("entry_portal")
    if portal_name in PORTAL_CONFIG:
        session["entry_portal"] = portal_name

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        expected_portal = request.form.get("portal") or session.get("entry_portal")

        cursor.execute("SELECT * FROM users WHERE LOWER(email) = LOWER(?)", (email,))
        user = cursor.fetchone()

        if not user or not check_password_hash(user["password"], password):
            return render_template("login.html", error="Invalid email or password.", portal_name=expected_portal, portals=PORTAL_CONFIG)

        role = user["role"]
        if expected_portal == "admin" and not is_admin_role(role):
            return render_template("login.html", error="This account is not an admin account.", portal_name=expected_portal, portals=PORTAL_CONFIG)
        if expected_portal in {"citizen", "student"} and is_admin_role(role):
            return render_template("login.html", error="Admin accounts must use the Admin Portal.", portal_name=expected_portal, portals=PORTAL_CONFIG)
        if expected_portal == "citizen" and role == "student":
            return render_template("login.html", error="Student accounts should use the Student Portal.", portal_name=expected_portal, portals=PORTAL_CONFIG)
        if expected_portal == "student" and role == "citizen":
            return render_template("login.html", error="Citizen accounts should use the Citizen Portal.", portal_name=expected_portal, portals=PORTAL_CONFIG)

        set_login_session(user)
        return redirect_after_login(role)

    return render_template("login.html", portal_name=portal_name, portals=PORTAL_CONFIG)


@app.route("/category")
def category():
    required = login_required()
    if required:
        return required

    forced_category = forced_category_for_role(current_role())
    if forced_category:
        session["category"] = forced_category
        return redirect(url_for("dashboard"))

    return render_template("category.html", categories=CATEGORY_OPTIONS)


@app.route("/set_category/<cat>")
def set_category(cat):
    required = login_required()
    if required:
        return required
    if cat not in CATEGORY_OPTIONS:
        abort(404)
    if not user_can_access_category(current_role(), cat):
        abort(403)

    session["category"] = cat
    return redirect(url_for("dashboard"))


@app.route("/dashboard")
def dashboard():
    required = login_required()
    if required:
        return required

    role = current_role()
    email = session.get("email")
    category = selected_category()

    if role in USER_ROLES and not category:
        return redirect(url_for("category"))

    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status", "").strip()
    severity_filter = request.args.get("severity", "").strip()

    conditions, params = complaint_scope_conditions(role, email, category)

    if search:
        conditions.append("(complaint_id LIKE ? OR title LIKE ? OR location LIKE ? OR status LIKE ?)")
        search_value = f"%{search}%"
        params.extend([search_value, search_value, search_value, search_value])

    if status_filter in STATUS_OPTIONS:
        conditions.append("status = ?")
        params.append(status_filter)

    if severity_filter in SEVERITY_OPTIONS:
        conditions.append("severity = ?")
        params.append(severity_filter)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    cursor.execute(
        f"""
        SELECT
            id, complaint_id, title, description, location, status, severity,
            created_at, updated_at, image, user_email, priority, category,
            admin_note
        FROM complaints
        {where_clause}
        ORDER BY COALESCE(priority, 0) DESC, datetime(created_at) DESC
        """,
        params,
    )
    complaints = [dict(row) for row in cursor.fetchall()]

    total = count_complaints(role, email, category)
    pending = count_complaints(role, email, category, "Pending")
    in_progress = count_complaints(role, email, category, "In Progress")
    resolved = count_complaints(role, email, category, "Resolved")
    title, subtitle = dashboard_copy(role, category)

    return render_template(
        "dashboard.html",
        complaints=complaints,
        total=total,
        pending=pending,
        in_progress=in_progress,
        resolved=resolved,
        category_label=category_label(category),
        dashboard_title=title,
        dashboard_subtitle=subtitle,
        status_options=STATUS_OPTIONS,
        severity_options=SEVERITY_OPTIONS,
        can_submit=role in USER_ROLES,
        can_update=is_admin_role(role),
        can_view_reporter=is_admin_role(role),
        can_switch_system=role in {"admin", "super_admin", "user"},
    )


@app.route("/complaint", methods=["GET", "POST"])
def complaint():
    required = login_required()
    if required:
        return required

    role = current_role()
    if is_admin_role(role):
        flash("Admins manage complaints from the dashboard.")
        return redirect(url_for("dashboard"))

    category = selected_category()
    if not category:
        return redirect(url_for("category"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        location = request.form.get("location", "").strip()
        description = request.form.get("description", "").strip()
        severity = request.form.get("severity", "").strip()
        image = request.files.get("image")

        if not title or not location or not description or severity not in SEVERITY_OPTIONS:
            flash("Please complete all complaint fields.")
            return redirect(url_for("complaint"))

        filename = None
        if image and image.filename:
            if not allowed_file(image.filename):
                flash("Upload a valid image file: png, jpg, jpeg, gif, webp, or avif.")
                return redirect(url_for("complaint"))

            safe_name = secure_filename(image.filename)
            filename = f"{uuid.uuid4().hex}_{safe_name}"
            image.save(UPLOAD_FOLDER / filename)

        created_at = current_time()
        complaint_id = generate_complaint_id()
        cursor.execute(
            """
            INSERT INTO complaints (
                complaint_id, title, description, location, status, severity,
                created_at, updated_at, image, user_email, priority, category,
                admin_note
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                complaint_id,
                title,
                description,
                location,
                "Pending",
                severity,
                created_at,
                created_at,
                filename,
                session.get("email"),
                calculate_priority(severity, created_at),
                category,
                "",
            ),
        )
        db.commit()

        flash(f"Complaint {complaint_id} submitted successfully.")
        return redirect(url_for("dashboard"))

    return render_template("complaint.html", category_label=category_label(category), severity_options=SEVERITY_OPTIONS)


@app.route("/complaint/<int:complaint_pk>")
def complaint_detail(complaint_pk):
    required = login_required()
    if required:
        return required

    cursor.execute("SELECT * FROM complaints WHERE id = ?", (complaint_pk,))
    row = cursor.fetchone()
    if not row:
        abort(404)

    complaint_data = dict(row)
    role = current_role()
    if is_admin_role(role):
        forced_category = forced_category_for_role(role)
        if forced_category and complaint_data["category"] != forced_category:
            abort(403)
    elif complaint_data["user_email"] != session.get("email"):
        abort(403)

    return render_template(
        "complaint_detail.html",
        complaint=complaint_data,
        category_label=category_label(complaint_data["category"]),
        status_options=STATUS_OPTIONS,
        can_update=is_admin_role(role),
    )


@app.route("/update_status", methods=["POST"])
def update_status():
    role = current_role()
    if not is_admin_role(role):
        return "Unauthorized", 403

    complaint_id = request.form.get("id")
    status = request.form.get("status", "").strip()
    admin_note = request.form.get("admin_note", "").strip()

    if status not in STATUS_OPTIONS:
        flash("Invalid complaint status.")
        return redirect(url_for("dashboard"))

    cursor.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,))
    existing = cursor.fetchone()
    if not existing:
        abort(404)

    forced_category = forced_category_for_role(role)
    if forced_category and existing["category"] != forced_category:
        abort(403)

    updated_at = current_time()
    cursor.execute(
        "UPDATE complaints SET status = ?, admin_note = ?, updated_at = ? WHERE id = ?",
        (status, admin_note, updated_at, complaint_id),
    )
    db.commit()

    cursor.execute("SELECT * FROM complaints WHERE id = ?", (complaint_id,))
    updated = cursor.fetchone()

    if updated and status == "Resolved":
        try:
            sent = send_resolution_email(updated)
            flash("Status updated and resolution email sent." if sent else "Status updated. Email is skipped because mail variables are not configured.")
        except Exception as exc:
            print("Mail Error:", exc)
            flash("Status updated, but the email could not be sent.")
    else:
        flash("Complaint status updated.")

    return redirect(request.form.get("next") or url_for("dashboard"))


@app.route("/users")
def users():
    if not can_manage_users(current_role()):
        return "Unauthorized", 403

    cursor.execute("SELECT id, name, email, role FROM users ORDER BY role DESC, name ASC")
    user_rows = [dict(row) for row in cursor.fetchall()]
    return render_template("users.html", users=user_rows, role_options=ROLE_OPTIONS)


@app.route("/update_user_role", methods=["POST"])
def update_user_role():
    if not can_manage_users(current_role()):
        return "Unauthorized", 403

    email = request.form.get("email", "").strip().lower()
    new_role = request.form.get("role", "").strip()

    if email == session.get("email"):
        flash("You cannot change your own role while logged in.")
        return redirect(url_for("users"))
    if new_role not in ROLE_OPTIONS:
        flash("Invalid role selected.")
        return redirect(url_for("users"))

    cursor.execute("UPDATE users SET role = ? WHERE email = ?", (new_role, email))
    db.commit()
    flash("User role updated.")
    return redirect(url_for("users"))


@app.route("/make_admin/<email>", methods=["POST"])
def make_admin(email):
    if not can_manage_users(current_role()):
        return "Unauthorized", 403
    if email != session.get("email"):
        cursor.execute("UPDATE users SET role = 'super_admin' WHERE email = ?", (email,))
        db.commit()
        flash("User promoted to super admin.")
    return redirect(url_for("users"))


@app.route("/remove_admin/<email>", methods=["POST"])
def remove_admin(email):
    if not can_manage_users(current_role()):
        return "Unauthorized", 403
    if email != session.get("email"):
        cursor.execute("UPDATE users SET role = 'citizen' WHERE email = ?", (email,))
        db.commit()
        flash("Admin access removed.")
    return redirect(url_for("users"))


@app.route("/role")
def role():
    return redirect(url_for("dashboard"))


@app.route("/set_role/<role_name>")
def set_role(role_name):
    return redirect(url_for("complaint"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/health")
def health():
    return {"status": "ok"}


@app.errorhandler(403)
def forbidden(error):
    return render_template("error.html", code=403, message="You do not have permission to access this page."), 403


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, message="The page you requested was not found."), 404


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)

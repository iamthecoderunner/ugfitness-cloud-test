import hmac
import math
import os
import re
import secrets
from datetime import date, datetime, time, timedelta
from functools import wraps
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg
from flask import Flask, jsonify, render_template, request, session
from dotenv import load_dotenv
from itsdangerous import BadSignature, URLSafeTimedSerializer
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("APP_SECRET_KEY", "").strip()
if len(app.secret_key) < 32 or app.secret_key.lower().startswith(("replace", "change", "your")):
    raise RuntimeError("Set APP_SECRET_KEY to a randomly generated secret of at least 32 characters.")
TOKEN_MAX_AGE = int(os.environ.get("TOKEN_MAX_AGE_SECONDS", "28800"))
if TOKEN_MAX_AGE <= 0:
    raise RuntimeError("TOKEN_MAX_AGE_SECONDS must be positive.")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=True,
    PERMANENT_SESSION_LIFETIME=timedelta(seconds=TOKEN_MAX_AGE),
    MAX_CONTENT_LENGTH=64 * 1024,
)

serializer = URLSafeTimedSerializer(app.secret_key, salt="ugfitness-auth")
DUMMY_PASSWORD_HASH = generate_password_hash(secrets.token_hex(32))
PHILIPPINE_TZ = ZoneInfo("Asia/Manila")
LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW = timedelta(minutes=5)
LOGIN_LOCK_NAMESPACE = int.from_bytes(b"UGLG", "big")


# ============================================================
# DATABASE / GENERAL HELPERS
# ============================================================

class DatabaseConfigurationError(ValueError):
    pass


def get_connection():
    host = os.environ.get("DBHOST", "")
    if not re.fullmatch(r"[A-Za-z0-9._:-]+", host):
        raise DatabaseConfigurationError("Set DBHOST to a single TCP hostname or address.")
    if not os.environ.get("DBUSER") or not os.environ.get("DBPASSWORD"):
        raise DatabaseConfigurationError("Set DBUSER and DBPASSWORD.")
    if os.environ.get("SSLMODE", "verify-full") != "verify-full":
        raise DatabaseConfigurationError("Set SSLMODE to verify-full.")
    root_cert = os.environ.get("PGSSLROOTCERT", "system")
    if root_cert != "system" and (
        not Path(root_cert).is_absolute() or not Path(root_cert).is_file()
    ):
        raise DatabaseConfigurationError("Set PGSSLROOTCERT to system or a trusted absolute CA PEM path.")

    return psycopg.connect(
        host=host,
        port=os.environ.get("DBPORT"),
        dbname=os.environ.get("DBNAME", "postgres"),
        user=os.environ["DBUSER"],
        password=os.environ["DBPASSWORD"],
        sslmode="verify-full",
        sslrootcert=root_cert,
        gssencmode="disable",
        connect_timeout=5,
    )


def iso(value):
    return value.isoformat() if value else None


@app.errorhandler(BadRequest)
def invalid_request(error):
    return jsonify(status="error", message=error.description), 400


@app.errorhandler(RequestEntityTooLarge)
def request_too_large(_):
    return jsonify(status="error", message="Request body exceeds the allowed size."), 413


@app.errorhandler(psycopg.Error)
def database_failure(error):
    app.logger.error("Database request failed for %s (SQLSTATE %s).", request.endpoint, error.sqlstate)
    if isinstance(error, psycopg.OperationalError):
        return jsonify(status="error", message="Database temporarily unavailable."), 503
    return jsonify(status="error", message="Could not complete the database operation."), 500


@app.errorhandler(DatabaseConfigurationError)
def database_configuration_failure(error):
    app.logger.error("Database configuration is incomplete for %s. %s", request.endpoint, error)
    return jsonify(status="error", message="Database temporarily unavailable."), 503


@app.after_request
def response_security(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if response.mimetype == "text/html":
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
    return response


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadRequest("Send a JSON object.")
    return data


def text_field(value, label, max_length, *, required=False):
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise BadRequest(f"{label} must be text.")
    value = value.strip()
    if not value and required:
        raise BadRequest(f"{label} is required.")
    if len(value) > max_length or "\0" in value or any("\ud800" <= c <= "\udfff" for c in value):
        raise BadRequest(f"{label} must be valid text of at most {max_length} characters.")
    return value or None


def date_field(value, label):
    if value is None or value == "":
        return None
    if isinstance(value, str) and len(value) == 10:
        try:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() == value:
                return parsed
        except ValueError:
            pass
    raise BadRequest(f"{label} must be a calendar date in YYYY-MM-DD format.")


def membership_dates(data, current_start=None, current_end=None):
    start = date_field(data["membership_start"], "Membership start") if "membership_start" in data else current_start
    end = date_field(data["membership_end"], "Membership end") if "membership_end" in data else current_end
    if start and end and end < start:
        raise BadRequest("Membership end must be on or after the start.")
    return start, end


def bounded_query_integer(name, default, minimum, maximum):
    try:
        value = int(request.args.get(name, default))
    except ValueError:
        raise BadRequest(f"{name} must be an integer.") from None
    return min(max(value, minimum), maximum)


def normalize_uid(uid):
    if not isinstance(uid, str) or len(uid) > 80 or not uid.isascii():
        return None
    raw = uid.strip().upper()
    parts = re.split(r"[:\s-]+", raw)
    if len(parts) == 1 and len(raw) in (8, 14, 20):
        parts = [raw[i:i + 2] for i in range(0, len(raw), 2)]
    if len(parts) not in (4, 7, 10) or any(not re.fullmatch(r"[0-9A-F]{1,2}", part) for part in parts):
        return None
    return ":".join(p.zfill(2) for p in parts)


def rfid_uid(value):
    uid = normalize_uid(value)
    if not uid:
        raise BadRequest("Enter a 4-, 7-, or 10-byte RFID UID, such as AA:BB:CC:DD.")
    return uid


def device_identities(supplied):
    if not supplied or not supplied.isascii():
        return set()

    prefix = "DEVICE_API_KEY_"
    keys = {}
    for setting, key in os.environ.items():
        if setting.startswith(prefix):
            suffix = setting.removeprefix(prefix)
            if re.fullmatch(r"[A-Z0-9]+(?:_[A-Z0-9]+)*", suffix):
                keys[suffix.replace("_", "-")] = key

    matches = {node for node, key in keys.items() if key.isascii() and hmac.compare_digest(supplied, key)}
    legacy = os.environ.get("DEVICE_API_KEY", "")
    legacy_matches = legacy.isascii() and hmac.compare_digest(supplied, legacy)
    if matches:
        if len(matches) == 1 and not legacy_matches and re.fullmatch(r"[!-~]{32,256}", supplied):
            return matches
        return set()
    if not legacy_matches:
        return set()

    allowed = {node.strip() for node in os.environ.get("DEVICE_LEGACY_NODES", "").split(",") if node.strip()}
    if any(not re.fullmatch(r"[A-Z0-9]+(?:-[A-Z0-9]+)*", node) for node in allowed):
        return set()
    # A provisioned setting takes precedence, even when deliberately left empty to revoke access.
    return allowed - keys.keys()


def require_device(fn):
    @wraps(fn)
    def wrapped():
        identities = device_identities(request.headers.get("X-Device-Key"))
        if identities:
            data = json_body()
            node_code = text_field(data.get("node_code"), "Node code", 50, required=True)
            if node_code in identities:
                return fn(data, node_code)
        return jsonify(status="error", message="Unauthorized device"), 401
    return wrapped


def philippines_today():
    return datetime.now(PHILIPPINE_TZ).date()


def get_effective_member_status(account_status, membership_start, membership_end, today):
    if account_status != "ACTIVE":
        return "INACTIVE"
    if membership_end and membership_end < today:
        return "EXPIRED"
    if membership_start and membership_start > today:
        return "PENDING"
    return "ACTIVE"


def get_occupancy(cur):
    cur.execute("SELECT COUNT(*) FROM visits WHERE visit_status='OPEN';")
    return int(cur.fetchone()[0])


def comfort_thresholds(cur):
    cur.execute("""
        SELECT key, value FROM system_settings
        WHERE key IN ('comfort_temperature_c', 'comfort_humidity_percent');
    """)
    settings = dict(cur.fetchall())
    thresholds = {}
    for field, default in (("temperature_c", 28), ("humidity_percent", 70)):
        try:
            value = float(settings.get(f"comfort_{field}", default))
        except ValueError:
            value = math.nan
        thresholds[field] = value if math.isfinite(value) else None
    return thresholds


def crowd_status(cur, current):
    low_max, moderate_max = crowd_thresholds(cur)
    if current <= low_max:
        status = "LOW"
    elif current <= moderate_max:
        status = "MODERATE"
    else:
        status = "HIGH"
    return status, low_max, moderate_max


def crowd_thresholds(cur):
    cur.execute("SELECT key, value FROM system_settings WHERE key IN ('crowd_low_max','crowd_moderate_max');")
    thresholds = dict(cur.fetchall())
    return int(thresholds.get("crowd_low_max", 5)), int(thresholds.get("crowd_moderate_max", 10))


def audit(cur, user_id, action, entity_type=None, entity_id=None, details=None):
    cur.execute(
        """
        INSERT INTO audit_logs (user_id, action, entity_type, entity_id, details)
        VALUES (%s, %s, %s, %s, %s);
        """,
        (user_id, action, entity_type, entity_id, details),
    )


# ============================================================
# AUTHENTICATION / AUTHORIZATION
# ============================================================

ROLE_RANK = {"STAFF": 1, "MANAGEMENT": 2, "ADMIN": 3}


@app.before_request
def protect_browser_writes():
    if (
        request.method in {"GET", "HEAD", "OPTIONS"}
        or request.endpoint in {"login", "node_heartbeat", "comfort_reading", "rfid_scan"}
        or "user_id" not in session
        or request.headers.get("Authorization")
    ):
        return None
    expected = session.get("csrf_token", "")
    supplied = request.headers.get("X-CSRF-Token", "")
    if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
        return jsonify(status="error", message="Refresh or sign in again before making changes."), 403
    return None


def auth_revision(user_id, password_hash):
    # Bind signed credentials to the current password without putting its hash in them.
    message = f"ugfitness-auth-revision:{user_id}:{password_hash}".encode()
    return hmac.digest(app.secret_key.encode(), message, "sha256").hex()


def _load_user_by_id(user_id, revision):
    if type(user_id) is not int or not isinstance(revision, str) or not revision.isascii():
        return None
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, username, full_name, role, active, password_hash
                FROM users
                WHERE id=%s;
                """,
                (user_id,),
            )
            row = cur.fetchone()
    if (
        not row or not row[4] or row[3] not in ROLE_RANK
        or not hmac.compare_digest(auth_revision(user_id, row[5]), revision)
    ):
        return None
    return {
        "id": row[0],
        "username": row[1],
        "full_name": row[2],
        "role": row[3],
        "active": row[4],
    }


def current_user():
    auth = request.headers.get("Authorization", "")
    if auth:
        scheme, _, token = auth.partition(" ")
        if scheme.lower() != "bearer":
            return None
        try:
            data = serializer.loads(token.strip(), max_age=TOKEN_MAX_AGE)
        except BadSignature:
            return None
        if isinstance(data, dict):
            return _load_user_by_id(data.get("user_id"), data.get("auth_revision"))
        return None
    if "user_id" in session:
        user = _load_user_by_id(session.get("user_id"), session.get("auth_revision"))
        if not user:
            session.clear()
        return user
    return None


def require_auth(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"status": "error", "message": "Authentication required"}), 401
        request.current_user = user
        return fn(*args, **kwargs)
    return wrapped


def require_roles(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user:
                return jsonify({"status": "error", "message": "Authentication required"}), 401
            allowed_rank = max(ROLE_RANK[r] for r in roles)
            if ROLE_RANK.get(user["role"], 0) < allowed_rank:
                return jsonify({"status": "error", "message": "Insufficient role"}), 403
            request.current_user = user
            return fn(*args, **kwargs)
        return wrapped
    return decorator


@app.get("/")
def index():
    return render_template("dashboard.html")


@app.get("/api/health")
def health():
    result = {"status": "ok", "service": "UG Fitness API"}
    marker = Path(__file__).with_name("release_revision.txt")
    try:
        revision = marker.read_text(encoding="ascii").strip()
    except (FileNotFoundError, UnicodeError):
        revision = ""
    if re.fullmatch(r"[0-9a-f]{40}", revision):
        result["revision"] = revision
    return jsonify(result)


@app.get("/api/ready")
def readiness():
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                crowd_status(cur, get_occupancy(cur))
                cur.execute("SELECT id FROM users LIMIT 0;")
                cur.execute("SELECT username_key, failure_count, expires_at FROM login_failures LIMIT 0;")
    except (psycopg.Error, KeyError, ValueError):
        return jsonify({"status": "error", "message": "Database is not ready"}), 503
    return jsonify({"status": "ok"})


def record_login_failure(cur, username_key, failure_count, expires_at, now):
    cur.execute("""
        INSERT INTO login_failures (username_key, failure_count, expires_at)
        VALUES (%s, %s, %s)
        ON CONFLICT (username_key) DO UPDATE
        SET failure_count=EXCLUDED.failure_count, expires_at=EXCLUDED.expires_at;
    """, (username_key, failure_count + 1, expires_at))
    # Clean up expired buckets in bounded batches without blocking other login transactions.
    cur.execute("""
        DELETE FROM login_failures WHERE username_key IN (
            SELECT username_key
            FROM login_failures
            WHERE expires_at <= %s
            ORDER BY expires_at
            LIMIT 64
            FOR UPDATE SKIP LOCKED
        );
    """, (now,))


@app.post("/api/auth/login")
def login():
    data = request.get_json(silent=True)
    username = data.get("username") if isinstance(data, dict) else None
    password = data.get("password") if isinstance(data, dict) else None
    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"status": "error", "message": "Username and password are required"}), 400
    username = text_field(username, "Username", 80, required=True)
    if not 1 <= len(password) <= 1024 or any("\ud800" <= character <= "\udfff" for character in password):
        return jsonify({"status": "error", "message": "Invalid username or password format"}), 400

    username_key = hmac.digest(app.secret_key.encode(), f"ugfitness-login-limit:{username}".encode(), "sha256")
    with get_connection() as conn:
        with conn.cursor() as cur:
            # A two-integer transaction lock also serializes the first attempt, before a row exists.
            lock_key = int.from_bytes(username_key[:4], "big", signed=True)
            cur.execute("SELECT pg_advisory_xact_lock(%s, %s);", (LOGIN_LOCK_NAMESPACE, lock_key))
            cur.execute("""
                SELECT failure_count, expires_at FROM login_failures WHERE username_key=%s FOR UPDATE;
            """, (username_key,))
            bucket = cur.fetchone()
            cur.execute("SELECT clock_timestamp();")
            now = cur.fetchone()[0]
            failure_count, expires_at = (
                bucket if bucket and bucket[1] > now else (0, now + LOGIN_FAILURE_WINDOW)
            )
            if failure_count >= LOGIN_FAILURE_LIMIT:
                retry_after = math.ceil((expires_at - now).total_seconds())
                return (
                    jsonify(status="error", message="Too many sign-in attempts. Wait a few minutes and try again."),
                    429,
                    {"Retry-After": str(retry_after)},
                )

            cur.execute(
                """
                SELECT id, username, password_hash, full_name, role, active
                FROM users
                WHERE username=%s;
                """,
                (username,),
            )
            row = cur.fetchone()
            password_valid = check_password_hash(row[2] if row else DUMMY_PASSWORD_HASH, password)
            if not row or not row[5] or not password_valid:
                record_login_failure(cur, username_key, failure_count, expires_at, now)
                return jsonify(status="error", message="Invalid username or password"), 401
            if bucket:
                cur.execute("DELETE FROM login_failures WHERE username_key=%s;", (username_key,))

    user = {"id": row[0], "username": row[1], "full_name": row[3], "role": row[4]}
    credentials = {"user_id": user["id"], "auth_revision": auth_revision(user["id"], row[2])}
    session.clear()
    session.update(credentials)
    session["csrf_token"] = secrets.token_urlsafe(32)
    token = serializer.dumps(credentials)
    return jsonify(status="ok", user=user, token=token, expires_in=TOKEN_MAX_AGE, csrf_token=session["csrf_token"])


@app.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify({"status": "ok"})


@app.get("/api/auth/me")
@require_auth
def me():
    data = {"status": "ok", "user": request.current_user}
    if not request.headers.get("Authorization"):
        data["csrf_token"] = session.get("csrf_token")
    return jsonify(data)


# ============================================================
# DEVICE ENDPOINTS
# ============================================================

@app.post("/api/node-heartbeat")
@require_device
def node_heartbeat(data, node_code):
    firmware_version = text_field(data.get("firmware_version"), "Firmware version", 50)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE iot_nodes
                SET last_seen_at=NOW(),
                    firmware_version=COALESCE(%s, firmware_version),
                    updated_at=NOW()
                WHERE node_code=%s AND enabled=TRUE
                RETURNING node_code, node_type, last_seen_at;
                """,
                (firmware_version, node_code),
            )
            row = cur.fetchone()

    if not row:
        return jsonify({"status": "error", "message": "Unknown or disabled IoT node"}), 404
    return jsonify({
        "status": "ok",
        "node_code": row[0],
        "node_type": row[1],
        "last_seen_at": iso(row[2]),
        "message": "Heartbeat received",
    })


@app.post("/api/comfort-reading")
@require_device
def comfort_reading(data, node_code):
    if isinstance(data.get("temperature_c"), bool) or isinstance(data.get("humidity"), bool):
        raise BadRequest("Temperature and humidity must be numeric.")
    try:
        temperature_c = float(data.get("temperature_c"))
        humidity = float(data.get("humidity"))
    except (TypeError, ValueError):
        return jsonify({"status": "error", "message": "temperature_c and humidity must be numeric"}), 400

    if not -20 <= temperature_c <= 80:
        return jsonify({"status": "error", "message": "Temperature reading is outside expected range"}), 400
    if not 0 <= humidity <= 100:
        return jsonify({"status": "error", "message": "Humidity must be between 0 and 100"}), 400

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, enabled, node_type FROM iot_nodes WHERE node_code=%s FOR UPDATE;",
                (node_code,),
            )
            node = cur.fetchone()
            if not node:
                return jsonify({"status": "error", "message": "Unknown IoT node"}), 404
            node_id, enabled, node_type = node
            if node_type != "COMFORT":
                return jsonify({"status": "error", "message": "Node is not a comfort-monitoring node"}), 400
            if not enabled:
                return jsonify({"status": "error", "message": "Comfort node is disabled"}), 403

            cur.execute(
                "UPDATE iot_nodes SET last_seen_at=NOW(), updated_at=NOW() WHERE id=%s;",
                (node_id,),
            )
            cur.execute(
                """
                INSERT INTO comfort_readings (node_id, temperature_c, humidity_percent)
                VALUES (%s, %s, %s)
                RETURNING id, recorded_at, temperature_c, humidity_percent;
                """,
                (node_id, temperature_c, humidity),
            )
            reading_id, recorded_at, stored_temperature, stored_humidity = cur.fetchone()
            thresholds = comfort_thresholds(cur)
            for kind, value, limit, label in (
                ("HIGH_TEMPERATURE", stored_temperature, thresholds["temperature_c"], "temperature"),
                ("HIGH_HUMIDITY", stored_humidity, thresholds["humidity_percent"], "humidity"),
            ):
                if limit is not None and float(value) >= limit:
                    message = f"{node_code} reached the configured {label} advisory threshold."
                    cur.execute("""INSERT INTO alerts(alert_type,severity,message)
                        SELECT %s,'WARNING',%s WHERE NOT EXISTS
                        (SELECT 1 FROM alerts WHERE alert_type=%s AND message=%s AND NOT acknowledged)""",
                        (kind,message,kind,message))

    temperature_f = (temperature_c * 9.0 / 5.0) + 32.0
    return jsonify({
        "status": "ok",
        "reading_id": reading_id,
        "node_code": node_code,
        "temperature_f": round(temperature_f, 2),
        "temperature_c": round(temperature_c, 2),
        "humidity": round(humidity, 2),
        "recorded_at": iso(recorded_at),
        "message": "Comfort reading stored",
    }), 201


def log_scan(cur, node_id, uid, result_code, message):
    cur.execute(
        """
        INSERT INTO rfid_scan_events (node_id, uid, result_code, message, scanned_at)
        VALUES (%s, %s, %s, %s, clock_timestamp());
        """,
        (node_id, uid, result_code, message),
    )


@app.post("/api/rfid-scan")
@require_device
def rfid_scan(data, node_code):
    uid = rfid_uid(data.get("uid"))
    compact_uid = uid.replace(":", "")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, enabled, node_type FROM iot_nodes WHERE node_code=%s FOR UPDATE;", (node_code,))
            node = cur.fetchone()
            if not node:
                return jsonify({"status": "error", "message": "Unknown IoT node"}), 404
            node_id, enabled, node_type = node
            if node_type != "RFID":
                return jsonify({"status": "error", "message": "Node is not an RFID reader"}), 400
            if not enabled:
                return jsonify({"status": "error", "message": "RFID node is disabled"}), 403

            cur.execute("UPDATE iot_nodes SET last_seen_at=NOW(), updated_at=NOW() WHERE id=%s;", (node_id,))

            # Serialize the same UID even across readers or before a credential exists.
            cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0));", (uid,))

            cur.execute(
                """
                SELECT id, card_type, status, member_id, assigned_walkin_id
                FROM rfid_credentials WHERE uid IN (%s,%s) ORDER BY id FOR UPDATE;
                """,
                (uid, compact_uid),
            )
            credentials = cur.fetchall()
            credential = credentials[0] if len(credentials) == 1 else None

            cur.execute(
                """
                SELECT EXISTS (
                    SELECT 1 FROM rfid_scan_events
                    WHERE uid IN (%s,%s) AND scanned_at > NOW()-INTERVAL '3 seconds'
                ) OR EXISTS (
                    SELECT 1 FROM visits
                    WHERE (credential_id=%s OR member_id=%s OR walkin_id=%s) AND exit_method='MANUAL'
                      AND check_out_at > NOW()-INTERVAL '3 seconds'
                );
                """,
                (uid, compact_uid, credential[0] if credential else None,
                 credential[3] if credential else None, credential[4] if credential else None),
            )
            if cur.fetchone()[0]:
                return jsonify({"status": "ignored", "message": "Duplicate scan ignored"})

            if len(credentials) > 1:
                log_scan(cur, node_id, uid, "CARD_CONFLICT", "RFID credential requires staff review")
                return jsonify(status="error", result="CARD_CONFLICT", message="RFID credential is ambiguous."), 409
            if not credential:
                log_scan(cur, node_id, uid, "UNKNOWN_CARD", "RFID credential not registered")
                current = get_occupancy(cur)
                return jsonify({
                    "status": "error",
                    "result": "UNKNOWN_CARD",
                    "uid": uid,
                    "occupancy": current,
                    "message": "Unknown RFID card",
                }), 404

            credential_id, card_type, credential_status, member_id, walkin_id = credential

            if card_type == "PERMANENT":
                if credential_status != "ACTIVE" or not member_id:
                    log_scan(cur, node_id, uid, "CARD_INACTIVE", "Permanent RFID credential is inactive")
                    return jsonify({"status": "error", "result": "CARD_INACTIVE", "message": "RFID card is inactive"}), 403

                # Wait for an in-progress membership edit before deciding entry.
                cur.execute(
                    """
                    SELECT member_code, full_name, account_status, membership_start, membership_end
                    FROM members WHERE id=%s FOR KEY SHARE;
                    """,
                    (member_id,),
                )
                member = cur.fetchone()
                if not member:
                    return jsonify({"status": "error", "message": "Member record not found"}), 404

                member_code, full_name, account_status, membership_start, membership_end = member
                cur.execute(
                    """
                    SELECT id FROM visits
                    WHERE member_id=%s AND visit_status='OPEN'
                    ORDER BY check_in_at DESC LIMIT 1 FOR UPDATE;
                    """,
                    (member_id,),
                )
                open_visit = cur.fetchone()

                effective_status = get_effective_member_status(
                    account_status, membership_start, membership_end, philippines_today()
                )
                if not open_visit and effective_status != "ACTIVE":
                    result_code = "MEMBER_EXPIRED" if effective_status == "EXPIRED" else "MEMBER_INACTIVE"
                    message = (f"Membership starts on {iso(membership_start)}" if effective_status == "PENDING"
                               else f"Member is {effective_status.lower()}")
                    log_scan(cur, node_id, uid, result_code, f"Member status: {effective_status}")
                    return jsonify({
                        "status": "error",
                        "result": result_code,
                        "member": {
                            "member_code": member_code,
                            "full_name": full_name,
                            "membership_status": effective_status,
                            "membership_start": iso(membership_start),
                            "membership_end": iso(membership_end),
                        },
                        "occupancy": get_occupancy(cur),
                        "message": message,
                    }), 403


                if open_visit:
                    visit_id = open_visit[0]
                    cur.execute(
                        """
                        UPDATE visits SET check_out_at=clock_timestamp(), visit_status='CLOSED', exit_method='RFID'
                        WHERE id=%s;
                        """,
                        (visit_id,),
                    )
                    action = "CHECK_OUT"
                else:
                    cur.execute(
                        """
                        INSERT INTO visits (member_id, credential_id, entry_method, visit_status, check_in_at)
                        VALUES (%s, %s, 'RFID', 'OPEN', clock_timestamp())
                        ON CONFLICT (member_id) WHERE visit_status='OPEN' AND member_id IS NOT NULL DO NOTHING
                        RETURNING id;
                        """,
                        (member_id, credential_id),
                    )
                    inserted = cur.fetchone()
                    if not inserted:
                        return jsonify(status="ignored", message="Member already has an open visit")
                    visit_id = inserted[0]
                    action = "CHECK_IN"

                log_scan(cur, node_id, uid, action, f"{full_name} {'checked in' if action == 'CHECK_IN' else 'checked out'}")
                return jsonify({
                    "status": "ok",
                    "result": action,
                    "member": {
                        "member_code": member_code,
                        "full_name": full_name,
                        "membership_status": effective_status,
                        "membership_start": iso(membership_start),
                        "membership_end": iso(membership_end),
                    },
                    "visit_id": visit_id,
                    "occupancy": get_occupancy(cur),
                    "message": f"{full_name} {'checked in' if action == 'CHECK_IN' else 'checked out'}",
                })

            if card_type == "TEMPORARY":
                if credential_status == "INACTIVE":
                    log_scan(cur, node_id, uid, "CARD_INACTIVE", "Temporary RFID credential is inactive")
                    return jsonify(status="error", result="CARD_INACTIVE", message="RFID card is inactive"), 403
                if credential_status != "ASSIGNED" or not walkin_id:
                    log_scan(cur, node_id, uid, "TEMP_CARD_UNASSIGNED", "Temporary card is not assigned")
                    return jsonify({
                        "status": "error",
                        "result": "TEMP_CARD_UNASSIGNED",
                        "message": "Temporary RFID card is not assigned to a walk-in",
                    }), 409

                cur.execute("SELECT full_name FROM walkins WHERE id=%s;", (walkin_id,))
                walkin = cur.fetchone()
                if not walkin:
                    return jsonify({"status": "error", "message": "Walk-in record not found"}), 404
                walkin_name = walkin[0]

                cur.execute(
                    """
                    SELECT id FROM visits
                    WHERE walkin_id=%s AND visit_status='OPEN'
                    ORDER BY check_in_at DESC LIMIT 1 FOR UPDATE;
                    """,
                    (walkin_id,),
                )
                open_visit = cur.fetchone()

                if open_visit:
                    visit_id = open_visit[0]
                    cur.execute(
                        """
                        UPDATE visits SET check_out_at=clock_timestamp(), visit_status='CLOSED', exit_method='RFID'
                        WHERE id=%s;
                        """,
                        (visit_id,),
                    )
                    cur.execute(
                        """
                        UPDATE rfid_credentials
                        SET status='AVAILABLE', assigned_walkin_id=NULL, updated_at=NOW()
                        WHERE id=%s;
                        """,
                        (credential_id,),
                    )
                    action = "CHECK_OUT"
                else:
                    cur.execute(
                        """
                        INSERT INTO visits (walkin_id, credential_id, entry_method, visit_status, check_in_at)
                        VALUES (%s, %s, 'RFID', 'OPEN', clock_timestamp())
                        ON CONFLICT (walkin_id) WHERE visit_status='OPEN' AND walkin_id IS NOT NULL DO NOTHING
                        RETURNING id;
                        """,
                        (walkin_id, credential_id),
                    )
                    inserted = cur.fetchone()
                    if not inserted:
                        return jsonify(status="ignored", message="Walk-in already has an open visit")
                    visit_id = inserted[0]
                    action = "CHECK_IN"

                log_scan(cur, node_id, uid, action, f"Walk-in {walkin_name} {'checked in' if action == 'CHECK_IN' else 'checked out'}")
                return jsonify({
                    "status": "ok",
                    "result": action,
                    "walkin": {"id": walkin_id, "full_name": walkin_name},
                    "visit_id": visit_id,
                    "occupancy": get_occupancy(cur),
                    "message": f"{walkin_name} {'checked in' if action == 'CHECK_IN' else 'checked out'}",
                })

            return jsonify({"status": "error", "message": "Unsupported RFID credential type"}), 400


# ============================================================
# MONITORING APIS
# ============================================================

@app.get("/api/dashboard/live")
@require_auth
def dashboard_live():
    # Use one read-only snapshot so the displayed count and occupant rows agree.
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY;")
            cur.execute(
                """
                SELECT v.id, v.check_in_at, m.member_code, m.full_name, w.full_name,
                       CASE WHEN v.member_id IS NOT NULL THEN 'MEMBER' ELSE 'WALK_IN' END
                FROM visits v
                LEFT JOIN members m ON m.id=v.member_id
                LEFT JOIN walkins w ON w.id=v.walkin_id
                WHERE v.visit_status='OPEN'
                ORDER BY v.check_in_at DESC, v.id DESC;
                """
            )
            occupants = [{
                "visit_id": r[0], "check_in_at": iso(r[1]), "member_code": r[2],
                "name": r[3] if r[5] == "MEMBER" else r[4], "type": r[5],
            } for r in cur.fetchall()]
            current = len(occupants)
            status, low_max, moderate_max = crowd_status(cur, current)
            cur.execute(
                """
                SELECT e.id, e.result_code, e.message, e.scanned_at, n.node_code
                FROM rfid_scan_events e
                LEFT JOIN iot_nodes n ON n.id=e.node_id
                ORDER BY e.scanned_at DESC, e.id DESC LIMIT 20;
                """
            )
            activity = [{"id": r[0], "result": r[1], "message": r[2],
                         "scanned_at": iso(r[3]), "node_code": r[4]}
                        for r in cur.fetchall()]
    response = jsonify(status="ok", occupancy=current, crowd_status=status,
                       thresholds={"low_max": low_max, "moderate_max": moderate_max},
                       occupants=occupants, activity=activity)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/dashboard/attendance")
@require_auth
def attendance():
    as_of = datetime.now(PHILIPPINE_TZ)
    today = as_of.date()
    days = [today - timedelta(days=offset) for offset in range(7, -1, -1)]
    start = datetime.combine(days[0], time.min, PHILIPPINE_TZ)
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY;")
        cur.execute("""
            SELECT (check_in_at AT TIME ZONE 'Asia/Manila')::date AS visit_date, COUNT(*),
                   COUNT(*) FILTER (WHERE member_id IS NOT NULL),
                   COUNT(*) FILTER (WHERE walkin_id IS NOT NULL)
            FROM visits
            WHERE check_in_at >= %s AND check_in_at < %s
            GROUP BY visit_date;
        """, (start, as_of))
        counts = {day: (total, members, walkins) for day, total, members, walkins in cur.fetchall()}
    daily = []
    for day in days:
        total, members, walkins = counts.get(day, (0, 0, 0))
        daily.append(dict(date=iso(day), check_ins=total, member_check_ins=members,
                          walkin_check_ins=walkins, complete=day < today))
    return jsonify(status="ok", as_of=iso(as_of), time_zone=PHILIPPINE_TZ.key, days=daily)


@app.get("/api/occupancy")
@require_auth
def occupancy():
    with get_connection() as conn:
        with conn.cursor() as cur:
            current = get_occupancy(cur)
            status, low_max, moderate_max = crowd_status(cur, current)
    return jsonify({
        "status": "ok",
        "occupancy": current,
        "crowd_status": status,
        "thresholds": {"low_max": low_max, "moderate_max": moderate_max},
    })


@app.get("/api/occupants/current")
@require_auth
def current_occupants():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT v.id, v.check_in_at, m.member_code, m.full_name, w.full_name,
                       CASE WHEN v.member_id IS NOT NULL THEN 'MEMBER' ELSE 'WALK_IN' END
                FROM visits v
                LEFT JOIN members m ON m.id=v.member_id
                LEFT JOIN walkins w ON w.id=v.walkin_id
                WHERE v.visit_status='OPEN'
                ORDER BY v.check_in_at DESC;
                """
            )
            rows = cur.fetchall()

    occupants = [{
        "visit_id": r[0],
        "check_in_at": iso(r[1]),
        "member_code": r[2],
        "name": r[3] if r[5] == "MEMBER" else r[4],
        "type": r[5],
    } for r in rows]
    return jsonify({"status": "ok", "count": len(occupants), "occupants": occupants})


@app.get("/api/activity/recent")
@require_auth
def recent_activity():
    limit = bounded_query_integer("limit", 20, 1, 100)
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT e.id, e.uid, e.result_code, e.message, e.scanned_at, n.node_code
                FROM rfid_scan_events e
                LEFT JOIN iot_nodes n ON n.id=e.node_id
                ORDER BY e.scanned_at DESC
                LIMIT %s;
                """,
                (limit,),
            )
            rows = cur.fetchall()
    return jsonify({"status": "ok", "activity": [{
        "id": r[0], "uid": r[1], "result": r[2], "message": r[3],
        "scanned_at": iso(r[4]), "node_code": r[5]
    } for r in rows]})


def node_reporting_limits():
    return (int(os.environ.get("NODE_ONLINE_SECONDS", "60")),
            int(os.environ.get("NODE_STALE_SECONDS", "180")))


def node_status(enabled, seconds, online_s, stale_s):
    if not enabled:
        return "DISABLED"
    if seconds is None:
        return "UNKNOWN"
    if seconds <= online_s:
        return "ONLINE"
    if seconds <= stale_s:
        return "STALE"
    return "OFFLINE"


@app.get("/api/nodes")
@require_auth
def nodes():
    limits = node_reporting_limits()
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT node_code, node_type, location, firmware_version, enabled,
                       last_seen_at,
                       EXTRACT(EPOCH FROM (NOW() - last_seen_at))
                FROM iot_nodes
                ORDER BY node_code;
                """
            )
            rows = cur.fetchall()

    result = []
    for r in rows:
        result.append({
            "node_code": r[0], "node_type": r[1], "location": r[2],
            "firmware_version": r[3], "enabled": r[4],
            "node_status": node_status(r[4], r[6], *limits), "last_seen_at": iso(r[5]),
        })
    return jsonify({"status": "ok", "nodes": result})


@app.get("/api/comfort/latest")
@require_auth
def latest_comfort():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT n.node_code, n.location, n.last_seen_at,
                       c.temperature_c, c.humidity_percent, c.recorded_at,
                       EXTRACT(EPOCH FROM (NOW() - c.recorded_at))
                FROM iot_nodes n
                LEFT JOIN LATERAL (
                    SELECT temperature_c, humidity_percent, recorded_at
                    FROM comfort_readings
                    WHERE node_id=n.id
                    ORDER BY recorded_at DESC, id DESC LIMIT 1
                ) c ON TRUE
                WHERE n.node_code='COMFORT-01';
                """
            )
            row = cur.fetchone()
            thresholds = comfort_thresholds(cur) if row else None

    if not row:
        return jsonify({"status": "error", "message": "COMFORT-01 not found"}), 404
    if row[3] is None:
        return jsonify({
            "status": "ok", "node_code": row[0], "location": row[1],
            "reading": None, "last_seen_at": iso(row[2]),
            "advisory_thresholds": thresholds,
        })
    c = float(row[3])
    h = float(row[4])
    return jsonify({
        "status": "ok", "node_code": row[0], "location": row[1],
        "temperature_f": round(c * 9 / 5 + 32, 2),
        "temperature_c": round(c, 2),
        "humidity": round(h, 2),
        "recorded_at": iso(row[5]),
        "sample_age_seconds": max(0, int(row[6])),
        "last_seen_at": iso(row[2]),
        "advisory_thresholds": thresholds,
    })


@app.get("/api/comfort/history")
@require_auth
def comfort_history():
    hours = bounded_query_integer("hours", 24, 1, 168)
    limit = bounded_query_integer("limit", 200, 1, 1000)
    bucket = request.args.get("bucket_minutes")
    if bucket is not None and bucket not in {"1", "5", "15", "60"}:
        raise BadRequest("bucket_minutes must be 1, 5, 15, or 60.")
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT NOW() - (%s * INTERVAL '1 hour'), NOW();", (hours,))
            start, end = cur.fetchone()
            if bucket:
                cur.execute(
                    """
                    SELECT avg(c.temperature_c), avg(c.humidity_percent),
                           date_bin(%s * INTERVAL '1 minute', c.recorded_at,
                                    TIMESTAMPTZ '2000-01-01 00:00:00+00') AS bucket_start,
                           COUNT(*)
                    FROM comfort_readings c
                    JOIN iot_nodes n ON n.id=c.node_id
                    WHERE n.node_code='COMFORT-01'
                      AND c.recorded_at >= %s AND c.recorded_at < %s
                    GROUP BY bucket_start ORDER BY bucket_start DESC LIMIT %s;
                    """,
                    (int(bucket), start, end, limit + 1),
                )
            else:
                cur.execute(
                    """
                    SELECT c.temperature_c, c.humidity_percent, c.recorded_at
                    FROM comfort_readings c
                    JOIN iot_nodes n ON n.id=c.node_id
                    WHERE n.node_code='COMFORT-01'
                      AND c.recorded_at >= %s AND c.recorded_at < %s
                    ORDER BY c.recorded_at DESC, c.id DESC LIMIT %s;
                    """,
                    (start, end, limit + 1),
                )
            rows = cur.fetchall()
            thresholds = comfort_thresholds(cur)
    readings = [{
        "temperature_c": float(r[0]),
        "temperature_f": round(float(r[0]) * 9 / 5 + 32, 2),
        "humidity": float(r[1]),
        "recorded_at": iso(r[2]),
        **({"sample_count": r[3]} if bucket else {}),
    } for r in reversed(rows[:limit])]
    return jsonify(status="ok", readings=readings, advisory_thresholds=thresholds,
                   window=dict(start=iso(start), end=iso(end), truncated=len(rows) > limit))


# ============================================================
# MEMBER MANAGEMENT
# ============================================================

@app.get("/api/members")
@require_auth
def members_list():
    search = text_field(request.args.get("search"), "Search", 150) or ""
    status = request.args.get("status", "")
    if status not in ("", "ACTIVE", "PENDING", "EXPIRED", "INACTIVE"):
        raise BadRequest("Unknown membership status filter.")
    today = philippines_today()
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT m.id, m.member_code, m.full_name, m.membership_start, m.membership_end,
                       m.account_status, m.contact_number, m.notes, r.uid
                FROM members m
                LEFT JOIN rfid_credentials r
                  ON r.member_id=m.id AND r.card_type='PERMANENT' AND r.status='ACTIVE'
                WHERE strpos(lower(m.member_code), lower(%s)) > 0
                   OR strpos(lower(m.full_name), lower(%s)) > 0
                ORDER BY m.full_name, m.id;
                """,
                (search, search),
            )
            rows = cur.fetchall()

    out = []
    for r in rows:
        effective = get_effective_member_status(r[5], r[3], r[4], today)
        if status and status != effective:
            continue
        out.append({
            "id": r[0], "member_code": r[1], "full_name": r[2],
            "membership_start": iso(r[3]), "membership_end": iso(r[4]),
            "account_status": r[5],
            "effective_status": effective,
            "contact_number": r[6], "notes": r[7], "rfid_uid": r[8],
        })
    return jsonify({"status": "ok", "members": out})


@app.post("/api/members")
@require_roles("STAFF")
def member_create():
    data = json_body()
    member_code = text_field(data.get("member_code"), "Member code", 50, required=True)
    full_name = text_field(data.get("full_name"), "Full name", 150, required=True)
    contact = text_field(data.get("contact_number"), "Contact number", 30)
    notes = text_field(data.get("notes"), "Notes", 2000)
    status = data.get("account_status", "ACTIVE")
    if status not in ("ACTIVE", "INACTIVE"):
        raise BadRequest("Account status must be ACTIVE or INACTIVE.")
    start, end = membership_dates(data)

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO members
                    (member_code, full_name, membership_start, membership_end,
                     account_status, contact_number, notes)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id;
                    """,
                    (member_code, full_name, start, end, status, contact, notes),
                )
                member_id = cur.fetchone()[0]
                audit(cur, request.current_user["id"], "MEMBER_CREATE", "member", member_id, member_code)
        return jsonify({"status": "ok", "id": member_id}), 201
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "error", "message": "member_code already exists"}), 409


@app.put("/api/members/<int:member_id>")
@require_roles("STAFF")
def member_update(member_id):
    data = json_body()
    status = data.get("account_status")
    if "account_status" in data and status not in ("ACTIVE", "INACTIVE"):
        raise BadRequest("Account status must be ACTIVE or INACTIVE.")
    full_name = (text_field(data["full_name"], "Full name", 150, required=True)
                 if "full_name" in data else None)
    contact = text_field(data.get("contact_number"), "Contact number", 30)
    notes = text_field(data.get("notes"), "Notes", 2000)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT membership_start, membership_end FROM members WHERE id=%s FOR UPDATE;", (member_id,))
            existing_dates = cur.fetchone()
            if not existing_dates:
                return jsonify(status="error", message="Member not found"), 404
            changes_dates = "membership_start" in data or "membership_end" in data
            start, end = membership_dates(data, *existing_dates) if changes_dates else existing_dates
            cur.execute(
                """
                UPDATE members
                SET full_name=COALESCE(%s, full_name),
                    membership_start=%s,
                    membership_end=%s,
                    account_status=COALESCE(%s, account_status),
                    contact_number=CASE WHEN %s THEN %s ELSE contact_number END,
                    notes=CASE WHEN %s THEN %s ELSE notes END,
                    updated_at=NOW()
                WHERE id=%s
                """,
                (
                    full_name, start, end, status,
                    "contact_number" in data, contact,
                    "notes" in data, notes, member_id,
                ),
            )
            audit(cur, request.current_user["id"], "MEMBER_UPDATE", "member", member_id, None)
    return jsonify({"status": "ok"})


@app.post("/api/members/<int:member_id>/assign-rfid")
@require_roles("STAFF")
def assign_member_rfid(member_id):
    uid = rfid_uid(json_body().get("uid"))
    aliases = (uid, uid.replace(":", ""))

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM members WHERE id=%s FOR NO KEY UPDATE;", (member_id,))
                if not cur.fetchone():
                    return jsonify({"status": "error", "message": "Member not found"}), 404

                cur.execute(
                    """
                    SELECT id, uid, card_type, member_id, status FROM rfid_credentials
                    WHERE uid IN (%s,%s) OR (member_id=%s AND card_type='PERMANENT')
                    ORDER BY id FOR UPDATE;
                    """,
                    (*aliases, member_id),
                )
                matches = [card for card in cur.fetchall() if card[1] in aliases]
                if len(matches) > 1:
                    return jsonify(status="error", message="Conflicting entries exist for this RFID UID."), 409
                existing = matches[0] if matches else None
                if existing and existing[2] != "PERMANENT":
                    return jsonify({"status": "error", "message": "UID belongs to a temporary card"}), 409
                if existing and existing[3] not in (None, member_id):
                    return jsonify({"status": "error", "message": "UID belongs to another member"}), 409
                if existing and existing[3] == member_id and existing[4] == "ACTIVE":
                    return jsonify(status="ok", uid=uid)
                cur.execute("SELECT 1 FROM visits WHERE member_id=%s AND visit_status='OPEN';", (member_id,))
                if cur.fetchone():
                    return jsonify(status="error", message="Close the member's open visit before replacing the card."), 409

                cur.execute(
                    """
                    UPDATE rfid_credentials
                    SET status='INACTIVE', member_id=NULL, updated_at=NOW()
                    WHERE member_id=%s AND card_type='PERMANENT';
                    """,
                    (member_id,),
                )
                if existing:
                    cur.execute(
                        """
                        UPDATE rfid_credentials
                        SET status='ACTIVE', member_id=%s, assigned_walkin_id=NULL, updated_at=NOW()
                        WHERE id=%s;
                        """,
                        (member_id, existing[0]),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO rfid_credentials
                        (uid, card_type, status, member_id)
                        VALUES (%s, 'PERMANENT', 'ACTIVE', %s);
                        """,
                        (uid, member_id),
                    )
                audit(cur, request.current_user["id"], "RFID_ASSIGN_MEMBER", "member", member_id, uid)

    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "error", "message": "UID is already registered"}), 409

    return jsonify({"status": "ok", "uid": uid})


# ============================================================
# WALK-IN / TEMPORARY RFID MANAGEMENT
# ============================================================

@app.get("/api/rfid/temp-cards")
@require_auth
def temp_cards():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT r.id, r.uid, r.status, r.assigned_walkin_id, w.full_name,
                       EXISTS(SELECT 1 FROM visits v WHERE v.walkin_id=w.id AND v.visit_status='OPEN')
                FROM rfid_credentials r
                LEFT JOIN walkins w ON w.id=r.assigned_walkin_id
                WHERE r.card_type='TEMPORARY'
                ORDER BY r.uid;
                """
            )
            rows = cur.fetchall()
    return jsonify({"status": "ok", "cards": [{
        "id": r[0], "uid": r[1], "card_status": r[2],
        "assigned_walkin_id": r[3], "assigned_to": r[4], "checked_in": r[5],
    } for r in rows]})


@app.post("/api/rfid/temp-cards")
@require_roles("STAFF")
def temp_card_register():
    uid = rfid_uid(json_body().get("uid"))
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO rfid_credentials (uid, card_type, status)
                    SELECT %s, 'TEMPORARY', 'AVAILABLE'
                    WHERE NOT EXISTS (SELECT 1 FROM rfid_credentials WHERE uid IN (%s,%s))
                    RETURNING id;
                    """,
                    (uid, uid, uid.replace(":", "")),
                )
                inserted = cur.fetchone()
                if not inserted:
                    return jsonify(status="error", message="RFID UID already exists"), 409
                card_id = inserted[0]
                audit(cur, request.current_user["id"], "TEMP_CARD_REGISTER", "rfid_credential", card_id, uid)
        return jsonify({"status": "ok", "id": card_id, "uid": uid}), 201
    except psycopg.errors.UniqueViolation:
        return jsonify({"status": "error", "message": "RFID UID already exists"}), 409


@app.post("/api/rfid/temp-cards/<int:card_id>/release")
@require_roles("STAFF")
def release_unused_temp_card(card_id):
    data = json_body()
    reason = text_field(data.get("reason"), "Release reason", 500, required=True)
    walkin_id = data.get("walkin_id")
    if type(walkin_id) is not int or walkin_id <= 0:
        raise BadRequest("Select the walk-in assignment to release.")
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT status, assigned_walkin_id FROM rfid_credentials
            WHERE id=%s AND card_type='TEMPORARY' FOR UPDATE;""", (card_id,),
        )
        card = cur.fetchone()
        if not card:
            return jsonify(status="error", message="Temporary card not found"), 404
        if card != ("ASSIGNED", walkin_id):
            return jsonify(status="error", message="The card assignment changed. Refresh Walk-ins and try again."), 409
        cur.execute("SELECT 1 FROM visits WHERE walkin_id=%s AND visit_status='OPEN';", (walkin_id,))
        if cur.fetchone():
            return jsonify(status="error", message="Use checkout to close the open walk-in visit."), 409
        cur.execute(
            "UPDATE rfid_credentials SET status='AVAILABLE', assigned_walkin_id=NULL, updated_at=NOW() WHERE id=%s;",
            (card_id,),
        )
        audit(cur, request.current_user["id"], "TEMP_CARD_RELEASE", "rfid_credential", card_id,
              f"Walk-in {walkin_id}: {reason}")
    return jsonify(status="ok")


@app.get("/api/walkins")
@require_auth
def walkins_list():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT w.id, w.full_name, w.contact_number, w.notes, w.created_at,
                       r.uid, r.status
                FROM walkins w
                LEFT JOIN rfid_credentials r ON r.assigned_walkin_id=w.id
                ORDER BY w.created_at DESC
                LIMIT 100;
                """
            )
            rows = cur.fetchall()
    return jsonify({"status": "ok", "walkins": [{
        "id": r[0], "full_name": r[1], "contact_number": r[2],
        "notes": r[3], "created_at": iso(r[4]), "rfid_uid": r[5], "card_status": r[6],
    } for r in rows]})


@app.post("/api/walkins")
@require_roles("STAFF")
def walkin_create():
    data = json_body()
    full_name = text_field(data.get("full_name"), "Full name", 150, required=True)
    temp_uid = rfid_uid(data.get("temp_uid"))
    contact = text_field(data.get("contact_number"), "Contact number", 30)
    notes = text_field(data.get("notes"), "Notes", 2000)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, status, card_type FROM rfid_credentials
                WHERE uid IN (%s,%s) ORDER BY id FOR UPDATE;
                """,
                (temp_uid, temp_uid.replace(":", "")),
            )
            cards = cur.fetchall()
            if len(cards) > 1:
                return jsonify(status="error", message="Conflicting entries exist for this RFID UID."), 409
            if not cards or cards[0][2] != "TEMPORARY":
                return jsonify({"status": "error", "message": "Temporary card is not registered"}), 404
            card = cards[0]
            if card[1] != "AVAILABLE":
                return jsonify({"status": "error", "message": "Temporary card is not available"}), 409

            cur.execute(
                """
                INSERT INTO walkins (full_name, contact_number, notes)
                VALUES (%s, %s, %s)
                RETURNING id;
                """,
                (full_name, contact, notes),
            )
            walkin_id = cur.fetchone()[0]
            cur.execute(
                """
                UPDATE rfid_credentials
                SET status='ASSIGNED', assigned_walkin_id=%s, updated_at=NOW()
                WHERE id=%s;
                """,
                (walkin_id, card[0]),
            )
            audit(cur, request.current_user["id"], "WALKIN_CREATE_ASSIGN_CARD", "walkin", walkin_id, temp_uid)

    return jsonify({"status": "ok", "walkin_id": walkin_id, "temp_uid": temp_uid}), 201


# ============================================================
# MANUAL CORRECTIONS / SETTINGS / AUDIT
# ============================================================

@app.post("/api/visits/<int:visit_id>/force-checkout")
@require_roles("STAFF")
def force_checkout(visit_id):
    reason = text_field(json_body().get("reason"), "Correction reason", 500, required=True)

    with get_connection() as conn:
        with conn.cursor() as cur:
            # A legacy visit may reference a card that has since been replaced.
            # Lock both historical and current cards before the visit, in ID order.
            cur.execute(
                """
                SELECT c.id FROM rfid_credentials c
                JOIN visits v ON v.credential_id=c.id
                  OR (c.card_type='PERMANENT' AND c.status='ACTIVE' AND c.member_id=v.member_id)
                  OR (c.card_type='TEMPORARY' AND c.status='ASSIGNED' AND c.assigned_walkin_id=v.walkin_id)
                WHERE v.id=%s ORDER BY c.id FOR UPDATE OF c;
                """,
                (visit_id,),
            )
            cur.execute(
                """
                UPDATE visits
                SET check_out_at=clock_timestamp(), visit_status='CLOSED', exit_method='MANUAL'
                WHERE id=%s AND visit_status='OPEN'
                RETURNING walkin_id;
                """,
                (visit_id,),
            )
            row = cur.fetchone()
            if not row:
                cur.execute("SELECT id FROM visits WHERE id=%s;", (visit_id,))
                if cur.fetchone():
                    return jsonify({"status": "error", "message": "Visit is already closed"}), 409
                return jsonify({"status": "error", "message": "Visit not found"}), 404

            walkin_id = row[0]
            if walkin_id:
                cur.execute(
                    """
                    UPDATE rfid_credentials
                    SET status='AVAILABLE', assigned_walkin_id=NULL, updated_at=NOW()
                    WHERE card_type='TEMPORARY' AND status='ASSIGNED' AND assigned_walkin_id=%s;
                    """,
                    (walkin_id,),
                )

            cur.execute(
                """
                INSERT INTO visit_corrections (visit_id, user_id, action, reason)
                VALUES (%s, %s, 'FORCE_CHECK_OUT', %s);
                """,
                (visit_id, request.current_user["id"], reason),
            )
            audit(cur, request.current_user["id"], "VISIT_FORCE_CHECKOUT", "visit", visit_id, reason)

    return jsonify({"status": "ok"})


@app.get("/api/settings/crowd")
@require_auth
def crowd_settings_get():
    with get_connection() as conn:
        with conn.cursor() as cur:
            low, moderate = crowd_thresholds(cur)
    return jsonify({"status": "ok", "low_max": low, "moderate_max": moderate})


@app.put("/api/settings/crowd")
@require_roles("MANAGEMENT")
def crowd_settings_put():
    data = json_body()
    low, moderate = data.get("low_max"), data.get("moderate_max")
    if type(low) is not int or type(moderate) is not int:
        raise BadRequest("Thresholds must be integers.")
    if not 0 <= low < moderate <= 2_147_483_647:
        return jsonify({"status": "error", "message": "Require 0 <= low_max < moderate_max"}), 400

    with get_connection() as conn:
        with conn.cursor() as cur:
            for key, value in (("crowd_low_max", low), ("crowd_moderate_max", moderate)):
                cur.execute(
                    """
                    INSERT INTO system_settings (key, value, description, updated_at)
                    VALUES (%s, %s, 'Configurable crowd advisory threshold', NOW())
                    ON CONFLICT (key)
                    DO UPDATE SET value=EXCLUDED.value, updated_at=NOW();
                    """,
                    (key, str(value)),
                )
            audit(cur, request.current_user["id"], "CROWD_THRESHOLDS_UPDATE", "system_settings", None, f"{low}/{moderate}")

    return jsonify({"status": "ok", "low_max": low, "moderate_max": moderate})


@app.get("/api/audit/recent")
@require_roles("MANAGEMENT")
def audit_recent():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT a.id, a.action, a.entity_type, a.entity_id, a.details, a.created_at,
                       u.full_name
                FROM audit_logs a
                LEFT JOIN users u ON u.id=a.user_id
                ORDER BY a.created_at DESC
                LIMIT 100;
                """
            )
            rows = cur.fetchall()
    return jsonify({"status": "ok", "audit": [{
        "id": r[0], "action": r[1], "entity_type": r[2], "entity_id": r[3],
        "details": r[4], "created_at": iso(r[5]), "user": r[6],
    } for r in rows]})



@app.get("/api/alerts")
@require_auth
def open_alerts():
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,severity,message,created_at FROM alerts WHERE NOT acknowledged
            ORDER BY created_at DESC,id DESC LIMIT 100""")
        rows = cur.fetchall()
    return jsonify(status="ok", alerts=[
        dict(id=row[0], severity=row[1], message=row[2], created_at=iso(row[3])) for row in rows
    ])


@app.post("/api/alerts/<int:alert_id>/ack")
@require_roles("STAFF")
def acknowledge_alert(alert_id):
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute("UPDATE alerts SET acknowledged=true,acknowledged_at=NOW() WHERE id=%s AND NOT acknowledged",(alert_id,))
        if cur.rowcount:
            audit(cur,request.current_user["id"],"ALERT_ACK","alert",alert_id)
        else:
            cur.execute("SELECT 1 FROM alerts WHERE id=%s;", (alert_id,))
            if not cur.fetchone():
                return jsonify(status="error", message="Alert not found"), 404
    return jsonify(status="ok")


@app.get("/floor")
def floor_board():
    return render_template("floor.html", environment='Facility monitor')


def floor_response(people, crowd, sample, scan, remote=False, reporting=None):
    feedback = None
    if scan:
        feedback = {"CHECK_IN": "Check-in recorded", "CHECKED_IN": "Check-in recorded",
                    "CHECK_OUT": "Checkout recorded", "CHECKED_OUT": "Checkout recorded"}.get(
                        scan[0], "Please see the front desk")
    age = max(0, int(sample[2])) if sample else None
    label = None
    if age is not None:
        label = "Sample received within the last minute" if age < 60 else f"Last sample {age // 60} min ago"
    payload = dict(people=people, crowd=crowd.title(), celsius=float(sample[0]) if sample else None,
                   humidity=float(sample[1]) if sample else None, sample_label=label)
    if remote:
        payload.update(recorded_at=iso(sample[3]) if sample else None, sample_age_seconds=age)
    else:
        payload["feedback"] = feedback
    if reporting is not None:
        payload["reporting"] = reporting
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    return response


def floor_reporting(cur):
    limits = node_reporting_limits()
    cur.execute("""
        SELECT node_type, enabled, EXTRACT(EPOCH FROM (NOW() - last_seen_at)), node_code = 'COMFORT-01'
        FROM iot_nodes WHERE node_type = 'RFID' OR node_code = 'COMFORT-01';
    """)
    readers = []
    sensor_online = False
    for kind, enabled, seconds, is_sensor in cur.fetchall():
        online = node_status(enabled, seconds, *limits) == "ONLINE"
        if kind == "RFID" and enabled:
            readers.append(online)
        if is_sensor:
            sensor_online = online
    return dict(reader=bool(readers) and all(readers), sensor=sensor_online)


@app.get("/api/floor")
def api_floor():
    remote = request.args.get("view") == "remote"
    with_reporting = request.args.get("context") == "1"
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY;")
            people = get_occupancy(cur)
            crowd, _, _ = crowd_status(cur, people)
            cur.execute("""
                SELECT c.temperature_c, c.humidity_percent,
                       EXTRACT(EPOCH FROM NOW()-c.recorded_at), c.recorded_at
                FROM comfort_readings c JOIN iot_nodes n ON n.id=c.node_id
                WHERE n.node_code='COMFORT-01'
                ORDER BY c.recorded_at DESC, c.id DESC LIMIT 1;
                """)
            sample = cur.fetchone()
            reporting = floor_reporting(cur) if with_reporting else None
            scan = None
            if not remote:
                cur.execute("""SELECT result_code FROM rfid_scan_events WHERE scanned_at >= NOW()-INTERVAL '8 seconds'
                    ORDER BY scanned_at DESC, id DESC LIMIT 1""")
                scan = cur.fetchone()
    return floor_response(people, crowd, sample, scan, remote=remote, reporting=reporting)

import csv
import hashlib
import hmac
import os
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from io import BytesIO, StringIO
from urllib.parse import quote, urlencode

import qrcode
from flask import Flask, Response, jsonify, render_template, request, send_file

DEFAULT_DB_PATH = os.environ.get("DB_PATH", "attendance.db")
DEFAULT_SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DB_PATH=DEFAULT_DB_PATH,
        SECRET_KEY=DEFAULT_SECRET_KEY,
        BASE_URL=os.environ.get("BASE_URL", "").rstrip("/"),
    )
    if test_config:
        app.config.update(test_config)

    init_db(app.config["DB_PATH"])

    def get_conn():
        conn = sqlite3.connect(app.config["DB_PATH"])
        conn.row_factory = sqlite3.Row
        return conn

    def make_signature(event_id, exp):
        payload = f"{event_id}:{exp}".encode("utf-8")
        key = app.config["SECRET_KEY"].encode("utf-8")
        return hmac.new(key, payload, hashlib.sha256).hexdigest()

    def verify_signature(event_id, exp_raw, sig):
        if not exp_raw and not sig:
            return True, None
        if not exp_raw or not sig:
            return False, "유효하지 않은 QR 코드 토큰입니다."
        try:
            exp = int(exp_raw)
        except ValueError:
            return False, "만료 시각 형식이 올바르지 않습니다."
        expected = make_signature(event_id, exp)
        if not hmac.compare_digest(expected, sig):
            return False, "QR 코드 서명이 일치하지 않습니다."
        if int(time.time()) > exp:
            return False, "만료된 QR 코드입니다. 새 QR 코드를 발급받으세요."
        return True, None

    def normalize_field(value, max_len=100):
        if value is None:
            return ""
        return str(value).strip()[:max_len]

    def wants_json():
        return (
            request.args.get("format") == "json"
            or request.is_json
            or (
                request.accept_mimetypes.accept_json
                and not request.accept_mimetypes.accept_html
            )
        )

    def record_checkin(event_id, attendee):
        checked_in_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn = get_conn()
        try:
            cursor = conn.execute(
                """
                INSERT INTO attendance (event_id, attendee, checked_in_at)
                VALUES (?, ?, ?)
                """,
                (event_id, attendee, checked_in_at),
            )
            conn.commit()
            return (
                {
                    "status": "success",
                    "message": "출석이 완료되었습니다.",
                    "record": {
                        "id": cursor.lastrowid,
                        "event_id": event_id,
                        "attendee": attendee,
                        "checked_in_at": checked_in_at,
                    },
                },
                201,
            )
        except sqlite3.IntegrityError:
            return (
                {
                    "status": "duplicate",
                    "message": "이미 해당 이벤트에 출석 체크된 사용자입니다.",
                },
                409,
            )
        finally:
            conn.close()

    def build_checkin_url(event_id, ttl_minutes=0):
        base_url = app.config["BASE_URL"] or request.host_url.rstrip("/")
        params = {"event_id": event_id}
        if ttl_minutes and ttl_minutes > 0:
            exp = int(time.time()) + int(ttl_minutes) * 60
            params["exp"] = str(exp)
            params["sig"] = make_signature(event_id, exp)
        return f"{base_url}/checkin?{urlencode(params)}"

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/generate_qr", methods=["POST"])
    def generate_qr():
        payload = request.get_json(silent=True) or {}
        event_id = normalize_field(payload.get("event_id"))
        if not event_id:
            return (
                jsonify({"status": "error", "message": "이벤트 ID를 입력하세요."}),
                400,
            )

        ttl_raw = payload.get("ttl_minutes", 0)
        try:
            ttl_minutes = int(ttl_raw) if ttl_raw not in (None, "") else 0
        except (TypeError, ValueError):
            return (
                jsonify({"status": "error", "message": "유효시간은 정수(분)여야 합니다."}),
                400,
            )
        if ttl_minutes < 0 or ttl_minutes > 60 * 24 * 30:
            return (
                jsonify({"status": "error", "message": "유효시간은 0~43200분 범위여야 합니다."}),
                400,
            )

        checkin_url = build_checkin_url(event_id, ttl_minutes=ttl_minutes)

        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=4,
        )
        qr.add_data(checkin_url)
        qr.make(fit=True)

        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, "PNG")
        buffer.seek(0)

        response = send_file(
            buffer,
            mimetype="image/png",
            as_attachment=False,
            download_name=f"qr_{event_id}.png",
        )
        response.headers["X-Checkin-Url"] = checkin_url
        return response

    @app.route("/checkin", methods=["GET", "POST"])
    def checkin():
        if request.method == "POST":
            payload = request.get_json(silent=True) if request.is_json else request.form
            payload = payload or {}
            event_id = normalize_field(payload.get("event_id"))
            attendee = normalize_field(payload.get("attendee"))
            exp_raw = payload.get("exp")
            sig = payload.get("sig")
        else:
            event_id = normalize_field(request.args.get("event_id"))
            attendee = normalize_field(request.args.get("attendee"))
            exp_raw = request.args.get("exp")
            sig = request.args.get("sig")

        if not event_id:
            body = {"status": "error", "message": "이벤트 ID가 누락되었습니다."}
            if wants_json():
                return jsonify(body), 400
            return render_template("checkin.html", error=body["message"], event_id=""), 400

        valid, err = verify_signature(event_id, exp_raw, sig)
        if not valid:
            body = {"status": "error", "message": err}
            if wants_json():
                return jsonify(body), 403
            return render_template("checkin.html", error=err, event_id=event_id), 403

        if request.method == "GET" and not attendee:
            if wants_json():
                return (
                    jsonify(
                        {
                            "status": "error",
                            "message": "참가자 이름 또는 ID(attendee)가 필요합니다.",
                        }
                    ),
                    400,
                )
            return render_template(
                "checkin.html",
                event_id=event_id,
                exp=exp_raw or "",
                sig=sig or "",
            )

        if not attendee:
            body = {"status": "error", "message": "이름 또는 학번/ID를 입력하세요."}
            if wants_json():
                return jsonify(body), 400
            return (
                render_template(
                    "checkin.html",
                    event_id=event_id,
                    exp=exp_raw or "",
                    sig=sig or "",
                    error=body["message"],
                ),
                400,
            )

        result, status_code = record_checkin(event_id, attendee)
        if wants_json():
            return jsonify(result), status_code

        if status_code == 201:
            return (
                render_template(
                    "checkin.html",
                    event_id=event_id,
                    success=result["message"],
                    record=result["record"],
                ),
                201,
            )
        return (
            render_template(
                "checkin.html",
                event_id=event_id,
                exp=exp_raw or "",
                sig=sig or "",
                error=result["message"],
            ),
            status_code,
        )

    @app.route("/attendance", methods=["GET"])
    def attendance():
        event_id = normalize_field(request.args.get("event_id"))
        conn = get_conn()
        try:
            if event_id:
                rows = conn.execute(
                    """
                    SELECT id, event_id, attendee, checked_in_at
                    FROM attendance
                    WHERE event_id = ?
                    ORDER BY checked_in_at DESC, id DESC
                    """,
                    (event_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, event_id, attendee, checked_in_at
                    FROM attendance
                    ORDER BY checked_in_at DESC, id DESC
                    """
                ).fetchall()
        finally:
            conn.close()

        records = [dict(row) for row in rows]
        return jsonify(
            {
                "event_id": event_id or None,
                "count": len(records),
                "records": records,
            }
        )

    @app.route("/events", methods=["GET"])
    def events():
        conn = get_conn()
        try:
            rows = conn.execute(
                """
                SELECT event_id, COUNT(*) AS count, MAX(checked_in_at) AS last_checked_in_at
                FROM attendance
                GROUP BY event_id
                ORDER BY last_checked_in_at DESC
                """
            ).fetchall()
        finally:
            conn.close()
        return jsonify([dict(row) for row in rows])

    @app.route("/attendance/export", methods=["GET"])
    def export_attendance():
        event_id = normalize_field(request.args.get("event_id"))
        conn = get_conn()
        try:
            if event_id:
                rows = conn.execute(
                    """
                    SELECT id, event_id, attendee, checked_in_at
                    FROM attendance
                    WHERE event_id = ?
                    ORDER BY checked_in_at ASC, id ASC
                    """,
                    (event_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, event_id, attendee, checked_in_at
                    FROM attendance
                    ORDER BY checked_in_at ASC, id ASC
                    """
                ).fetchall()
        finally:
            conn.close()

        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow(["id", "event_id", "attendee", "checked_in_at"])
        for row in rows:
            writer.writerow(
                [row["id"], row["event_id"], row["attendee"], row["checked_in_at"]]
            )

        raw_filename = f"attendance_{event_id}.csv" if event_id else "attendance_all.csv"
        safe_ascii = "".join(c if c.isascii() and (c.isalnum() or c in "._-") else "_" for c in raw_filename)
        disposition = f'attachment; filename="{safe_ascii}"; filename*=UTF-8\'\'{quote(raw_filename)}'
        return Response(
            "\ufeff" + buf.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": disposition},
        )

    @app.route("/attendance/<int:record_id>", methods=["DELETE"])
    def delete_attendance(record_id):
        conn = get_conn()
        try:
            cursor = conn.execute("DELETE FROM attendance WHERE id = ?", (record_id,))
            conn.commit()
            if cursor.rowcount == 0:
                return jsonify({"status": "error", "message": "기록을 찾을 수 없습니다."}), 404
        finally:
            conn.close()
        return jsonify({"status": "success", "deleted_id": record_id})

    return app


def init_db(db_path=DEFAULT_DB_PATH):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL,
                attendee TEXT NOT NULL,
                checked_in_at TEXT NOT NULL,
                UNIQUE(event_id, attendee)
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


app = create_app()

if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "0").lower() in ("1", "true", "yes")
    port = int(os.environ.get("PORT", "5000"))
    host = os.environ.get("HOST", "0.0.0.0")
    app.run(host=host, port=port, debug=debug)

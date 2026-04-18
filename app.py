import os
import sqlite3
from datetime import datetime
from flask import Flask, g, redirect, render_template, request, url_for, flash, abort

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "ats.db")

STAGES = ["応募受付", "書類選考", "一次面接", "二次面接", "最終面接", "内定", "入社", "不採用", "辞退"]

app = Flask(__name__)
app.secret_key = os.environ.get("ATS_SECRET", "dev-secret-change-me")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            department TEXT,
            location TEXT,
            employment_type TEXT,
            description TEXT,
            status TEXT NOT NULL DEFAULT '公開中',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            resume TEXT,
            stage TEXT NOT NULL DEFAULT '応募受付',
            rating INTEGER DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            author TEXT,
            created_at TEXT NOT NULL
        );
        """
    )
    db.commit()
    db.close()


def now():
    return datetime.utcnow().isoformat(timespec="seconds")


@app.route("/")
def dashboard():
    db = get_db()
    job_count = db.execute("SELECT COUNT(*) AS c FROM jobs").fetchone()["c"]
    cand_count = db.execute("SELECT COUNT(*) AS c FROM candidates").fetchone()["c"]
    by_stage = db.execute(
        "SELECT stage, COUNT(*) AS c FROM candidates GROUP BY stage"
    ).fetchall()
    stage_counts = {row["stage"]: row["c"] for row in by_stage}
    recent = db.execute(
        """
        SELECT c.id, c.name, c.stage, c.updated_at, j.title AS job_title
        FROM candidates c JOIN jobs j ON c.job_id = j.id
        ORDER BY c.updated_at DESC LIMIT 8
        """
    ).fetchall()
    return render_template(
        "dashboard.html",
        job_count=job_count,
        cand_count=cand_count,
        stage_counts=stage_counts,
        stages=STAGES,
        recent=recent,
    )


@app.route("/jobs")
def list_jobs():
    db = get_db()
    rows = db.execute(
        """
        SELECT j.*, (SELECT COUNT(*) FROM candidates c WHERE c.job_id = j.id) AS applicants
        FROM jobs j ORDER BY j.created_at DESC
        """
    ).fetchall()
    return render_template("jobs_list.html", jobs=rows)


@app.route("/jobs/new", methods=["GET", "POST"])
def new_job():
    if request.method == "POST":
        db = get_db()
        db.execute(
            """INSERT INTO jobs (title, department, location, employment_type, description, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                request.form["title"].strip(),
                request.form.get("department", "").strip(),
                request.form.get("location", "").strip(),
                request.form.get("employment_type", "").strip(),
                request.form.get("description", "").strip(),
                request.form.get("status", "公開中"),
                now(),
            ),
        )
        db.commit()
        flash("求人を作成しました", "success")
        return redirect(url_for("list_jobs"))
    return render_template("job_form.html", job=None)


@app.route("/jobs/<int:job_id>")
def job_detail(job_id):
    db = get_db()
    job = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not job:
        abort(404)
    candidates = db.execute(
        "SELECT * FROM candidates WHERE job_id = ? ORDER BY updated_at DESC", (job_id,)
    ).fetchall()
    pipeline = {stage: [] for stage in STAGES}
    for c in candidates:
        pipeline.setdefault(c["stage"], []).append(c)
    return render_template(
        "job_detail.html", job=job, pipeline=pipeline, stages=STAGES
    )


@app.route("/jobs/<int:job_id>/edit", methods=["GET", "POST"])
def edit_job(job_id):
    db = get_db()
    job = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not job:
        abort(404)
    if request.method == "POST":
        db.execute(
            """UPDATE jobs SET title=?, department=?, location=?, employment_type=?,
               description=?, status=? WHERE id=?""",
            (
                request.form["title"].strip(),
                request.form.get("department", "").strip(),
                request.form.get("location", "").strip(),
                request.form.get("employment_type", "").strip(),
                request.form.get("description", "").strip(),
                request.form.get("status", "公開中"),
                job_id,
            ),
        )
        db.commit()
        flash("求人を更新しました", "success")
        return redirect(url_for("job_detail", job_id=job_id))
    return render_template("job_form.html", job=job)


@app.route("/jobs/<int:job_id>/delete", methods=["POST"])
def delete_job(job_id):
    db = get_db()
    db.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
    db.commit()
    flash("求人を削除しました", "success")
    return redirect(url_for("list_jobs"))


@app.route("/candidates")
def list_candidates():
    db = get_db()
    q = request.args.get("q", "").strip()
    stage = request.args.get("stage", "").strip()
    sql = """
        SELECT c.*, j.title AS job_title FROM candidates c
        JOIN jobs j ON c.job_id = j.id WHERE 1=1
    """
    params = []
    if q:
        sql += " AND (c.name LIKE ? OR c.email LIKE ? OR c.resume LIKE ?)"
        like = f"%{q}%"
        params += [like, like, like]
    if stage:
        sql += " AND c.stage = ?"
        params.append(stage)
    sql += " ORDER BY c.updated_at DESC"
    rows = db.execute(sql, params).fetchall()
    return render_template(
        "candidates_list.html", candidates=rows, stages=STAGES, q=q, stage=stage
    )


@app.route("/candidates/new", methods=["GET", "POST"])
def new_candidate():
    db = get_db()
    jobs = db.execute(
        "SELECT id, title FROM jobs WHERE status = '公開中' ORDER BY created_at DESC"
    ).fetchall()
    if request.method == "POST":
        job_id = int(request.form["job_id"])
        ts = now()
        db.execute(
            """INSERT INTO candidates (job_id, name, email, phone, resume, stage, rating, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                job_id,
                request.form["name"].strip(),
                request.form.get("email", "").strip(),
                request.form.get("phone", "").strip(),
                request.form.get("resume", "").strip(),
                request.form.get("stage", "応募受付"),
                int(request.form.get("rating", 0) or 0),
                ts,
                ts,
            ),
        )
        db.commit()
        flash("応募者を登録しました", "success")
        return redirect(url_for("list_candidates"))
    preselect = request.args.get("job_id", type=int)
    return render_template(
        "candidate_form.html",
        candidate=None,
        jobs=jobs,
        stages=STAGES,
        preselect=preselect,
    )


@app.route("/candidates/<int:cand_id>")
def candidate_detail(cand_id):
    db = get_db()
    cand = db.execute(
        """SELECT c.*, j.title AS job_title FROM candidates c
           JOIN jobs j ON c.job_id = j.id WHERE c.id = ?""",
        (cand_id,),
    ).fetchone()
    if not cand:
        abort(404)
    notes = db.execute(
        "SELECT * FROM notes WHERE candidate_id = ? ORDER BY created_at DESC",
        (cand_id,),
    ).fetchall()
    return render_template(
        "candidate_detail.html", candidate=cand, notes=notes, stages=STAGES
    )


@app.route("/candidates/<int:cand_id>/edit", methods=["GET", "POST"])
def edit_candidate(cand_id):
    db = get_db()
    cand = db.execute("SELECT * FROM candidates WHERE id = ?", (cand_id,)).fetchone()
    if not cand:
        abort(404)
    jobs = db.execute("SELECT id, title FROM jobs ORDER BY created_at DESC").fetchall()
    if request.method == "POST":
        db.execute(
            """UPDATE candidates SET job_id=?, name=?, email=?, phone=?, resume=?,
               stage=?, rating=?, updated_at=? WHERE id=?""",
            (
                int(request.form["job_id"]),
                request.form["name"].strip(),
                request.form.get("email", "").strip(),
                request.form.get("phone", "").strip(),
                request.form.get("resume", "").strip(),
                request.form.get("stage", "応募受付"),
                int(request.form.get("rating", 0) or 0),
                now(),
                cand_id,
            ),
        )
        db.commit()
        flash("応募者情報を更新しました", "success")
        return redirect(url_for("candidate_detail", cand_id=cand_id))
    return render_template(
        "candidate_form.html",
        candidate=cand,
        jobs=jobs,
        stages=STAGES,
        preselect=cand["job_id"],
    )


@app.route("/candidates/<int:cand_id>/stage", methods=["POST"])
def move_stage(cand_id):
    new_stage = request.form.get("stage")
    if new_stage not in STAGES:
        abort(400)
    db = get_db()
    db.execute(
        "UPDATE candidates SET stage = ?, updated_at = ? WHERE id = ?",
        (new_stage, now(), cand_id),
    )
    db.commit()
    flash(f"ステータスを「{new_stage}」に更新しました", "success")
    return redirect(request.referrer or url_for("candidate_detail", cand_id=cand_id))


@app.route("/candidates/<int:cand_id>/delete", methods=["POST"])
def delete_candidate(cand_id):
    db = get_db()
    db.execute("DELETE FROM candidates WHERE id = ?", (cand_id,))
    db.commit()
    flash("応募者を削除しました", "success")
    return redirect(url_for("list_candidates"))


@app.route("/candidates/<int:cand_id>/notes", methods=["POST"])
def add_note(cand_id):
    body = request.form.get("body", "").strip()
    if not body:
        flash("メモを入力してください", "error")
        return redirect(url_for("candidate_detail", cand_id=cand_id))
    db = get_db()
    db.execute(
        "INSERT INTO notes (candidate_id, body, author, created_at) VALUES (?, ?, ?, ?)",
        (cand_id, body, request.form.get("author", "").strip() or "匿名", now()),
    )
    db.execute("UPDATE candidates SET updated_at = ? WHERE id = ?", (now(), cand_id))
    db.commit()
    flash("メモを追加しました", "success")
    return redirect(url_for("candidate_detail", cand_id=cand_id))


@app.route("/notes/<int:note_id>/delete", methods=["POST"])
def delete_note(note_id):
    db = get_db()
    row = db.execute("SELECT candidate_id FROM notes WHERE id = ?", (note_id,)).fetchone()
    if not row:
        abort(404)
    db.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    db.commit()
    return redirect(url_for("candidate_detail", cand_id=row["candidate_id"]))


@app.template_filter("datetime")
def fmt_datetime(value):
    if not value:
        return ""
    try:
        return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return value


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)

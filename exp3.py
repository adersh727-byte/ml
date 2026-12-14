import os, re, io, csv, json, sqlite3
from flask import Flask, request, render_template_string, Response

app = Flask(__name__)
DB_URL = os.environ.get("DATABASE_URL")  # Set this on Render/Railway; uses SQLite locally if unset


def get_conn():
    if DB_URL:
        import psycopg2
        return psycopg2.connect(DB_URL), True
    conn = sqlite3.connect("students.db")
    conn.row_factory = sqlite3.Row
    return conn, False


def init_db():
    conn, is_pg = get_conn()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS students (
            student_id INTEGER PRIMARY KEY CHECK (student_id > 0),
            roll_no TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            gender TEXT CHECK (gender IN ('Male', 'Female', 'Other')),
            dob TEXT NOT NULL,
            dept TEXT CHECK (dept IN ('CSE', 'ECE', 'EEE', 'MECH', 'CIVIL', 'IT', 'AI&DS')),
            semester INTEGER CHECK (semester BETWEEN 1 AND 8),
            email TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL CHECK (LENGTH(phone) = 10),
            marks REAL CHECK (marks BETWEEN 1 AND 100),
            attendance REAL CHECK (attendance BETWEEN 0 AND 100),
            result TEXT,
            eligibility TEXT
        );
    """)
    conn.commit()
    conn.close()


HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Student Form</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body { font-family: Arial, sans-serif; max-width: 450px; margin: 25px auto; padding: 15px; }
        label { display: block; margin-top: 10px; font-weight: bold; }
        input, select { width: 100%; padding: 7px; margin-top: 4px; box-sizing: border-box; }
        button { width: 100%; margin-top: 15px; padding: 10px; background: #2b6cb0; color: white; border: none; cursor: pointer; }
        .msg { padding: 8px; margin-bottom: 10px; background: #e6f4ea; color: #1e4620; }
        .err { background: #fce8e6; color: #a50e0e; }
        .links { margin-top: 15px; text-align: center; }
        .links a { margin: 0 10px; }
    </style>
</head>
<body>
    <h2>Student Entry Form</h2>
    {% if msg %}<div class="msg {{ 'err' if is_err else '' }}">{{ msg }}</div>{% endif %}

    <form method="POST">
        <label>Student ID</label>
        <input type="number" name="student_id" min="1" required>

        <label>Roll No</label>
        <input type="text" name="roll_no" placeholder="e.g. 24CS101" required>

        <label>Full Name</label>
        <input type="text" name="full_name" minlength="2" maxlength="60" required>

        <label>Gender</label>
        <select name="gender" required>
            <option value="Male">Male</option>
            <option value="Female">Female</option>
            <option value="Other">Other</option>
        </select>

        <label>Date of Birth</label>
        <input type="date" name="dob" required>

        <label>Department</label>
        <select name="dept" required>
            <option>CSE</option>
            <option>ECE</option>
            <option>EEE</option>
            <option>MECH</option>
            <option>CIVIL</option>
            <option>IT</option>
            <option>AI&DS</option>
        </select>

        <label>Semester (1-8)</label>
        <input type="number" name="semester" min="1" max="8" required>

        <label>Email</label>
        <input type="email" name="email" required>

        <label>Phone (10 digits)</label>
        <input type="text" name="phone" pattern="[0-9]{10}" maxlength="10" required>

        <label>Marks (1-100)</label>
        <input type="number" name="marks" min="1" max="100" step="0.1" required>

        <label>Attendance % (0-100)</label>
        <input type="number" name="attendance" min="0" max="100" step="0.1" required>

        <button type="submit">Submit</button>
    </form>

    <div class="links">
        <a href="/json">View JSON</a> |
        <a href="/csv">Download CSV</a>
    </div>
</body>
</html>
"""


def fetch_all_dicts():
    conn, is_pg = get_conn()
    if is_pg:
        from psycopg2.extras import RealDictCursor
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM students ORDER BY student_id;")
        rows = [dict(r) for r in cur.fetchall()]
    else:
        cur = conn.cursor()
        cur.execute("SELECT * FROM students ORDER BY student_id;")
        rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


@app.route("/", methods=["GET", "POST"])
def index():
    msg, is_err = None, False
    if request.method == "POST":
        try:
            f = request.form
            sid = int(f["student_id"])
            roll = f["roll_no"].strip().upper()
            name = f["full_name"].strip().title()
            gender = f["gender"]
            dob = f["dob"]
            dept = f["dept"]
            sem = int(f["semester"])
            email = f["email"].strip().lower()
            phone = f["phone"].strip()
            marks = float(f["marks"])
            att = float(f["attendance"])

            # Server-side constraint enforcement
            if sid <= 0:
                raise ValueError("Student ID must be positive.")
            if not re.fullmatch(r"[A-Z0-9]{4,15}", roll):
                raise ValueError("Roll No must be 4-15 alphanumeric characters.")
            if not re.fullmatch(r"[A-Za-z .]{2,60}", name):
                raise ValueError("Name must contain only letters (2-60 chars).")
            if not (1 <= sem <= 8):
                raise ValueError("Semester must be between 1 and 8.")
            if not re.fullmatch(r"[^@]+@[^@]+\.[^@]+", email):
                raise ValueError("Invalid email address.")
            if not re.fullmatch(r"\d{10}", phone):
                raise ValueError("Phone must be exactly 10 digits.")
            if not (1 <= marks <= 100):
                raise ValueError("Marks must be between 1 and 100.")
            if not (0 <= att <= 100):
                raise ValueError("Attendance must be between 0 and 100.")

            result = "Pass" if marks >= 50 else "Fail"
            elig = "Eligible" if att >= 75 else "Detained"

            conn, is_pg = get_conn()
            ph = "%s" if is_pg else "?"
            cur = conn.cursor()
            cur.execute(f"""
                INSERT INTO students VALUES ({','.join([ph]*13)})
            """, (sid, roll, name, gender, dob, dept, sem, email, phone, marks, att, result, elig))
            conn.commit()
            conn.close()
            msg = f"Saved {name} ({roll}) — {result} | {elig}"
        except Exception as e:
            is_err = True
            msg = f"Constraint Error: {e}"

    return render_template_string(HTML, msg=msg, is_err=is_err)


@app.route("/json")
def export_json():
    data = fetch_all_dicts()
    return Response(
        json.dumps(data, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": "attachment;filename=students.json"}
    )


@app.route("/csv")
def export_csv():
    data = fetch_all_dicts()  # DB -> JSON-style dicts -> CSV
    buf = io.StringIO()
    if data:
        writer = csv.DictWriter(buf, fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=students.csv"}
    )


init_db()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
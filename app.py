from flask import Flask, render_template, request, redirect, session
from pymongo import MongoClient
from flask import Response
import csv
from bson.objectid import ObjectId
from flask import Response
from flask_dance.contrib.google import make_google_blueprint, google
import os
import random
from collections import defaultdict

app = Flask(__name__)
app.secret_key = "secret123"

client = MongoClient("mongodb://localhost:27017/")
db = client["online_exam"]

def is_admin():
    return session.get('role') == 'admin'
os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'

blueprint = make_google_blueprint(
    lient_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    scope=[
    "openid",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/userinfo.email"
]
)

app.register_blueprint(blueprint, url_prefix="/login")

# ---------------- HOME ----------------
@app.route('/')
def home():
    return render_template("index.html")

@app.route("/google_login")
def google_login():
    if not google.authorized:
        return redirect("/login/google")

    resp = google.get("/oauth2/v2/userinfo")
    info = resp.json()

    user = db.users.find_one({"email": info["email"]})

    if not user:
        db.users.insert_one({
            "name": info["name"],
            "email": info["email"],
            "password": "",
            "role": "student"
        })

    session['user'] = info["email"]
    session['role'] = "student"

    return redirect("/student_dashboard")

# ---------------- REGISTER ----------------
@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        db.users.insert_one({
            "name": request.form['name'],
            "email": request.form['email'],
            "password": request.form['password'],
            "role": "student"
        })
        return redirect('/login')
    return render_template("register.html")

# ---------------- LOGIN ----------------
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        role = request.form.get('role')

        if not role:
            return "Please select role"

        # ADMIN LOGIN
        if role == "admin":
            if email == "admin@gmail.com" and password == "admin123":
                session['user'] = "admin"
                session['role'] = "admin"
                return redirect('/admin_dashboard')
            else:
                return "Invalid Admin Credentials"

        # STUDENT LOGIN
        user = db.users.find_one({
            "email": email,
            "password": password,
            "role": "student"
        })

        if user:
            session['user'] = str(user['_id'])
            session['role'] = "student"
            return redirect('/student_dashboard')

        return "Invalid Student Credentials"

    return render_template("login.html")




@app.route('/features')
def features():
    return render_template('features.html')

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/support')
def support():
    return render_template('support.html')

# ---------------- STUDENT DASHBOARD ----------------
@app.route('/student_dashboard')
def student_dashboard():
    user = session['user']
    results = db.results.find({"student": user})

    attempted = [r.get("subject") for r in results]

    return render_template("student_dashboard.html", attempted=attempted)
# ---------------- EXAM ----------------


@app.route('/exam/<subject>')
def exam(subject):
    subject = subject.strip().lower()   # 🔥 FIX
    questions = list(db.questions.find({"subject": subject}))

    print("Subject:", subject)
    print("Questions:", questions)

    return render_template("exam.html", subject=subject, questions=questions)

# ---------------- SUBMIT ----------------
@app.route("/submit_exam", methods=["POST"])
def submit_exam():

    subject = request.form.get("subject")
    user = session.get("user")

    questions = list(db.questions.find({"subject": subject}))

    score = 0

    for q in questions:
        selected = request.form.get(str(q["_id"]))

        # ✅ FIX HERE
        if selected == q.get("correct"):
            score += 1

    total = len(questions)
    percentage = (score / total) * 100 if total > 0 else 0

    db.results.update_one(
        {"student": user, "subject": subject},
        {"$set": {
            "score": score,
            "percentage": percentage
        }},
        upsert=True
    )

    return render_template(
        "result.html",
        score=score,
        total=total,
        percentage=round(percentage, 2),
        subject=subject
    )
# ---------------- ADMIN ----------------
@app.route('/admin_dashboard')
def admin_dashboard():
    student_count = db.users.count_documents({})
    exam_count = db.exams.count_documents({})
    question_count = db.questions.count_documents({})
    result_count = db.results.count_documents({})

    return render_template(
        'admin_dashboard.html',
        student_count=student_count,
        exam_count=exam_count,
        question_count=question_count,
        result_count=result_count
    )

@app.route('/create_exam', methods=['GET', 'POST'])
def create_exam():
    if request.method == 'POST':

        subject = request.form['subject'].strip().lower()
        question = request.form['question']
        a = request.form['a']
        b = request.form['b']
        c = request.form['c']
        d = request.form['d']
        answer = request.form['answer']

        # ✅ SAFE DURATION
        duration = int(request.form.get('duration', 60))

        db.questions.insert_one({
            "subject": subject,
            "question": question,
            "a": a,
            "b": b,
            "c": c,
            "d": d,
            "answer": answer,
            "duration": duration
        })

        return redirect('/manage_questions')

    return render_template('create_exam.html')

@app.route('/delete_question/<id>')
def delete_question(id):
    if not is_admin():
        return redirect('/login')

    db.questions.delete_one({"_id": ObjectId(id)})
    return redirect('/manage_questions')

# ---------------- ADD QUESTION ----------------
@app.route('/add_question', methods=['GET','POST'])
def add_question():
    if not is_admin():
        return redirect('/login')

    if request.method == 'POST':
        db.questions.insert_one({
            "subject": request.form['subject'],
            "question": request.form['question'],
            "a": request.form['a'],
            "b": request.form['b'],
            "c": request.form['c'],
            "d": request.form['d'],
            "correct": request.form['correct'],
            "marks": 10
        })
        return redirect('/manage_questions')

    return render_template("add_question.html")

# ---------------- MANAGE QUESTIONS ----------------
@app.route('/manage_questions')
def manage_questions():
    if not is_admin():
        return redirect('/login')

    data = list(db.questions.find())
    return render_template("manage_questions.html", data=data)

# ---------------- MANAGE STUDENTS ----------------
@app.route('/manage_students')
def manage_students():
    if not is_admin():
        return redirect('/login')

    data = list(db.users.find({"role":"student"}))
    return render_template("manage_students.html", students=data)

@app.route('/view_results')
def view_results():
    results = list(db.results.find())   # ✅ FIXED

    student_data = defaultdict(list)

    for r in results:
        student_data[r['student']].append(r)

    final_data = []

    for student, records in student_data.items():
        total = sum(r['score'] for r in records)
        count = len(records)
        avg = total / count if count else 0

        # Grade logic
        if avg >= 90:
            grade = 'A'
        elif avg >= 75:
            grade = 'B'
        elif avg >= 50:
            grade = 'C'
        else:
            grade = 'F'

        final_data.append({
            'student': student,
            'subjects': records,
            'total': total,
            'average': round(avg, 2),
            'grade': grade
        })

    return render_template('view_results.html', data=final_data)

@app.route('/download_report/<student>')
def download_report(student):
    results = db.results.find({"student": student})

    data = "Subject,Score,Percentage\n"

    for r in results:
        data += f"{r.get('subject','N/A')},{r['score']},{r['percentage']}\n"

    return Response(
        data,
        mimetype="text/csv",
        headers={"Content-disposition": f"attachment; filename={student}_report.csv"}
    )

@app.route('/logout')
def logout():
    session.clear()   # removes user + role
    return redirect('/')

if __name__ == "__main__":
    app.run(debug=True)
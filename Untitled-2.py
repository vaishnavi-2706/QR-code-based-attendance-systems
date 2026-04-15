//modified app.py//from flask import Flask, render_template, request, redirect, session, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
import random, time
import numpy as np
from sklearn.linear_model import LogisticRegression

app = Flask(__name__)
app.secret_key = "secret123"
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
db = SQLAlchemy(app)

# ---------------- DATABASE ----------------

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100))
    password = db.Column(db.String(200))
    device = db.Column(db.String(200))

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender = db.Column(db.String(100))
    sender_id = db.Column(db.String(50))
    receiver = db.Column(db.String(100))
    receiver_id = db.Column(db.String(50))
    amount = db.Column(db.Float)
    status = db.Column(db.String(50))
    reason = db.Column(db.String(200))
    time = db.Column(db.DateTime, default=datetime.utcnow)

class Beneficiary(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user = db.Column(db.String(100))
    receiver = db.Column(db.String(100))
    added_time = db.Column(db.DateTime, default=datetime.utcnow)

# ---------------- ML MODEL ----------------

X = np.array([[1000,1],[60000,0],[200,1],[80000,0]])
y = [1,0,1,0]
model = LogisticRegression()
model.fit(X,y)

def ml_check(amount, hour):
    return model.predict([[amount, hour]])[0]

# ---------------- FRAUD LOGIC ----------------

def detect_fraud(amount, location):
    reasons = []
    amount = float(amount)
    if amount > 50000:
        reasons.append("High amount")

    recent = Transaction.query.filter(
        Transaction.time > datetime.utcnow() - timedelta(minutes=2)
    ).all()
    if len(recent) >= 3:
        reasons.append("Multiple transactions")

    hour = datetime.now().hour
    if hour < 6 or hour > 23:
        reasons.append("Unusual time")

    return reasons

# ---------------- ROUTES ----------------

@app.route('/', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form['username']).first()

        if user and check_password_hash(user.password, request.form['password']):
            device = request.headers.get('User-Agent')

            if user.device and user.device != device:
                session['otp'] = str(random.randint(1000,9999))
                print("OTP:", session['otp'])
                session['temp_user'] = user.id
                return redirect('/otp')

            user.device = device
            db.session.commit()
            session['user'] = user.username
            return redirect('/dashboard')

        flash("Invalid login")
    return render_template('login.html')


@app.route('/otp', methods=['GET','POST'])
def otp():
    if request.method == 'POST':
        if request.form['otp'] == session.get('otp'):
            user = User.query.get(session['temp_user'])
            user.device = request.headers.get('User-Agent')
            db.session.commit()
            session['user'] = user.username
            return redirect('/dashboard')
    return "<form method='post'>Enter OTP:<input name='otp'><button>Verify</button></form>"


@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        hashed = generate_password_hash(request.form['password'])
        db.session.add(User(username=request.form['username'], password=hashed))
        db.session.commit()
        return redirect('/')
    return render_template('register.html')


@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect('/')

    transactions = Transaction.query.all()

    # Convert to JSON-friendly format
    txn_data = []
    for t in transactions:
        txn_data.append({
            "sender": t.sender,
            "receiver": t.receiver,
            "amount": t.amount,
            "status": t.status,
            "reason": t.reason
        })

    return render_template('dashboard.html',
                           transactions=transactions,
                           txn_data=txn_data)


@app.route('/transaction', methods=['GET','POST'])
def transaction():
    if request.method == 'POST':
        sender = request.form['sender']
        sender_id = request.form['sender_id']
        receiver = request.form['receiver']
        receiver_id = request.form['receiver_id']
        location = request.form['location']

        # Convert amount safely
        try:
            amount = float(request.form['amount'])
        except ValueError:
            return "Invalid amount entered"

        # Beneficiary cooling (7 seconds)
        b = Beneficiary.query.filter_by(user=session['user'], receiver=receiver).first()
        if b:
            if datetime.utcnow() - b.added_time < timedelta(seconds=7):
                return "Cooling period active (7 seconds)"
        else:
            db.session.add(Beneficiary(user=session['user'], receiver=receiver))
            db.session.commit()
            return "Beneficiary added. Wait 7 seconds."

        time.sleep(2)  # simulate processing delay

        # Fraud detection
        reasons = detect_fraud(amount, location)

        # ML check
        if ml_check(amount, datetime.now().hour) == 0:
            reasons.append("ML detected fraud")

        status = "Safe" if not reasons else "Flagged"
        reason_text = ", ".join(reasons) if reasons else None

        # Add transaction to DB
        txn = Transaction(
            sender=sender,
            sender_id=sender_id,
            receiver=receiver,
            receiver_id=receiver_id,
            amount=amount,
            status=status,
            reason=reason_text
        )
        db.session.add(txn)
        db.session.commit()

        return redirect('/dashboard')

    return render_template('transaction.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')


@app.route('/fingerprint-login', methods=['POST'])
def fingerprint_login():
    session['user'] = "biometric_user"
    return redirect('/dashboard')


# ---------------- RUN ----------------

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
from datetime import datetime
import os
from flask_mail import Mail, Message

# Flask app setup
app = Flask(__name__)

# Email config
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'gopiraj.r01@gmail.com'         # 🔁 Replace with your Gmail
app.config['MAIL_PASSWORD'] = 'olvy jqjp qazn xkya'           # 🔁 Gmail App Password
app.config['MAIL_DEFAULT_SENDER'] = 'gopiraj.r01@gmail.com'

mail = Mail(app)

app.secret_key = '1a2d3e7r8t9d7tg4d5'

# MySQL Database Configuration
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'gopi@001',
    'database': 'college_bookings'
}

# Database connection
def get_db():
    return mysql.connector.connect(**db_config)

# Initialize tables
def init_db():
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(255) NOT NULL UNIQUE,
            password TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS resources (
            resource_id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            category VARCHAR(100) NOT NULL,
            location VARCHAR(255),
            description TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS bookings (
            booking_id INT AUTO_INCREMENT PRIMARY KEY,
            student_name VARCHAR(255) NOT NULL,
            email VARCHAR(255) NOT NULL,
            resource_id INT,    
            date DATE NOT NULL,
            start_time TIME NOT NULL,
            end_time TIME NOT NULL,
            status ENUM('Pending','Approved','Rejected') DEFAULT 'Pending',
            reason TEXT,
            FOREIGN KEY (resource_id) REFERENCES resources(resource_id)
        )
    """)

    cursor.execute("""
        INSERT IGNORE INTO resources (name, category, location, description)
        VALUES 
        ('Seminar Hall A', 'Hall', 'Main Building', 'Seats 100'),
        ('Computer Lab 1', 'Lab', 'Tech Block', '40 PCs'),
        ('LCD Projector', 'Projector', 'Library', 'Portable')
    """)

    conn.commit()
    cursor.close()
    conn.close()

# Home routes
@app.route('/home')
@app.route('/home1')
def home():
    if 'username' in session:
        return render_template('index.html', username=session['username'])
    return redirect(url_for('login'))

# Resources page
@app.route('/resources')
def resources():
    if 'username' not in session:
        flash('Please log in to view resources.', 'error')
        return redirect(url_for('login'))

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM resources")
    resources = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('resources.html', resources=resources)

# Book resource
@app.route('/bookresources', methods=['GET', 'POST'])
def bookresources():
    if 'username' not in session:
        flash('Please log in to book resources.', 'error')
        return redirect(url_for('login'))

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        student_name = request.form.get('student_name', '').strip()
        email = request.form.get('email', '').strip()
        resource_id = request.form.get('resource_id')
        date = request.form.get('date')
        start_time = request.form.get('start_time')
        end_time = request.form.get('end_time')
        reason = request.form.get('reason', '').strip()

        # basic validation
        if not (student_name and email and resource_id and date and start_time and end_time):
            flash('Please fill all required fields.', 'error')
            cursor.close()
            conn.close()
            return redirect(url_for('bookresources'))

        try:
            resource_id = int(resource_id)
        except ValueError:
            flash('Invalid resource selected.', 'error')
            cursor.close()
            conn.close()
            return redirect(url_for('bookresources'))

        # 🔹 Check for overlapping approved bookings (server-side check)
        cursor.execute("""
            SELECT * FROM bookings 
            WHERE resource_id = %s 
              AND date = %s
              AND status = 'Approved'
              AND (
                (start_time <= %s AND end_time > %s) OR
                (start_time < %s AND end_time >= %s) OR
                (start_time >= %s AND end_time <= %s)
              )
        """, (resource_id, date, start_time, start_time, end_time, end_time, start_time, end_time))
        
        conflict = cursor.fetchone()
        if conflict:
            flash("⚠ This time slot is already booked and approved by admin. Please choose another slot.", "error")
            cursor.close()
            conn.close()
            return redirect(url_for('bookresources'))

        # Insert as Pending
        cursor.execute("""
            INSERT INTO bookings (student_name, email, resource_id, date, start_time, end_time, reason)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (student_name, email, resource_id, date, start_time, end_time, reason))
        conn.commit()
        cursor.close()
        conn.close()
        flash('✅ Booking request submitted successfully!', 'success')
        return redirect(url_for('booking_status', email=email))

    # GET: render form
    cursor.execute("SELECT * FROM resources")
    resources = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('bookresources.html', resources=resources)

# Availability check endpoint for frontend (AJAX)
@app.route('/check_availability', methods=['GET'])
def check_availability():
    """
    Expects query params: resource_id, date (YYYY-MM-DD), start_time (HH:MM), end_time (HH:MM)
    Returns JSON: { "available": true } or { "available": false }
    """
    resource_id = request.args.get('resource_id')
    date = request.args.get('date')
    start_time = request.args.get('start_time')
    end_time = request.args.get('end_time')

    # validate required params
    if not (resource_id and date and start_time and end_time):
        return jsonify({'available': False, 'error': 'Missing parameters'}), 400

    try:
        resource_id = int(resource_id)
    except ValueError:
        return jsonify({'available': False, 'error': 'Invalid resource'}), 400

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT COUNT(*) FROM bookings
        WHERE resource_id = %s
          AND date = %s
          AND status = 'Approved'
          AND (
            (start_time <= %s AND end_time > %s) OR
            (start_time < %s AND end_time >= %s) OR
            (start_time >= %s AND end_time <= %s)
          )
    """, (resource_id, date, start_time, start_time, end_time, end_time, start_time, end_time))

    count = cursor.fetchone()[0]
    cursor.close()
    conn.close()

    return jsonify({'available': count == 0})

# Booking status
@app.route('/booking_status')
def booking_status():
    if 'username' not in session:
        flash('Please log in to view booking status.', 'error')
        return redirect(url_for('login'))

    email = request.args.get('email')
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if email:
        cursor.execute("""
            SELECT b.*, r.name AS resource_name
            FROM bookings b
            JOIN resources r ON b.resource_id = r.resource_id
            WHERE b.email = %s AND b.status = 'Approved'
            ORDER BY b.date DESC
        """, (email,))
    else:
        cursor.execute("""
            SELECT b.*, r.name AS resource_name
            FROM bookings b
            JOIN resources r ON b.resource_id = r.resource_id
            WHERE b.status = 'Approved'
            ORDER BY b.date DESC
        """)
    bookings = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('booking_status.html', bookings=bookings)

# Admin dashboard
@app.route('/admin', methods=['GET', 'POST'])
def admin():
    if 'username' not in session:
        flash('Please log in as admin to access this page.', 'error')
        return redirect(url_for('login'))

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        booking_id = request.form['booking_id']
        status = request.form['status']

        # Fetch booking to check conflicts
        cursor.execute("SELECT * FROM bookings WHERE booking_id = %s", (booking_id,))
        booking = cursor.fetchone()

        if status == 'Approved' and booking:
            cursor.execute("""
                SELECT * FROM bookings 
                WHERE resource_id = %s 
                  AND date = %s
                  AND status = 'Approved'
                  AND booking_id != %s
                  AND (
                    (start_time <= %s AND end_time > %s) OR
                    (start_time < %s AND end_time >= %s) OR
                    (start_time >= %s AND end_time <= %s)
                  )
            """, (booking['resource_id'], booking['date'], booking_id,
                  booking['start_time'], booking['start_time'],
                  booking['end_time'], booking['end_time'],
                  booking['start_time'], booking['end_time']))
            
            conflict = cursor.fetchone()
            if conflict:
                flash("⚠ Cannot approve. Another approved booking exists for this slot.", "error")
                cursor.close()
                conn.close()
                return redirect(url_for('admin'))

        # Update status
        cursor.execute("UPDATE bookings SET status = %s WHERE booking_id = %s", (status, booking_id))
        conn.commit()

        # Send email if approved
        if status == 'Approved' and booking:
            try:
                cursor.execute("""
                    SELECT b.*, r.name AS resource_name 
                    FROM bookings b
                    JOIN resources r ON b.resource_id = r.resource_id
                    WHERE b.booking_id = %s
                """, (booking_id,))
                booking = cursor.fetchone()

                msg = Message(
                    subject="Booking Approved - College Resource Booking",
                    recipients=[booking['email']],
                    body=f"""
Dear {booking['student_name']},

Your booking for '{booking['resource_name']}' on {booking['date']} 
from {booking['start_time']} to {booking['end_time']} has been approved.

Thank you,
Admin - GOPIRAJ.R
College Resource Booking System,
ALAGAPPA UNIVERSITY, KARAIKUDI.
"""
                )
                mail.send(msg)
                flash('Booking approved and email sent successfully.', 'success')
            except Exception as e:
                flash(f'Booking approved, but email failed: {e}', 'error')
        else:
            flash('Booking status updated.', 'success')

        cursor.close()
        conn.close()
        return redirect(url_for('admin'))

    cursor.execute("""
        SELECT b.*, r.name AS resource_name
        FROM bookings b
        JOIN resources r ON b.resource_id = r.resource_id
        ORDER BY b.date DESC
    """)
    bookings = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('administrator.html', bookings=bookings)

# Login
@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('home'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'username' in session:
        return redirect(url_for('home'))

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        if not username or not password:
            flash('Username and password are required.', 'error')
            return redirect(url_for('login'))

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('SELECT password FROM users WHERE username = %s', (username,))
        user = cursor.fetchone()
        if user and check_password_hash(user[0], password):
            session['username'] = username
            flash('Login successful!', 'success')
            return redirect(url_for('home'))
        else:
            flash('Invalid username or password', 'error')
            return redirect(url_for('login'))

    return render_template('login.html')

# Signup
@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if 'username' in session:
        return redirect(url_for('home'))

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        if not username or not password:
            flash('Username and password are required.', 'error')
            return redirect(url_for('signup'))

        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
        
        conn = get_db()
        cursor = conn.cursor()
        try:
            cursor.execute('INSERT INTO users (username, password) VALUES (%s, %s)', 
                          (username, hashed_password))
            conn.commit()
            flash('Signup successful! Please log in.', 'success')
            return redirect(url_for('login'))
        except mysql.connector.Error as err:
            if err.errno == 1062:
                flash('Username already exists.', 'error')
            else:
                flash(f'Error: {err}', 'error')

    return render_template('signup.html')

# Logout
@app.route('/logout')
def logout():
    session.pop('username', None)
    flash('You have been logged out.', 'success')
    return redirect(url_for('login'))

# Admin login
@app.route('/adminlogin1', methods=['POST'])
def adminlogin1():
    username = request.form['username']
    password = request.form['password']
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    select_query = "SELECT * FROM user WHERE username = %s AND password = %s"
    cursor.execute(select_query, (username, password))
    user = cursor.fetchone()

    if user:
        session['username'] = username 
        cursor.close()
        conn.close()
        return redirect(url_for('admin'))
    else:
        cursor.close()
        conn.close()
        flash('Invalid admin credentials.', 'error')
        return redirect(url_for('adminlogin'))

@app.route('/adminlogin')
def adminlogin():   
    return render_template('adminlogin.html')

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=8000)

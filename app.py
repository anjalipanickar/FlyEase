from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file
import mysql.connector
import re
import io
import random
import pdfkit
import string
import qrcode
from datetime import datetime

app = Flask(__name__)
app.secret_key = "Anju@2230"

def get_db_connection():
    return mysql.connector.connect(
        host="127.0.0.1",
        user="flyuser",
        password="fly123",
        database="flyease"
    )

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        fullname = request.form['fullname'].strip()
        email = request.form['email'].strip()
        phone = request.form['phone'].strip()
        password = request.form['password'].strip()

        if len(fullname) < 3:
            flash("Full name must be at least 3 characters")
            return redirect(url_for('register'))

        if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
            flash("Invalid email format")
            return redirect(url_for('register'))

        if not re.match(r"^[0-9]{10}$", phone):
            flash("Phone must be 10 digits")
            return redirect(url_for('register'))

        if len(password) < 6:
            flash("Password must be at least 6 characters")
            return redirect(url_for('register'))

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()

        if user:
            flash("Email already registered")
            cursor.close()
            conn.close()
            return redirect(url_for('register'))

        cursor.execute(
            "INSERT INTO users (fullname, email, phone, password) VALUES (%s, %s, %s, %s)",
            (fullname, email, phone, password)
        )
        conn.commit()
        cursor.close()
        conn.close()

        flash("Registration successful! Please login.")
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip()
        password = request.form['password'].strip()

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()

        cursor.close()
        conn.close()

        if user:
            if user[4] == password:
                session['fullname'] = user[1]
                session['email'] = user[2]
                return redirect(url_for('dashboard'))
            else:
                flash("Wrong Password")
                return redirect(url_for('login'))
        else:
            flash("Email not registered")
            return redirect(url_for('login'))

    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'fullname' not in session:
        return redirect(url_for('login'))
    return render_template('dashboard.html', name=session['fullname'])

@app.route('/search_flights', methods=['POST'])
def search_flights():
    from datetime import datetime
    from flask import session, flash, redirect, url_for, render_template, request

   
    source = request.form.get('from_city', '').strip()
    destination = request.form.get('to_city', '').strip()
    selected_date = request.form.get('depart_date', '').strip()
    return_date = request.form.get('return_date', '').strip()
    trip_type = request.form.get('tripType')  # "oneway" or "return"

    adults = int(request.form.get('adults', 1))
    children = int(request.form.get('children', 0))
    cabin_class = request.form.get('cabin_class', 'Economy')

    
    if not source or not destination or not selected_date:
        flash("Please select all fields")
        return redirect(url_for('dashboard'))

    
    try:
        selected_date_obj = datetime.strptime(selected_date, "%Y-%m-%d").date()
    except ValueError:
        flash("Invalid departure date format")
        return redirect(url_for('dashboard'))

    today = datetime.today().date()
    if selected_date_obj < today:
        flash("Cannot search flights for past dates")
        return redirect(url_for('dashboard'))

    
    if trip_type == "return":
        if not return_date:
            flash("Please select return date")
            return redirect(url_for('dashboard'))

        try:
            return_date_obj = datetime.strptime(return_date, "%Y-%m-%d").date()
        except ValueError:
            flash("Invalid return date format")
            return redirect(url_for('dashboard'))

        if return_date_obj < selected_date_obj:
            flash("Return date cannot be before departure date")
            return redirect(url_for('dashboard'))
    else:
        return_date_obj = None

    
    session['depart_date'] = selected_date
    session['adults'] = adults
    session['children'] = children
    session['cabin_class'] = cabin_class

    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT * FROM flights 
        WHERE LOWER(source)=LOWER(%s)
        AND LOWER(destination)=LOWER(%s)
    """, (source, destination))

    flights = cursor.fetchall()

    cursor.close()
    conn.close()

    if not flights:
        flash("No flights available")
        return redirect(url_for('dashboard'))

    
    flights = flights[:6]

    for flight in flights:
        if flight.get('departure_time'):
            flight['departure_time'] = str(flight['departure_time'])

    return render_template("flights.html", flights=flights)


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/select_seat/<int:flight_id>', methods=['GET', 'POST'])
def select_seat(flight_id):

    conn = get_db_connection()
    cursor = conn.cursor()

    
    if request.method == 'POST' and request.form.get('price'):

        price = float(request.form.get('price'))

        session['temp_booking'] = {
            'flight_id': flight_id,
            'name': session.get('fullname'),
            'email': session.get('email'),
            'date': session.get('depart_date'),
            'price': price   # ✅ LOCKED BASE PRICE
        }

        print("SAVED BOOKING:", session['temp_booking'])

    
    elif request.method == 'POST' and request.form.get('seats'):

        seats = request.form.get('seats')

        if not seats:
            flash("Please select seats")
            return redirect(request.url)

       
        session['seats'] = seats.split(',')

        print("SEATS SELECTED:", session['seats'])

        cursor.close()
        conn.close()

        return redirect(url_for('select_payment'))

    
    cursor.execute("SELECT seat FROM bookings WHERE flight_id=%s", (flight_id,))
    rows = cursor.fetchall()

    cursor.close()
    conn.close()

    booked_seats = [str(row[0]).strip().upper() for row in rows]

    return render_template("select_seat.html",
                           booked_seats=booked_seats,
                           flight_id=flight_id)

@app.route('/select_payment', methods=['GET', 'POST'])
def select_payment():

    if request.method == 'POST':
        seats = request.form.get('seats')

        if not seats:
            flash("Please select seats")
            flight_id = session.get('temp_booking', {}).get('flight_id', 1)
            return redirect(url_for('select_seat', flight_id=flight_id))

        session['seats'] = seats.split(',')

    booking = session.get('temp_booking')
    seats = session.get('seats')

    return render_template("select_payment.html",
                           seats=seats,
                           booking=booking)

@app.route('/process_payment', methods=['POST'])
def process_payment():

    booking = session.get('temp_booking')
    seats = session.get('seats')

    if not booking or not seats:
        flash("Session expired")
        return redirect(url_for('select_seat', flight_id=1))

    payment_method = request.form.get('payment_method')

    if not payment_method:
        flash("Select payment method")
        return redirect(url_for('select_payment'))

    session['payment_method'] = payment_method

    print("PROCESS PAYMENT BOOKING:", booking)

   
    adults = int(session.get('adults', 1))
    children = int(session.get('children', 0))

    
    base_price = float(booking.get('price', 0))

    
    child_price = int(base_price * 0.67)

    
    total = int((adults * base_price) + (children * child_price))

    
    booking['total_price'] = total
    booking['passengers'] = adults + children

    return render_template("review_payment.html",
                           booking=booking,
                           seats=seats,
                           total=total,
                           adults=adults,
                           children=children,
                           base_price=int(base_price),
                           child_price=child_price,
                           payment_method=payment_method)

@app.route('/confirm_payment', methods=['POST'])
def confirm_payment():

    booking = session.get('temp_booking')
    seats = session.get('seats')
    payment_method = session.get('payment_method')

    print("FINAL BOOKING:", booking)

    if not booking or not seats:
        flash("Session expired")
        return redirect(url_for('dashboard'))

    conn = get_db_connection()
    cursor = conn.cursor()

    booking_date = datetime.now()

    
    for seat in seats:
        cursor.execute("""
            INSERT INTO bookings (passenger_name, passenger_email, booking_date, seat, flight_id)
            VALUES (%s, %s, %s, %s, %s)
        """, (booking.get('name'), booking.get('email'), booking_date, seat, booking.get('flight_id')))

    
    cursor.execute("""
        SELECT flight_number, airline, source, destination, departure_time
        FROM flights WHERE id=%s
    """, (booking.get('flight_id'),))

    flight = cursor.fetchone()

    conn.commit()
    cursor.close()
    conn.close()

    
    flight_number = flight[0] if flight else "N/A"
    airline = flight[1] if flight else "N/A"
    source = flight[2] if flight else "N/A"
    destination = flight[3] if flight else "N/A"
    departure_time = str(flight[4]) if flight else "N/A"

    
    pnr = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))

    qr = qrcode.make(f"PNR:{pnr}, Seats:{','.join(seats)}")
    qr_path = "static/qr.png"
    qr.save(qr_path)

    
    print("BOOKING:", booking)
    print("SEATS:", seats)
    print("FLIGHT:", flight)

    return render_template("ticket.html",
                           booking=booking,
                           seats=seats,
                           pnr=pnr,
                           total=booking.get('total_price'),
                           payment_method=payment_method,
                           flight_number=flight_number,
                           airline=airline,
                           source=source,
                           destination=destination,
                           departure_time=departure_time,
                           qr_path=qr_path)


@app.route('/admin')
def admin_login():
    return render_template("admin_login.html")


@app.route('/admin_dashboard', methods=['GET', 'POST'])
def admin_dashboard():

    if request.method == 'GET':
        return redirect(url_for('admin_login'))

    username = request.form.get('username')
    password = request.form.get('password')

    if username == "admin" and password == "admin123":

        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM bookings ORDER BY id DESC")
        bookings = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template("admin_dashboard.html", bookings=bookings)

    else:
        return "Invalid Admin Login"


if __name__ == '__main__':
    app.run(debug=True)
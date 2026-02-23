from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, date

app = Flask(__name__)
app.config['SECRET_KEY'] = 'hornbooker-secret-key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///hornbooker.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)


# ─── Models ───────────────────────────────────────────────────────────────────

class Player(db.Model):
    __tablename__ = 'players'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True)
    phone = db.Column(db.String(30))
    bio = db.Column(db.Text)
    years_experience = db.Column(db.Integer, default=0)
    hourly_rate = db.Column(db.Float, default=0.0)
    available = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    bookings = db.relationship('Booking', backref='player', lazy=True)

    def __repr__(self):
        return f'<Player {self.name}>'


class Booking(db.Model):
    __tablename__ = 'bookings'

    id = db.Column(db.Integer, primary_key=True)
    player_id = db.Column(db.Integer, db.ForeignKey('players.id'), nullable=False)
    client_name = db.Column(db.String(120), nullable=False)
    client_email = db.Column(db.String(120), nullable=False)
    client_phone = db.Column(db.String(30))
    event_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.String(10), nullable=False)
    end_time = db.Column(db.String(10), nullable=False)
    event_type = db.Column(db.String(120))
    venue = db.Column(db.String(200))
    notes = db.Column(db.Text)
    status = db.Column(db.String(20), default='pending')  # pending, confirmed, cancelled
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<Booking {self.id} – {self.client_name} / {self.player.name}>'

    @property
    def formatted_date(self):
        return self.event_date.strftime('%d %B %Y')


# ─── Routes: Players ──────────────────────────────────────────────────────────

@app.route('/')
def index():
    available_only = request.args.get('available') == '1'
    query = Player.query
    if available_only:
        query = query.filter_by(available=True)
    players = query.order_by(Player.name).all()
    return render_template('index.html', players=players, available_only=available_only)


@app.route('/players/<int:player_id>')
def player_detail(player_id):
    player = Player.query.get_or_404(player_id)
    upcoming_bookings = (
        Booking.query
        .filter_by(player_id=player_id)
        .filter(Booking.event_date >= date.today())
        .filter(Booking.status != 'cancelled')
        .order_by(Booking.event_date)
        .all()
    )
    return render_template('player.html', player=player, upcoming_bookings=upcoming_bookings)


@app.route('/players/new', methods=['GET', 'POST'])
def new_player():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        if not name or not email:
            flash('Name and email are required.', 'danger')
            return render_template('player_form.html', player=None)

        if Player.query.filter_by(email=email).first():
            flash('A player with that email already exists.', 'danger')
            return render_template('player_form.html', player=None)

        player = Player(
            name=name,
            email=email,
            phone=request.form.get('phone', '').strip(),
            bio=request.form.get('bio', '').strip(),
            years_experience=int(request.form.get('years_experience') or 0),
            hourly_rate=float(request.form.get('hourly_rate') or 0.0),
            available='available' in request.form,
        )
        db.session.add(player)
        db.session.commit()
        flash(f'{player.name} has been registered as a French horn player.', 'success')
        return redirect(url_for('player_detail', player_id=player.id))

    return render_template('player_form.html', player=None)


@app.route('/players/<int:player_id>/edit', methods=['GET', 'POST'])
def edit_player(player_id):
    player = Player.query.get_or_404(player_id)

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        if not name or not email:
            flash('Name and email are required.', 'danger')
            return render_template('player_form.html', player=player)

        existing = Player.query.filter_by(email=email).first()
        if existing and existing.id != player_id:
            flash('Another player with that email already exists.', 'danger')
            return render_template('player_form.html', player=player)

        player.name = name
        player.email = email
        player.phone = request.form.get('phone', '').strip()
        player.bio = request.form.get('bio', '').strip()
        player.years_experience = int(request.form.get('years_experience') or 0)
        player.hourly_rate = float(request.form.get('hourly_rate') or 0.0)
        player.available = 'available' in request.form
        db.session.commit()
        flash('Player profile updated.', 'success')
        return redirect(url_for('player_detail', player_id=player.id))

    return render_template('player_form.html', player=player)


# ─── Routes: Bookings ─────────────────────────────────────────────────────────

@app.route('/book/<int:player_id>', methods=['GET', 'POST'])
def book_player(player_id):
    player = Player.query.get_or_404(player_id)
    if not player.available:
        flash(f'{player.name} is not currently available for bookings.', 'warning')
        return redirect(url_for('player_detail', player_id=player_id))

    if request.method == 'POST':
        client_name = request.form.get('client_name', '').strip()
        client_email = request.form.get('client_email', '').strip()
        event_date_str = request.form.get('event_date', '')
        start_time = request.form.get('start_time', '').strip()
        end_time = request.form.get('end_time', '').strip()

        errors = []
        if not client_name:
            errors.append('Your name is required.')
        if not client_email:
            errors.append('Your email is required.')
        if not event_date_str:
            errors.append('Event date is required.')
        if not start_time or not end_time:
            errors.append('Start and end times are required.')

        event_date = None
        if event_date_str:
            try:
                event_date = datetime.strptime(event_date_str, '%Y-%m-%d').date()
                if event_date < date.today():
                    errors.append('Event date must be in the future.')
            except ValueError:
                errors.append('Invalid date format.')

        if errors:
            for err in errors:
                flash(err, 'danger')
            return render_template('book.html', player=player)

        booking = Booking(
            player_id=player_id,
            client_name=client_name,
            client_email=client_email,
            client_phone=request.form.get('client_phone', '').strip(),
            event_date=event_date,
            start_time=start_time,
            end_time=end_time,
            event_type=request.form.get('event_type', '').strip(),
            venue=request.form.get('venue', '').strip(),
            notes=request.form.get('notes', '').strip(),
        )
        db.session.add(booking)
        db.session.commit()
        flash('Booking request submitted! The player will be in touch to confirm.', 'success')
        return redirect(url_for('booking_detail', booking_id=booking.id))

    return render_template('book.html', player=player)


@app.route('/bookings')
def bookings_list():
    status_filter = request.args.get('status', '')
    query = Booking.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    bookings = query.order_by(Booking.event_date.desc()).all()
    return render_template('bookings_list.html', bookings=bookings, status_filter=status_filter)


@app.route('/bookings/<int:booking_id>')
def booking_detail(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    return render_template('booking_detail.html', booking=booking)


@app.route('/bookings/<int:booking_id>/status', methods=['POST'])
def update_booking_status(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    new_status = request.form.get('status')
    if new_status not in ('pending', 'confirmed', 'cancelled'):
        abort(400)
    booking.status = new_status
    db.session.commit()
    flash(f'Booking status updated to {new_status}.', 'success')
    return redirect(url_for('booking_detail', booking_id=booking_id))


# ─── CLI: seed demo data ───────────────────────────────────────────────────────

@app.cli.command('seed')
def seed_db():
    """Populate the database with sample French horn players."""
    players = [
        Player(
            name='Eleanor Voss',
            email='eleanor@example.com',
            phone='07700 900111',
            bio='Principal horn of the Northbridge Symphony for 12 years. '
                'Specialises in orchestral and chamber music.',
            years_experience=15,
            hourly_rate=120.0,
            available=True,
        ),
        Player(
            name='Marco Thiele',
            email='marco@example.com',
            phone='07700 900222',
            bio='Freelance horn player and educator based in the city centre. '
                'Comfortable with classical, jazz, and film sessions.',
            years_experience=8,
            hourly_rate=90.0,
            available=True,
        ),
        Player(
            name='Sophie Brennan',
            email='sophie@example.com',
            phone='07700 900333',
            bio='Recent conservatoire graduate with a growing portfolio '
                'of live performance and recording credits.',
            years_experience=3,
            hourly_rate=65.0,
            available=False,
        ),
    ]
    for p in players:
        if not Player.query.filter_by(email=p.email).first():
            db.session.add(p)
    db.session.commit()
    print('Demo players added.')


# ─── Bootstrap ────────────────────────────────────────────────────────────────

with app.app_context():
    db.create_all()

if __name__ == '__main__':
    app.run(debug=True)

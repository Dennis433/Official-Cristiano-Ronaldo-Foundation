from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
import random
import string
import os
import json
import cloudinary
import cloudinary.uploader

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'cr7_secret_key_2025')

# DATABASE
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get(
    'DATABASE_URL',
    f'sqlite:///{os.path.join(BASE_DIR, "instance", "giveaway.db")}'
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

os.makedirs(os.path.join(BASE_DIR, 'instance'), exist_ok=True)

# CLOUDINARY CONFIG
cloudinary.config(
    cloud_name=os.environ.get('CLOUDINARY_CLOUD_NAME'),
    api_key=os.environ.get('CLOUDINARY_API_KEY'),
    api_secret=os.environ.get('CLOUDINARY_API_SECRET')
)

USE_CLOUDINARY = bool(os.environ.get('CLOUDINARY_CLOUD_NAME'))

# LOCAL UPLOAD FALLBACK
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
GIFTCARD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads', 'giftcards')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(GIFTCARD_FOLDER, exist_ok=True)

db = SQLAlchemy(app)

ADMIN_USERNAME = 'admin'
ADMIN_PASSWORD = 'DeeTiga550019'

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

STAGES = [
    'Picked Up',
    'In Transit',
    'Arrived at Destination Airport',
    'Customs Clearance in Progress',
    'Customs Cleared',
    'Out for Delivery',
    'Delivered'
]

CUSTOMS_STAGE_INDEX = 3

STAGE_ICONS = {
    'Picked Up': '📦',
    'In Transit': '✈️',
    'Arrived at Destination Airport': '🏢',
    'Customs Clearance in Progress': '👮',
    'Customs Cleared': '✅',
    'Out for Delivery': '🚚',
    'Delivered': '✔️'
}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def upload_image(file, folder='packages'):
    """Upload to Cloudinary if configured, else save locally."""
    if USE_CLOUDINARY:
        result = cloudinary.uploader.upload(
            file,
            folder=f'cr7_foundation/{folder}',
            resource_type='image'
        )
        return result['secure_url']
    else:
        import uuid
        ext = file.filename.rsplit('.', 1)[1].lower()
        filename = f"{uuid.uuid4().hex}.{ext}"
        if folder == 'giftcards':
            save_path = os.path.join(GIFTCARD_FOLDER, filename)
            return f'/static/uploads/giftcards/{filename}'
        else:
            save_path = os.path.join(UPLOAD_FOLDER, filename)
            return f'/static/uploads/{filename}'
        file.save(save_path)
        return save_path

def save_file_local(file, folder='packages'):
    """Save file locally and return URL path."""
    import uuid
    ext = file.filename.rsplit('.', 1)[1].lower()
    filename = f"{uuid.uuid4().hex}.{ext}"
    if folder == 'giftcards':
        save_path = os.path.join(GIFTCARD_FOLDER, filename)
        url = f'/static/uploads/giftcards/{filename}'
    else:
        save_path = os.path.join(UPLOAD_FOLDER, filename)
        url = f'/static/uploads/{filename}'
    file.save(save_path)
    return url

def upload_file(file, folder='packages'):
    """Upload to Cloudinary or save locally."""
    if not file or not allowed_file(file.filename):
        return None
    if USE_CLOUDINARY:
        try:
            result = cloudinary.uploader.upload(
                file,
                folder=f'cr7_foundation/{folder}',
                resource_type='image'
            )
            return result['secure_url']
        except Exception as e:
            print(f'Cloudinary upload error: {e}')
            return save_file_local(file, folder)
    else:
        return save_file_local(file, folder)

class Delivery(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tracking_id = db.Column(db.String(20), unique=True, nullable=False)
    item_name = db.Column(db.String(100), nullable=False)
    recipient_name = db.Column(db.String(100), nullable=False)
    recipient_email = db.Column(db.String(100), nullable=False)
    origin = db.Column(db.String(100), nullable=False)
    destination = db.Column(db.String(100), nullable=False)
    images = db.Column(db.Text, default='[]')
    status_index = db.Column(db.Integer, default=0)
    status_timestamps = db.Column(db.Text, default='{}')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    customs_fee = db.Column(db.Float, default=0.0)
    payment_status = db.Column(db.String(20), default='unpaid')
    payment_gift_card_details = db.Column(db.Text, default='')
    payment_gift_card_images = db.Column(db.Text, default='[]')
    payment_submitted_at = db.Column(db.DateTime, nullable=True)
    payment_confirmed_at = db.Column(db.DateTime, nullable=True)

    def get_images(self):
        return json.loads(self.images)

    def get_timestamps(self):
        return json.loads(self.status_timestamps)

    def get_giftcard_images(self):
        return json.loads(self.payment_gift_card_images)

    def current_status(self):
        return STAGES[self.status_index]

with app.app_context():
    db.create_all()

    from sqlalchemy import inspect, text
    inspector = inspect(db.engine)

    try:
        existing_columns = [col['name'] for col in inspector.get_columns('delivery')]
        new_columns = {
            'images': 'TEXT DEFAULT "[]"',
            'status_index': 'INTEGER DEFAULT 0',
            'status_timestamps': 'TEXT DEFAULT "{}"',
            'customs_fee': 'REAL DEFAULT 0.0',
            'payment_status': 'TEXT DEFAULT "unpaid"',
            'payment_gift_card_details': 'TEXT DEFAULT ""',
            'payment_gift_card_images': 'TEXT DEFAULT "[]"',
            'payment_submitted_at': 'DATETIME',
            'payment_confirmed_at': 'DATETIME',
        }
        with db.engine.connect() as conn:
            for col_name, col_def in new_columns.items():
                if col_name not in existing_columns:
                    conn.execute(text(f'ALTER TABLE delivery ADD COLUMN {col_name} {col_def}'))
                    conn.commit()
                    print(f'✅ Added missing column: {col_name}')
    except Exception as e:
        print(f'Migration note: {e}')

def generate_tracking_id():
    return 'CR7-' + ''.join(random.choices(string.digits, k=10))

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/claim')
def claim():
    return render_template('claim.html')

@app.route('/verify', methods=['POST'])
def verify():
    tracking_number = request.form.get('tracking_number', '').strip()
    email = request.form.get('email', '').strip().lower()
    delivery = Delivery.query.filter_by(tracking_id=tracking_number).first()
    if not delivery:
        flash('Tracking number not found. Please check and try again.')
        return redirect(url_for('claim'))
    if delivery.recipient_email.lower() != email:
        flash('Email address does not match our records for this tracking number.')
        return redirect(url_for('claim'))
    return redirect(url_for('track', tracking_id=tracking_number))

@app.route('/track/<tracking_id>')
def track(tracking_id):
    delivery = Delivery.query.filter_by(tracking_id=tracking_id).first()
    if not delivery:
        flash('Tracking number not found.')
        return redirect(url_for('claim'))

    if (delivery.status_index == CUSTOMS_STAGE_INDEX and
            delivery.customs_fee > 0 and
            delivery.payment_status == 'unpaid'):
        return redirect(url_for('payment', tracking_id=tracking_id))

    if (delivery.status_index == CUSTOMS_STAGE_INDEX and
            delivery.payment_status == 'pending'):
        return render_template('payment_pending.html', delivery=delivery)

    return render_template('track.html', delivery=delivery, stages=STAGES, icons=STAGE_ICONS)

@app.route('/payment/<tracking_id>', methods=['GET', 'POST'])
def payment(tracking_id):
    delivery = Delivery.query.filter_by(tracking_id=tracking_id).first()
    if not delivery:
        return redirect(url_for('claim'))

    if request.method == 'POST':
        gift_card_details = request.form.get('gift_card_details', '').strip()
        uploaded_urls = []
        files = request.files.getlist('gift_card_images')
        for file in files:
            url = upload_file(file, folder='giftcards')
            if url:
                uploaded_urls.append(url)

        delivery.payment_gift_card_details = gift_card_details
        delivery.payment_gift_card_images = json.dumps(uploaded_urls)
        delivery.payment_status = 'pending'
        delivery.payment_submitted_at = datetime.utcnow()
        db.session.commit()
        return redirect(url_for('track', tracking_id=tracking_id))

    return render_template('payment.html', delivery=delivery)

@app.route('/admin', methods=['GET', 'POST'])
def admin():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['admin'] = True
            return redirect(url_for('admin'))
        else:
            flash('Invalid credentials. Try again.')
    if not session.get('admin'):
        return render_template('login.html')
    deliveries = Delivery.query.order_by(Delivery.created_at.desc()).all()
    pending_payments = [d for d in deliveries if d.payment_status == 'pending']
    return render_template('admin.html', deliveries=deliveries, stages=STAGES, pending_payments=pending_payments)

@app.route('/logout')
def logout():
    session.pop('admin', None)
    return redirect(url_for('admin'))

@app.route('/admin/create', methods=['GET', 'POST'])
def create_delivery():
    if not session.get('admin'):
        return redirect(url_for('admin'))
    tracking_id = generate_tracking_id()
    if request.method == 'POST':
        uploaded_urls = []
        files = request.files.getlist('images')
        for file in files:
            url = upload_file(file, folder='packages')
            if url:
                uploaded_urls.append(url)

        timestamps = {STAGES[0]: datetime.utcnow().strftime('%b %d %Y • %I:%M %p')}
        customs_fee = float(request.form.get('customs_fee', 0) or 0)

        delivery = Delivery(
            tracking_id=request.form.get('tracking_id'),
            item_name=request.form.get('item_name'),
            recipient_name=request.form.get('recipient_name'),
            recipient_email=request.form.get('recipient_email').lower(),
            origin=request.form.get('origin'),
            destination=request.form.get('destination'),
            images=json.dumps(uploaded_urls),
            status_index=0,
            status_timestamps=json.dumps(timestamps),
            customs_fee=customs_fee,
            payment_status='unpaid'
        )
        db.session.add(delivery)
        db.session.commit()
        flash(f'Delivery created! Tracking ID: {delivery.tracking_id}')
        return redirect(url_for('admin'))
    return render_template('delivery_form.html', tracking_id=tracking_id)

@app.route('/admin/confirm_payment/<int:id>')
def confirm_payment(id):
    if not session.get('admin'):
        return redirect(url_for('admin'))
    delivery = Delivery.query.get_or_404(id)
    delivery.payment_status = 'confirmed'
    delivery.payment_confirmed_at = datetime.utcnow()
    db.session.commit()
    flash(f'Payment confirmed for {delivery.tracking_id}')
    return redirect(url_for('admin'))

@app.route('/admin/reject_payment/<int:id>')
def reject_payment(id):
    if not session.get('admin'):
        return redirect(url_for('admin'))
    delivery = Delivery.query.get_or_404(id)
    delivery.payment_status = 'unpaid'
    delivery.payment_gift_card_details = ''
    delivery.payment_gift_card_images = '[]'
    delivery.payment_submitted_at = None
    db.session.commit()
    flash(f'Payment rejected for {delivery.tracking_id} — user must resubmit.')
    return redirect(url_for('admin'))

@app.route('/admin/update_status/<int:id>/<direction>')
def update_status(id, direction):
    if not session.get('admin'):
        return redirect(url_for('admin'))
    delivery = Delivery.query.get_or_404(id)
    timestamps = delivery.get_timestamps()

    if (direction == 'forward' and
            delivery.status_index == CUSTOMS_STAGE_INDEX and
            delivery.customs_fee > 0 and
            delivery.payment_status != 'confirmed'):
        flash('Cannot advance — customs payment has not been confirmed yet.')
        return redirect(url_for('admin'))

    if direction == 'forward' and delivery.status_index < len(STAGES) - 1:
        delivery.status_index += 1
        new_stage = STAGES[delivery.status_index]
        timestamps[new_stage] = datetime.utcnow().strftime('%b %d %Y • %I:%M %p')
        delivery.status_timestamps = json.dumps(timestamps)
        flash(f'Status updated to: {new_stage}')

    elif direction == 'back' and delivery.status_index > 0:
        old_stage = STAGES[delivery.status_index]
        if old_stage in timestamps:
            del timestamps[old_stage]
        delivery.status_index -= 1
        delivery.status_timestamps = json.dumps(timestamps)
        flash(f'Status reverted to: {STAGES[delivery.status_index]}')

    db.session.commit()
    return redirect(url_for('admin'))

@app.route('/admin/delete/<int:id>')
def delete_delivery(id):
    if not session.get('admin'):
        return redirect(url_for('admin'))
    delivery = Delivery.query.get_or_404(id)
    db.session.delete(delivery)
    db.session.commit()
    flash('Delivery deleted.')
    return redirect(url_for('admin'))

if __name__ == '__main__':
    app.run(debug=True)
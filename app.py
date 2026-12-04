
from flask import Flask, render_template
from config import SECRET_KEY
from routes.buku import buku_bp
from routes.peminjaman import peminjaman_bp

app = Flask(__name__)
app.secret_key = SECRET_KEY

app.register_blueprint(buku_bp)
app.register_blueprint(peminjaman_bp)


@app.route('/')
def home():
    return render_template('home.html')


if __name__ == '__main__':
    app.run(debug=True)

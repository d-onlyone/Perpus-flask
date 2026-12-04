
import re
import pymysql

from flask import Blueprint, render_template, request, redirect, url_for, flash
from db import get_db_connection

buku_bp = Blueprint('buku', __name__, url_prefix='/buku')


def ambil_form():
    return {
        'id_buku': request.form.get('id_buku', '').strip().upper(),
        'judul': request.form.get('judul', '').strip(),
        'pengarang': request.form.get('pengarang', '').strip(),
        'penerbit': request.form.get('penerbit', '').strip(),
        'tahun_terbit': request.form.get('tahun_terbit', '').strip(),
        'stok': request.form.get('stok', '').strip()
    }


def validasi(data, cek_id=True):
    errors = []

    if cek_id and not re.fullmatch(r'B\d{3}', data['id_buku']):
        errors.append('ID buku harus menggunakan format B001, B002, dan seterusnya.')

    if not data['judul']:
        errors.append('Judul buku wajib diisi.')

    if not data['pengarang']:
        errors.append('Pengarang wajib diisi.')

    if data['tahun_terbit']:
        if not data['tahun_terbit'].isdigit():
            errors.append('Tahun terbit harus berupa angka.')
        elif not 1900 <= int(data['tahun_terbit']) <= 2100:
            errors.append('Tahun terbit harus antara 1900 sampai 2100.')

    if not data['stok'].isdigit():
        errors.append('Stok harus berupa angka minimal 0.')

    return errors


def nilai(data):
    tahun = int(data['tahun_terbit']) if data['tahun_terbit'] else None

    return (
        data['judul'],
        data['pengarang'],
        data['penerbit'] or None,
        tahun,
        int(data['stok'])
    )


@buku_bp.route('/')
def index():
    q = request.args.get('q', '').strip()
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            if q:
                cursor.execute("""
                    SELECT * FROM buku
                    WHERE judul LIKE %s OR pengarang LIKE %s
                    ORDER BY id_buku
                """, (f'%{q}%', f'%{q}%'))
            else:
                cursor.execute("""
                    SELECT * FROM buku
                    ORDER BY id_buku
                """)

            data_buku = cursor.fetchall()

        return render_template('buku/index.html', buku=data_buku, q=q)
    finally:
        connection.close()


@buku_bp.route('/tambah', methods=['GET', 'POST'])
def tambah():
    if request.method == 'POST':
        data = ambil_form()
        errors = validasi(data)

        if errors:
            return render_template(
                'buku/form.html',
                judul_halaman='Tambah Buku',
                data=data,
                errors=errors
            )

        connection = get_db_connection()

        try:
            with connection.cursor() as cursor:
                cursor.execute("""
                    INSERT INTO buku
                    (id_buku, judul, pengarang, penerbit, tahun_terbit, stok)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (data['id_buku'], *nilai(data)))

            connection.commit()
            flash('Buku berhasil ditambahkan.', 'success')
            return redirect(url_for('buku.index'))

        except pymysql.err.IntegrityError as e:
            connection.rollback()

            if e.args[0] == 1062:
                errors = ['ID buku sudah digunakan.']
                return render_template(
                    'buku/form.html',
                    judul_halaman='Tambah Buku',
                    data=data,
                    errors=errors
                )
            raise

        finally:
            connection.close()

    return render_template(
        'buku/form.html',
        judul_halaman='Tambah Buku',
        data=None,
        errors=[]
    )


@buku_bp.route('/edit/<id_buku>', methods=['GET', 'POST'])
def edit(id_buku):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM buku WHERE id_buku=%s",
                (id_buku,)
            )
            data_lama = cursor.fetchone()

            if data_lama is None:
                return 'Data buku tidak ditemukan', 404

            if request.method == 'POST':
                data = ambil_form()
                errors = validasi(data, cek_id=False)

                if errors:
                    data['id_buku'] = id_buku
                    return render_template(
                        'buku/form.html',
                        judul_halaman='Edit Buku',
                        data=data,
                        errors=errors
                    )

                cursor.execute("""
                    UPDATE buku
                    SET judul=%s, pengarang=%s, penerbit=%s,
                        tahun_terbit=%s, stok=%s
                    WHERE id_buku=%s
                """, (*nilai(data), id_buku))

                connection.commit()
                flash('Data buku berhasil diperbarui.', 'success')
                return redirect(url_for('buku.index'))

            return render_template(
                'buku/form.html',
                judul_halaman='Edit Buku',
                data=data_lama,
                errors=[]
            )

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@buku_bp.route('/hapus/<id_buku>', methods=['POST'])
def hapus(id_buku):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM buku WHERE id_buku=%s",
                (id_buku,)
            )

        connection.commit()
        flash('Buku berhasil dihapus.', 'success')

    except pymysql.err.IntegrityError as e:
        connection.rollback()

        if e.args[0] == 1451:
            flash(
                'Buku tidak dapat dihapus karena memiliki riwayat peminjaman.',
                'danger'
            )
        else:
            raise

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

    return redirect(url_for('buku.index'))

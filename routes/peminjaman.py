
from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, url_for

from db import get_db_connection

peminjaman_bp = Blueprint(
    'peminjaman',
    __name__,
    url_prefix='/peminjaman'
)


class GagalProses(Exception):
    """Pelanggaran aturan bisnis yang aman ditampilkan kepada pengguna."""


SQL_DAFTAR = """
    SELECT
        p.id_pinjam,
        a.nama,
        b.judul,
        p.tgl_pinjam,
        p.tgl_kembali,
        p.status,
        CASE
            WHEN p.status = 'dipinjam'
            THEN GREATEST(DATEDIFF(CURDATE(), p.tgl_pinjam) - 7, 0)
            ELSE 0
        END AS hari_terlambat
    FROM peminjaman p
    INNER JOIN anggota a ON a.id_anggota = p.id_anggota
    INNER JOIN buku b ON b.id_buku = p.id_buku
"""


# READ: daftar peminjaman dan filter status
@peminjaman_bp.route('/')
def index():
    status = request.args.get('status', '')
    sql = SQL_DAFTAR
    params = ()

    if status in ('dipinjam', 'kembali'):
        sql += " WHERE p.status = %s"
        params = (status,)

    sql += " ORDER BY p.tgl_pinjam DESC, p.id_pinjam DESC"

    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            daftar = cursor.fetchall()

        return render_template(
            'peminjaman/index.html',
            daftar=daftar,
            status=status
        )
    finally:
        connection.close()


# CREATE: tambah peminjaman
@peminjaman_bp.route('/tambah', methods=['GET', 'POST'])
def tambah():
    connection = get_db_connection()
    errors = []

    data = {
        'id_anggota': '',
        'id_buku': '',
        'tgl_pinjam': date.today().isoformat()
    }

    try:
        if request.method == 'POST':
            data = {
                'id_anggota': request.form.get('id_anggota', '').strip(),
                'id_buku': request.form.get('id_buku', '').strip(),
                'tgl_pinjam': request.form.get('tgl_pinjam', '').strip()
            }

            if not data['id_anggota'] or not data['id_buku']:
                errors.append('Anggota dan buku wajib dipilih.')

            try:
                date.fromisoformat(data['tgl_pinjam'])
            except ValueError:
                errors.append('Tanggal pinjam tidak valid.')

            if not errors:
                try:
                    with connection.cursor() as cursor:
                        cursor.execute(
                            """
                            SELECT stok FROM buku
                            WHERE id_buku = %s
                            FOR UPDATE
                            """,
                            (data['id_buku'],)
                        )

                        buku_dipilih = cursor.fetchone()

                        if buku_dipilih is None or buku_dipilih['stok'] < 1:
                            raise GagalProses(
                                'Stok buku habis atau buku tidak ditemukan.'
                            )

                        cursor.execute(
                            """
                            INSERT INTO peminjaman
                            (id_anggota, id_buku, tgl_pinjam, status)
                            VALUES (%s, %s, %s, 'dipinjam')
                            """,
                            (
                                data['id_anggota'],
                                data['id_buku'],
                                data['tgl_pinjam']
                            )
                        )

                        cursor.execute(
                            """
                            UPDATE buku
                            SET stok = stok - 1
                            WHERE id_buku = %s
                            """,
                            (data['id_buku'],)
                        )

                    connection.commit()
                    flash('Peminjaman berhasil dicatat.', 'success')
                    return redirect(url_for('peminjaman.index'))

                except GagalProses as ex:
                    connection.rollback()
                    errors.append(str(ex))

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT id_anggota, nama FROM anggota ORDER BY id_anggota"
            )
            anggota = cursor.fetchall()

            cursor.execute(
                """
                SELECT id_buku, judul, stok
                FROM buku
                WHERE stok > 0
                ORDER BY judul
                """
            )
            buku = cursor.fetchall()

        return render_template(
            'peminjaman/form.html',
            data=data,
            errors=errors,
            anggota=anggota,
            buku=buku
        )

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# UPDATE: proses pengembalian
@peminjaman_bp.route('/<int:id_pinjam>/kembalikan', methods=['POST'])
def kembalikan(id_pinjam):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id_buku, status
                FROM peminjaman
                WHERE id_pinjam = %s
                FOR UPDATE
                """,
                (id_pinjam,)
            )

            peminjaman = cursor.fetchone()

            if peminjaman is None or peminjaman['status'] != 'dipinjam':
                raise GagalProses(
                    'Transaksi tidak ditemukan atau sudah dikembalikan.'
                )

            cursor.execute(
                """
                UPDATE peminjaman
                SET status = 'kembali', tgl_kembali = CURDATE()
                WHERE id_pinjam = %s
                """,
                (id_pinjam,)
            )

            cursor.execute(
                """
                UPDATE buku
                SET stok = stok + 1
                WHERE id_buku = %s
                """,
                (peminjaman['id_buku'],)
            )

        connection.commit()
        flash('Buku berhasil dikembalikan.', 'success')

    except GagalProses as ex:
        connection.rollback()
        flash(str(ex), 'danger')

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

    return redirect(url_for('peminjaman.index'))


# DELETE: hapus transaksi peminjaman
@peminjaman_bp.route('/<int:id_pinjam>/hapus', methods=['POST'])
def hapus(id_pinjam):
    connection = get_db_connection()

    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id_buku, status
                FROM peminjaman
                WHERE id_pinjam = %s
                FOR UPDATE
                """,
                (id_pinjam,)
            )

            peminjaman = cursor.fetchone()

            if peminjaman is None:
                raise GagalProses('Transaksi tidak ditemukan.')

            if peminjaman['status'] == 'dipinjam':
                cursor.execute(
                    """
                    UPDATE buku
                    SET stok = stok + 1
                    WHERE id_buku = %s
                    """,
                    (peminjaman['id_buku'],)
                )

            cursor.execute(
                "DELETE FROM peminjaman WHERE id_pinjam = %s",
                (id_pinjam,)
            )

        connection.commit()
        flash('Transaksi berhasil dihapus.', 'success')

    except GagalProses as ex:
        connection.rollback()
        flash(str(ex), 'danger')

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

    return redirect(url_for('peminjaman.index'))

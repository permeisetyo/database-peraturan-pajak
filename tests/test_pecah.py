import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
from pecah_pasal import pecah
D = os.path.join(os.path.dirname(__file__), 'fixtures')

def test_peraturan_perubahan_pmk71():
    teks = open(os.path.join(D, 'pmk71_batang_tubuh.txt'), encoding='utf8').read() + '\nAgar setiap orang mengetahuinya\n'
    hasil = pecah(teks, 29)
    harap = json.load(open(os.path.join(D, 'pmk71_pasal.json'), encoding='utf8'))
    assert [h['nomor_pasal'] for h in hasil] == ['I', '14', '16', '21A', '23', '27A', '32', 'I angka 7', 'II']
    assert [h['isi'] for h in hasil] == [h['isi'] for h in harap]

def test_peraturan_biasa_dengan_bab():
    # naskah buatan khusus untuk uji struktur (bukan teks peraturan asli)
    teks = """
                                BAB I
                           KETENTUAN UMUM
                               Pasal 1
Dalam Peraturan ini yang dimaksud dengan:
     1.  Contoh istilah pertama adalah uraian
         yang berlanjut ke baris berikutnya.
     2.  Contoh istilah kedua.
                                - 2 -
                               BAB II
                           CONTOH BAB KEDUA
                               Pasal 2
(1)  Contoh ayat satu yang memuat:
     a.  huruf a; dan
     b.  huruf b.
(2)  Contoh ayat dua.
Agar setiap orang mengetahuinya
"""
    h = pecah(teks, 1)
    assert [x['nomor_pasal'] for x in h] == ['1', '2']
    assert h[0]['bab'] == 'BAB I · KETENTUAN UMUM' and h[1]['bab'] == 'BAB II · CONTOH BAB KEDUA'
    assert h[0]['isi'].split('\n')[1] == '1. Contoh istilah pertama adalah uraian yang berlanjut ke baris berikutnya.'
    assert h[1]['isi'].split('\n') == ['(1) Contoh ayat satu yang memuat:', 'a. huruf a; dan', 'b. huruf b.', '(2) Contoh ayat dua.']


def test_catatan_tte_dibuang():
    import teks as T
    t = ('(1) Pasal satu.\n  a. huruf Dokumen ini telah ditandatangani menggunakan sertifikat elektronik yang diterbitkan oleh '
         'Balai Besar Sertifikasi Elektronik (BSrE), BSSN. Untuk memastikan keaslian tanda tangan elektronik, silakan pindai '
         'QR Code pada laman https://satu.kemenkeu.go.id atau unggah dokumen pada laman https://tte.komdigi.go.id/verifyPDF lanjut.\n  b. dua')
    assert T.hapus_tte(t) == '(1) Pasal satu.\n  a. huruf lanjut.\n  b. dua'
    # istilah "Sertifikat Elektronik" di isi pasal tidak disentuh
    s = 'Sertifikat Elektronik adalah sertifikat yang memuat Tanda Tangan Elektronik.'
    assert T.hapus_tte(s) == s


def test_lampiran_sesudah_penutup_dipotong():
    import teks as T
    ps = [{'nomor_pasal': '7', 'isi': 'Isi pasal tujuh.'},
          {'nomor_pasal': '8', 'isi': 'Peraturan Menteri ini mulai berlaku pada tanggal diundangkan. Agar setiap orang '
           'mengetahuinya, memerintahkan pengundangan. Ditetapkan di Jakarta pada tanggal 7 Desember 2026 MENTERI '
           'KEUANGAN REPUBLIK INDONESIA, ttd. SUAHASIL NAZARA BERITA NEGARA REPUBLIK INDONESIA TAHUN 2026 NOMOR 5 '
           'LAMPIRAN PERATURAN MENTERI KEUANGAN NOMOR 88 TAHUN 2026 daftar produk Naraga Plus MRE dan lain-lain'},
          {'nomor_pasal': '1', 'isi': 'formulir yang terbaca sebagai pasal'}]
    h = T.potong_penutup([dict(x) for x in ps], 'PMK')
    assert len(h) == 2 and h[1]['isi'].endswith(T.CATATAN_LAMPIRAN.strip()) and 'Naraga' not in h[1]['isi']
    assert 'SUAHASIL NAZARA' in h[1]['isi']
    # PP: sesudah penutup ada Penjelasan, tidak disentuh
    assert T.potong_penutup([dict(x) for x in ps], 'PP') == ps

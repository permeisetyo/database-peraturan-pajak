import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import djp, kode

class R:
    def __init__(s, t): s.text = t; s.status_code = 200
    def raise_for_status(s): pass

def baca(nama):
    html = open(os.path.join(os.path.dirname(__file__), 'fixtures', nama), encoding='utf8').read()
    djp.ambil = lambda u, **k: R(html)
    return djp.baca('/id/peraturan/x')

def test_kode():
    assert kode.normalisasi('Peraturan Direktur Jenderal Pajak Nomor PER-8/PJ/2026')[3] == 'PER-8/PJ/2026'
    assert kode.normalisasi('80/PMK.05/2007')[:3] == ('PMK', '80', 2007)
    assert kode.normalisasi('Keputusan Menteri Keuangan Nomor 53/MK/EF.2/2026')[0] == 'KMK'

def test_perubahan():
    m = baca('djp_per8.html')
    assert m['kode'] == 'PER-8/PJ/2026' and m['tgl_berlaku'] == '2026-07-28'
    assert m['relasi'][0]['jenis_relasi'] == 'MENGUBAH' and m['relasi'][0]['kode'] == 'PER-10/PJ/2024'
    i = m['_pasal'][0]['isi']
    assert '#Pasal 7' in i and '@1.' in i

def test_penutup():
    m = baca('djp_per10.html')
    assert m['tgl_berlaku'] == '2025-01-01'
    assert {'PER-5/PJ/2017', 'PER-9/PJ/2020'} <= {x['kode'] for x in m['relasi'] if x['jenis_relasi'] == 'MENCABUT'}
    assert [p['nomor_pasal'] for p in m['_pasal']] == ['1', '3', '12', '13']

def test_naskah_pb_legal_uu_lama():
    """Bentuk halaman baru pajak.go.id: judul pasal di data-subhead, huruf/angka dari <ol data-list>."""
    from bs4 import BeautifulSoup
    import djp
    s = BeautifulSoup(open(os.path.join(os.path.dirname(__file__), 'fixtures', 'djp_pb_uu36.html'), encoding='utf8').read(), 'html.parser')
    ps = djp.pasal_dari_baris(djp.baris_pb(s.find(id='naskah-peraturan')))
    assert [p['nomor_pasal'] for p in ps] == ['I', 'II']
    assert '#Pasal 4' in ps[0]['isi'] and '    b. badan; dan' in ps[0]['isi'] and '      2. tidak menjalankan usaha.' in ps[0]['isi']
    assert djp.berlaku(ps)[0] == '2009-01-01'

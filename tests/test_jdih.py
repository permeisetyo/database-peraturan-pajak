import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import jdih

class R:
    def __init__(s, t, c=200): s.text, s.status_code = t, c
    def raise_for_status(s): pass

# HTML tiruan dengan susunan label seperti halaman detail JDIH Kemenkeu (bukan salinan halaman asli)
HTML = """<html><body><h1>PMK 99 TAHUN 2026</h1><span>Berlaku</span>
<div>Kode</div><div>PMK 99 TAHUN 2026</div><div>Judul</div><div>Contoh Judul tentang Keberatan di Bidang Perpajakan</div>
<div>Subyek</div><div>KEBERATAN</div><div>Tanggal Penetapan</div><div>29 Sep 2026</div>
<div>Tanggal Pengundangan</div><div>01 Okt 2026</div><div>Tanggal Berlaku</div><div>01 Okt 2026 - s.d. Dicabut</div>
<div>Mencabut</div><div>Dokumen ini mencabut 250/PMK.03/2008 tentang Contoh Judul Lama</div>
<div>12 Des 2023</div><div>Dokumen ini mengubah PMK 118 TAHUN 2024 tentang Tata Cara Pembetulan</div>
<a href="/api/download/e60a82e0-b218-40f5-9d18-b924aa1e11ce/2026pmkeuangan099.pdf">Unduh</a></body></html>"""

def test_baca(monkeypatch):
    monkeypatch.setattr(jdih, 'ambil', lambda url, **k: R(HTML))
    m = jdih.baca('PMK', 99, 2026)
    assert m['judul'].startswith('Contoh Judul tentang Keberatan')
    assert m['tgl_ditetapkan'] == '2026-09-29' and m['tgl_berlaku'] == '2026-10-01'
    assert m['pdf'].endswith('2026pmkeuangan099.pdf') and m['pdf'].startswith('https://')
    kode = {(r['jenis_relasi'], r['kode']) for r in m['relasi']}
    assert ('MENCABUT', '250/PMK.03/2008') in kode and ('MENGUBAH', 'PMK 118 TAHUN 2024') in kode

def test_tidak_ada(monkeypatch):
    monkeypatch.setattr(jdih, 'ambil', lambda url, **k: R('<html><body>Halaman tidak ditemukan</body></html>'))
    assert jdih.baca('PMK', 999, 2026) is None

import json, os, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import cek_status as C

D = os.path.join(os.path.dirname(__file__), 'jdih')
def hal(n): return open(os.path.join(D, n + '.html'), encoding='utf8').read()

def test_dicabut_dan_diubah():
    k, d = C.urai(hal('527-kmk-03-2003'), '527/KMK.03/2003')
    assert k == 'ok' and d['status'] == 'Dicabut'
    assert d['dicabut_oleh'] == ['80/PMK.03/2012'] and d['diubah_oleh'] == ['28/PMK.03/2006']

def test_pp_dicabut_pp():
    k, d = C.urai(hal('pp-81-tahun-2015'), 'PP 81 Tahun 2015')
    assert k == 'ok' and d['status'] == 'Dicabut' and d['dicabut_oleh'] == ['PP 49 Tahun 2022']
    assert 'PP 48 Tahun 2020' in d['diubah_oleh']
    # yang DICABUT oleh PP 81 (PP 12/2001 dst.) tidak boleh terbaca sebagai pencabut PP 81
    assert 'PP 12 Tahun 2001' not in d['dicabut_oleh']

def test_berlaku_yang_mencabut_lain():
    k, d = C.urai(hal('pp-49-tahun-2022'), 'PP 49 Tahun 2022')
    assert k == 'ok' and d['status'] == 'Berlaku' and d['dicabut_oleh'] == []

def test_uu_diubah_dan_lebih_baru():
    k, d = C.urai(hal('uu-36-tahun-2008'), 'UU 36 Tahun 2008')
    assert d['status'] == 'Berlaku' and d['lebih_baru'] and d['dicabut_oleh'] == []
    assert d['diubah_oleh'] == ['UU 7 Tahun 2021', 'UU 11 Tahun 2020']

def test_halaman_kosong_tidak_ada():
    for n in ('999-kmk-09-2099', '10-kmk-01-2006', 'pmk-101-tahun-2016', 'kep-5-pj-31-2007'):
        assert C.urai(hal(n), 'x')[0] == 'tidak_ada'

def test_pmk_format_tahun_cocok_dengan_unit():
    k, d = C.urai(hal('101-pmk-010-2016'), 'PMK 101 Tahun 2016')
    assert k == 'ok' and d['status'] == 'Berlaku'

def test_nomor_tidak_cocok():
    # halaman ada, tapi untuk peraturan lain: jangan dipakai
    assert C.urai(hal('527-kmk-03-2003'), '527/KMK.03/2004')[0] == 'beda_dokumen'
    assert C.urai(hal('pp-81-tahun-2015'), 'PP 18 Tahun 2015')[0] == 'beda_dokumen'
    assert C.urai(hal('101-pmk-010-2016'), 'PMK 101 Tahun 2015')[0] == 'beda_dokumen'
    assert C.urai(hal('101-pmk-010-2016'), '101/KMK.010/2016')[0] == 'beda_dokumen'

def test_slug():
    s = C.slug_jdih
    assert s({'nomor_lengkap': '10/KMK.01/2006'}) == ['10-kmk-01-2006']
    assert s({'nomor_lengkap': '04/PMK.010/2005'}) == ['4-pmk-010-2005']        # unit 010 tidak diubah
    assert s({'nomor_lengkap': 'PP 49 Tahun 2022'}) == ['pp-49-tahun-2022']
    assert s({'nomor_lengkap': 'PMK 1 Tahun 2009', 'url_sumber': 'https://www.pajak.go.id/id/peraturan/2v3qQP53rD-143-1-pmk-01-2009'})[0] == '1-pmk-01-2009'
    assert s({'nomor_lengkap': 'PMK 101 Tahun 2016', 'url_sumber': 'https://www.pajak.go.id/id/peraturan/x-101-pmk-010-2016'}) == ['101-pmk-010-2016', 'pmk-101-tahun-2016']
    assert s({'nomor_lengkap': 'UU 36 Tahun 2008'}) == ['uu-36-tahun-2008']
    assert s({'nomor_lengkap': '144/KM.5/2000'}) == ['144-km-5-2000']

class R:
    def __init__(s, code, text=''): s.status_code, s.text = code, text

def jalan(monkeypatch, tmp_path, jawab, hasil_awal=None):
    """Jalankan main() dengan JDIH tiruan. jawab: fungsi url -> R atau Exception."""
    db = {'jenis_peraturan': [{'id': 1, 'kode': 'KMK'}, {'id': 2, 'kode': 'PER'}],
          'peraturan': [{'id': 10, 'jenis_id': 1, 'nomor_lengkap': '527/KMK.03/2003'},
                        {'id': 11, 'jenis_id': 1, 'nomor_lengkap': '999/KMK.09/2099'},
                        {'id': 12, 'jenis_id': 2, 'nomor_lengkap': 'PER-1/PJ/2006'}]}
    os.makedirs(tmp_path / 'data', exist_ok=True)
    json.dump(db, open(tmp_path / 'data' / 'db_dasar.json', 'w'))
    f = tmp_path / 'data' / 'cek_status_daftar.json'
    json.dump({'ids': [10, 11, 12], 'hasil': hasil_awal or {}}, open(f, 'w'))
    def get(url, timeout=None):
        x = jawab(url)
        if isinstance(x, Exception): raise x
        return x
    monkeypatch.setitem(sys.modules, 'jdih', types.SimpleNamespace(BASE='https://j', SES=types.SimpleNamespace(get=get)))
    monkeypatch.setattr(C, 'ROOT', str(tmp_path)); monkeypatch.setattr(C, 'F', str(f))
    monkeypatch.setattr(C.time, 'sleep', lambda s: None)
    monkeypatch.setattr(sys, 'argv', ['x', '--menit', '5'])
    C.main()
    return json.load(open(f))['hasil']

def test_main_normal(monkeypatch, tmp_path):
    h = jalan(monkeypatch, tmp_path, lambda u: R(200, hal('527-kmk-03-2003') if '527' in u else hal('999-kmk-09-2099')))
    assert h['10']['kondisi'] == 'ok' and h['10']['dicabut_oleh'] == ['80/PMK.03/2012']
    assert h['11']['kondisi'] == 'tidak_ada'
    assert h['12']['kondisi'] == 'tidak_ada'          # peraturan Dirjen kini ikut dicek; JDIH tiruan tidak memuatnya

def test_galat_jaringan_dicoba_ulang(monkeypatch, tmp_path):
    h = jalan(monkeypatch, tmp_path, lambda u: TimeoutError())
    assert h['10']['kondisi'] == 'galat' and h['10']['coba'] == 1     # bukan dianggap 'tidak ada'
    h = jalan(monkeypatch, tmp_path, lambda u: R(200, hal('527-kmk-03-2003')), hasil_awal=h)
    assert h['10']['kondisi'] == 'ok'                                  # jalan berikutnya mengulang yang galat

def test_server_sibuk(monkeypatch, tmp_path):
    h = jalan(monkeypatch, tmp_path, lambda u: R(503))
    assert h['10']['kondisi'] == 'galat' and h['11']['kondisi'] == 'galat'

def test_batas_coba(monkeypatch, tmp_path):
    awal = {'10': {'kondisi': 'galat', 'coba': 3}}
    dipanggil = []
    h = jalan(monkeypatch, tmp_path, lambda u: dipanggil.append(u) or R(200, hal('999-kmk-09-2099')), hasil_awal=awal)
    assert h['10']['coba'] == 3 and not any('527' in u for u in dipanggil)

def test_yang_selesai_tidak_dicek_lagi(monkeypatch, tmp_path):
    awal = {'10': {'kondisi': 'ok', 'status': 'Dicabut'}}
    dipanggil = []
    jalan(monkeypatch, tmp_path, lambda u: dipanggil.append(u) or R(200, ''), hasil_awal=awal)
    assert not any('527' in u for u in dipanggil)

def test_halaman_umum_bukan_dokumen_diulang():
    umum = '<html><body>' + 'Beranda Berita Layanan Pencarian Peraturan FAQ Hubungi Kami ' * 10 + '</body></html>'
    assert C.urai(umum, '527/KMK.03/2003')[0] == 'galat'

def test_kerangka_situs_tanpa_dokumen():
    kerangka = '<html><body>Dokumen Hukum Informasi Perihal Dokumen Hukum Peraturan Monografi Artikel Hukum Putusan Pengadilan ' * 4 + '</body></html>'
    assert C.urai(kerangka, '10/KMK.03/2011')[0] == 'tidak_ada'

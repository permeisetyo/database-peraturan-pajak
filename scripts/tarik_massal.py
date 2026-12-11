"""Pengambilan massal peraturan lama dari JDIH Kemenkeu (sekali jalan, bertahap).

Menyisir nomor demi nomor per jenis dan per tahun (terbaru dulu, mundur sampai TAHUN_AWAL = 1983),
ditambah daftar DASAR (undang-undang tua yang masih berlaku). Yang relevan dengan pajak/kepabeanan
diunduh, dipecah per pasal, lalu langsung ditandai "setuju" + "otomatis" (tanpa tinjau manual);
terbitkan.py memasukkannya ke database dengan tanda ditinjau=false.

Bisa dihentikan kapan saja: posisi terakhir disimpan di data/status_massal.json dan dilanjutkan
pada jalan berikutnya. --menit membatasi lama satu jalan (GitHub Actions maksimal 6 jam per job).

  python scripts/tarik_massal.py --menit 300
  python scripts/tarik_massal.py --jenis PMK --dari 2024 --menit 30
"""
import argparse, datetime as dt, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import jdih, topik
from cek_harian import proses, muat, simpan, slug, DB, INBOX

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS = os.path.join(ROOT, 'data', 'status_massal.json')
TAHUN_AWAL = 1983
# jenis yang baru ada sejak tahun tertentu (sebelum 2005 peraturan menteri berbentuk KMK, peraturan presiden berbentuk Keppres)
MULAI = {'PMK': 2005, 'PERPRES': 2005}
# jenis -> berapa nomor berturut-turut kosong sebelum tahun itu dianggap habis
JENIS = {'UU': 8, 'PERPPU': 4, 'PP': 10, 'PERPRES': 12, 'PMK': 12, 'KMK': 30}
# Format alamat jenis lain (PER/SE Dirjen) ditambahkan setelah contohnya diketahui; lihat jdih.url_dok.
DASAR = ['UU 6 1983', 'UU 7 1983', 'UU 8 1983', 'UU 12 1985', 'UU 10 1995', 'UU 19 1997', 'UU 14 2002',
         'UU 9 1994', 'UU 16 2000', 'UU 17 2000', 'UU 18 2000', 'UU 19 2000', 'UU 17 2006', 'UU 16 2009',
         'UU 28 2007', 'UU 36 2008', 'UU 42 2009']
# judul yang memuat kata "pajak" tapi bukan peraturan yang perlu dibaca (mis. KMK kurs mingguan)
ABAIKAN = r'nilai kurs|kurs sebagai dasar|pengangkatan|pemberhentian|penunjukan pejabat|organisasi dan tata kerja|tunjangan|anggaran'

def perlu(meta):
    teks = ' '.join(filter(None, [meta.get('judul'), meta.get('Subyek'), meta.get('Bidang')]))
    return topik.relevan(teks) and not re.search(ABAIKAN, teks.lower())

def sudah_lengkap(db, kode, nomor, tahun):
    """Sudah ada dan bukan sekadar rujukan kosong (peraturan yang tercatat karena disebut di relasi)."""
    j = {x['id']: x['kode'] for x in db['jenis_peraturan']}
    for p in db['peraturan']:
        if j.get(p['jenis_id']) == kode and str(p.get('nomor')) == str(nomor) and p.get('tahun') == tahun:
            return p.get('url_sumber', '').rstrip('/') != jdih.BASE
    return False

def ambil_satu(db, kode, nomor, tahun, hasil):
    meta = jdih.baca(kode, nomor, tahun)
    if not meta: return False
    if perlu(meta) and not sudah_lengkap(db, kode, nomor, tahun) and not os.path.exists(os.path.join(INBOX, slug(kode, nomor, tahun), 'meta.json')):
        proses(meta, db, [], lampiran=False)
        f = os.path.join(INBOX, slug(kode, nomor, tahun), 'meta.json')
        m = muat(f, None)
        if m:
            m['status'] = 'setuju'; m['otomatis'] = True; simpan(f, m)
            hasil.append(meta['kode']); print('  +', meta['kode'], '—', (meta.get('judul') or '')[:90], flush=True)
    return True

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--menit', type=float, default=300); ap.add_argument('--jenis', default='')
    ap.add_argument('--dari', type=int, default=0); ap.add_argument('--maks', type=int, default=0)
    a = ap.parse_args()
    batas = time.time() + a.menit * 60
    db = muat(DB, None); st = muat(STATUS, {'dasar_selesai': False, 'jenis': {}, 'jumlah': 0})
    hasil = []
    def habis(): return time.time() > batas or (a.maks and len(hasil) >= a.maks)
    if not st.get('dasar_selesai') and not a.jenis:
        for k in DASAR:
            if habis(): break
            jk, no, th = k.split()
            try: ambil_satu(db, jk, int(no), int(th), hasil)
            except Exception as e: print('  ! gagal', k, e)
        else: st['dasar_selesai'] = True
        simpan(STATUS, st)
    tahun_ini = dt.date.today().year
    for jk, celah in JENIS.items():
        if a.jenis and jk != a.jenis.upper(): continue
        for th in range(a.dari or tahun_ini, max(TAHUN_AWAL, MULAI.get(jk, 0)) - 1, -1):
            s = st['jenis'].setdefault(jk, {}).setdefault(str(th), {'n': 0, 'kosong': 0, 'selesai': False})
            if s['selesai']: continue
            print(f'{jk} {th}: mulai dari nomor {s["n"] + 1}', flush=True)
            while not s['selesai'] and not habis():
                no = s['n'] + 1
                try: ada = ambil_satu(db, jk, no, th, hasil)
                except Exception as e:
                    print('  ! gagal', jk, no, th, e); time.sleep(10); ada = True  # jangan menandai habis karena galat jaringan
                s['n'] = no; s['kosong'] = 0 if ada else s['kosong'] + 1
                if s['kosong'] >= celah: s['selesai'] = True; print(f'{jk} {th}: selesai (nomor terakhir ±{no - celah})', flush=True)
                if no % 20 == 0: simpan(STATUS, st)
            simpan(STATUS, st)
            if habis(): break
        if habis(): break
    st['jumlah'] = st.get('jumlah', 0) + len(hasil); st['terakhir_jalan'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes')
    sisa = [f'{j} {t}' for j, ts in st['jenis'].items() for t, v in ts.items() if not v['selesai']]
    semua = all(st['jenis'].get(j, {}).get(str(t), {}).get('selesai') for j in JENIS for t in range(max(TAHUN_AWAL, MULAI.get(j, 0)), tahun_ini + 1))
    st['selesai'] = bool(semua and st.get('dasar_selesai'))
    simpan(STATUS, st)
    print(f'Jalan ini: {len(hasil)} peraturan diambil. Total sejauh ini: {st["jumlah"]}. ' + ('SEMUA SELESAI.' if st['selesai'] else f'Belum selesai ({len(sisa)} jenis-tahun dalam proses).'))

if __name__ == '__main__':
    main()

"""Pengambilan massal peraturan dari sumber resmi (sekali jalan, bertahap, bisa dilanjutkan).

Tahap 1 - pajak.go.id: semua UU, PP, Perpres, PMK, KMK, dan Peraturan Dirjen Pajak lewat API daftar situs DJP.
          Teks pasal diambil dari naskah HTML yang rapi, riwayat (mengubah/mencabut) dari bagian Riwayat.
Tahap 3 - setelah penyisiran (mode pantau): sisa waktu tiap jalan dipakai melengkapi teks pasal yang kosong,
          termasuk OCR Tesseract untuk PDF hasil pindaian (lihat lengkapi.py).
Tahap 2 - JDIH Kemenkeu: daftar dokumen per tahun (sekarang mundur sampai 1983) untuk yang belum ada,
          terutama kepabeanan/bea masuk. PDF diunduh dan dipecah per pasal.
Semua langsung ditandai "setuju" + "otomatis" (tanpa tinjau); terbitkan.py memasukkannya dengan ditinjau=false.
Posisi terakhir disimpan di data/status_massal.json. --menit membatasi lama satu jalan.

  python scripts/tarik_massal.py --menit 300
  python scripts/tarik_massal.py --jenis djp --menit 30     # hanya tahap pajak.go.id
  python scripts/tarik_massal.py --jenis jdih --dari 2024   # hanya tahap JDIH mulai tahun 2024
"""
import argparse, datetime as dt, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import jdih, topik, djp, kode as KODE
from cek_harian import proses, muat, simpan, slug, DB, INBOX

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATUS = os.path.join(ROOT, 'data', 'status_massal.json')
TAHUN_AWAL = 1983
# judul yang memuat kata "pajak" tapi bukan peraturan yang perlu dibaca (mis. KMK kurs mingguan)
TOLAK = r'dana bagi hasil|organisasi dan tata kerja|alokasi (sementara|definitif)'
TEGAS = r'pajak penghasilan|pajak pertambahan nilai|pajak penjualan atas barang mewah|\bpph\b|\bppn\b|ppnbm|bea masuk|bea keluar|\bcukai\b|kepabeanan|bea meterai|pajak bumi|ditanggung pemerintah|\bdtp\b'
ABAIKAN = r'nilai kurs|kurs sebagai dasar|pengangkatan|pemberhentian|penunjukan pejabat|organisasi dan tata kerja|tunjangan|anggaran'

def perlu(meta):
    teks = ' '.join(filter(None, [meta.get('judul'), meta.get('Subyek'), meta.get('Bidang')]))
    # "Penerimaan Negara Bukan Pajak" memuat kata "Pajak": dibuang dulu, supaya aturan PNBP murni tidak dianggap relevan
    # (aturan yang mengatur perpajakan DAN PNBP, mis. PP 18/2025, tetap lolos karena kata pajaknya yang lain)
    tk = re.sub(r'(?i)penerimaan\s+negara\s+bukan\s+pajak|\bpnbp\b|bukan\s+pajak', ' ', teks)
    if not topik.relevan(tk): return False
    # kata 'abaikan' (anggaran, tunjangan, ...) hanya menolak bila tidak ada istilah pajak yang tegas:
    # aturan DTP selalu memuat "Tahun Anggaran", mis. PMK 59/2026 (PPh DTP bunga SBN valas) dan PMK 72/2025
    if re.search(TOLAK, teks.lower()): return False   # selalu bukan aturan pajak, walau menyebut cukai/pajak
    if re.search(TEGAS, tk.lower()): return True
    return not re.search(ABAIKAN, teks.lower())

def cari_db(db, kode, nomor, tahun):
    j = {x['id']: x['kode'] for x in db['jenis_peraturan']}
    for p in db['peraturan']:
        if j.get(p['jenis_id']) == kode and str(p.get('nomor')) == str(nomor) and p.get('tahun') == tahun: return p

def sudah_lengkap(db, kode, nomor, tahun):
    """Sudah ada dan bukan sekadar rujukan kosong (peraturan yang tercatat karena disebut di relasi)."""
    p = cari_db(db, kode, nomor, tahun)
    return bool(p and (p.get('diperbarui') or p.get('ditinjau', True) and p.get('judul')))

def lewati_djp(db, k):
    """Teks dari pajak.go.id lebih rapi: hanya dilewati bila sudah dari pajak.go.id atau sudah ditinjau manual."""
    p = cari_db(db, k[0], k[1], k[2])
    if not p: return False
    if p.get('ditinjau') is True: return True
    # dari pajak.go.id dan sudah dibaca dengan pembaca terbaru (atau sudah punya teks pasal)
    return bool(p.get('sumber_id') == 3 and p.get('diperbarui') and (p.get('n_pasal') or p.get('pembaca', 1) >= djp.PEMBACA))

def dari_pdf(m):
    import subprocess, tempfile
    from pecah_pasal import pecah
    import naskah_meta
    try:
        r = djp.ambil(m['pdf']); r.raise_for_status()
        if not r.content.startswith(b'%PDF'): return []
        with tempfile.TemporaryDirectory() as td:
            pdf = os.path.join(td, 'n.pdf'); open(pdf, 'wb').write(r.content)
            txt = subprocess.run(['pdftotext', '-layout', pdf, '-'], capture_output=True, text=True).stdout
            try:
                nm = naskah_meta.baca(pdf)
                for k in ('tgl_ditetapkan', 'tgl_diundangkan', 'tgl_berlaku', 'ket_berlaku'):
                    if nm.get(k) and not m.get(k): m[k] = nm[k]
            except Exception: pass
        if len(txt.strip()) < 200: return []
        try: ps = pecah(txt)
        except SystemExit: return []
        m['dari_pdf'] = True
        return [{'bab': x.get('bab'), 'nomor_pasal': x['nomor_pasal'], 'urutan': x['urutan'], 'isi': x['isi']} for x in ps]
    except Exception as e:
        print('  ! PDF gagal', m.get('kode'), e); return []

def simpan_djp(db, m, hasil):
    s = re.sub(r'[^a-z0-9]+', '-', f"{m['jenis_kode']}-{m['nomor']}-{m['tahun']}".lower()).strip('-')
    folder = os.path.join(INBOX, s); os.makedirs(folder, exist_ok=True)
    pasal = m.pop('_pasal', [])
    if not pasal and m.get('pdf'):
        pasal = dari_pdf(m)  # halaman tanpa naskah HTML: baca PDF naskah asli
        if pasal and not m.get('berlaku_rinci'): m['berlaku_rinci'] = djp.berlaku_rinci(pasal)
    m['topik'] = topik.usul(m.get('judul') or ''); m['status'] = 'setuju'; m['otomatis'] = True
    m['diambil'] = dt.date.today().isoformat(); m['pasal_terbaca'] = len(pasal)
    if pasal: simpan(os.path.join(folder, 'pasal.json'), [dict(x, peraturan_id=None) for x in pasal])
    simpan(os.path.join(folder, 'meta.json'), m)
    hasil.append(m['kode']); print('  +', m['kode'], f'({len(pasal)} pasal) —', (m.get('judul') or '')[:80], flush=True)

def proses_item_djp(db, it, hasil):
    if re.search(r'nilai kurs|kurs sebagai dasar', (it.get('description') or '').lower()): return
    k = KODE.normalisasi(it.get('title', '')) or KODE.normalisasi(it.get('slug', '').replace('-', ' '))
    if k and (lewati_djp(db, k) or os.path.exists(os.path.join(INBOX, re.sub(r'[^a-z0-9]+', '-', f'{k[0]}-{k[1]}-{k[2]}'.lower()).strip('-'), 'meta.json'))): return
    try:
        m = djp.baca(it['href'])
        if m and not m.get('gagal'): simpan_djp(db, m, hasil)
        elif m: print('  !', m['gagal'])
    except Exception as e: print('  ! gagal', it.get('href'), e)

MAKS_HAL_PANTAU = 400  # seluruh daftar JDIH tahun berjalan dibaca tiap jalan (2026: 22 halaman @10 dokumen, ±1 menit)

def dikenal(db, slug_, teks):
    """Dokumen JDIH ini sudah ada di database (lengkap), sudah antre di inbox, atau memang tidak relevan."""
    if not perlu({'judul': teks}): return True
    k = KODE.normalisasi(teks) or KODE.normalisasi(slug_.replace('-', ' '))
    if not k: return False
    return bool(sudah_lengkap(db, k[0], k[1], k[2]) or os.path.exists(os.path.join(INBOX, slug(k[0], k[1], k[2]), 'meta.json')))

def pantau_jdih(db, habis, hasil, tahun=None, maks=MAKS_HAL_PANTAU):
    """Baca daftar JDIH tahun tertentu sebanyak `maks` halaman. Tidak berhenti di halaman yang 'sudah dikenal':
    urutan daftar JDIH tidak mengikuti waktu unggah, peraturan bertanggal lama yang baru diunggah bisa muncul jauh
    di bawah (mis. PMK 60/2026 dan KMK harga ekspor bea keluar 2026 yang terlewat oleh pantauan 2 halaman)."""
    th = tahun or dt.date.today().year
    n = 0
    for hal in range(1, maks + 1):
        if habis(): break
        try: kartu, berikut = jdih.daftar_tahun(th, hal)
        except Exception as e: print('  ! JDIH gagal', th, hal, e); break
        if not kartu: break
        n += sum(1 for s_, t_ in kartu if not dikenal(db, s_, t_))
        for slug_, teks in kartu: proses_jdih(db, slug_, teks, hasil)
        if not berikut: break
    print(f'  JDIH {th}: {hal} halaman dibaca, {n} dokumen relevan belum ada', flush=True)

def pantau(db, st, habis, hasil, halaman=MAKS_HAL_PANTAU):
    """Mode pantau: seluruh daftar JDIH Kemenkeu tahun berjalan (dan tahun lalu pada Januari-Februari, untuk
    peraturan bertanggal akhir tahun yang baru diunggah).
    Daftar API pajak.go.id tidak dipakai lagi secara bawaan: robots.txt pajak.go.id melarang akses otomatis ke
    /api/, dan sejak 27-12-2026 server GitHub tidak dilayani. Set DJP_API=1 untuk memakainya lagi."""
    print('Mode pantau: memeriksa peraturan terbaru', flush=True)
    if os.environ.get('DJP_API') == '1':
        import lengkapi as LK
        for tipe in (djp.TIPE if LK.djp_hidup() else []):
            if habis(): return
            try: items, _ = djp.daftar(tipe)
            except Exception as e: print('  ! daftar gagal', tipe, e); continue
            for it in items: proses_item_djp(db, it, hasil)
    hari = dt.date.today()
    pantau_jdih(db, habis, hasil, hari.year, halaman)
    if hari.month <= 2 and not habis(): pantau_jdih(db, habis, hasil, hari.year - 1, halaman)

def tarik_djp(db, st, habis, hasil):
    """Tahap 1: semua peraturan di pajak.go.id (UU, PP, Perpres, PMK, KMK, PER Dirjen Pajak), terbaru dulu."""
    if os.environ.get('DJP_API') != '1':
        print('pajak.go.id (API) dilewati: set DJP_API=1 untuk memakainya', flush=True); return
    if st.get('djp_pembaca', 1) < djp.PEMBACA:
        # pembaca naskah diperbarui: sisir ulang daftar pajak.go.id; yang sudah lengkap tetap dilewati
        st['djp'] = {}; st['djp_pembaca'] = djp.PEMBACA; st['selesai'] = False
        print(f'Pembaca pajak.go.id versi {djp.PEMBACA}: daftar disisir ulang', flush=True)
    for tipe in djp.TIPE:
        s = st.setdefault('djp', {}).setdefault(tipe, {'cursor': None, 'selesai': False, 'dibaca': 0})
        if s['selesai']: continue
        print(f'pajak.go.id {tipe}: lanjut', flush=True)
        while not s['selesai'] and not habis():
            try: items, nxt = djp.daftar(tipe, s['cursor'])
            except Exception as e: print('  ! daftar gagal', tipe, e); time.sleep(30); return
            putus = False
            for it in items:
                if habis(): putus = True; break
                proses_item_djp(db, it, hasil)
                s['dibaca'] += 1
            if putus: break  # halaman ini diulang pada jalan berikutnya; yang sudah masuk inbox dilewati
            s['cursor'] = nxt
            if not nxt: s['selesai'] = True; print(f'pajak.go.id {tipe}: selesai ({s["dibaca"]} dibaca)', flush=True)
            simpan(STATUS, st)
        simpan(STATUS, st)
        if habis(): return

SELANG_SIMPAN = 30 * 60   # detik antara dua simpanan bertahap

def simpan_bertahap(db):
    """Di tengah jalan yang panjang (sampai 5,5 jam): gabungkan hasil ke database (terbitkan.py), simpan ke repositori,
    lalu minta situs diperbarui (workflow tayang.yml). Hasil tidak hilang bila jalan dihentikan, dan aplikasi tidak
    perlu menunggu jalan selesai. Hanya di GitHub Actions (SIMPAN_BERTAHAP=1)."""
    import subprocess
    def git(*a, cek=True): return subprocess.run(['git', *a], cwd=ROOT, check=cek, capture_output=True, text=True)
    try:
        print('— simpan bertahap —', flush=True)
        subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'terbitkan.py')], cwd=ROOT, check=True)
        git('add', 'data', 'inbox', 'arsip')
        if git('diff', '--cached', '--quiet', cek=False).returncode == 0: return print('  tidak ada perubahan', flush=True)
        git('commit', '-q', '-m', f'Tarik massal JDIH (bertahap) {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M}')
        for i in range(5):
            if git('pull', '--rebase', '--autostash', '-X', 'theirs', '-q', 'origin', 'main', cek=False).returncode == 0 and \
               git('push', '-q', 'origin', 'HEAD:main', cek=False).returncode == 0: break
            time.sleep(10 * (i + 1))
        else: return print('  ! gagal mendorong, dicoba lagi di simpanan berikutnya', flush=True)
        baru = muat(DB, None)   # database hasil gabungan (id peraturan baru) dipakai untuk sisa jalan
        if baru: db.clear(); db.update(baru)
        if subprocess.run(['gh', 'workflow', 'run', 'tayang.yml', '--ref', 'main'], cwd=ROOT, capture_output=True).returncode == 0:
            print('  disimpan; situs diperbarui lewat tayang.yml', flush=True)
        else: print('  disimpan; situs diperbarui di akhir jalan', flush=True)
    except Exception as e: print('  ! simpan bertahap gagal:', e, flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--menit', type=float, default=300); ap.add_argument('--jenis', default='')
    ap.add_argument('--dari', type=int, default=0); ap.add_argument('--maks', type=int, default=0)
    ap.add_argument('--halaman', type=int, default=MAKS_HAL_PANTAU, help='batas halaman JDIH per tahun pada mode pantau')
    ap.add_argument('--sisir-ulang', default='', help='tahun JDIH yang disisir ulang sekali jalan, mis. 2019-2025 atau 2021,2023')
    a = ap.parse_args()
    batas = time.time() + a.menit * 60
    db = muat(DB, None); st = muat(STATUS, {'jumlah': 0})
    hasil = []
    terakhir = [time.time()]
    def habis():
        if os.environ.get('SIMPAN_BERTAHAP') == '1' and time.time() - terakhir[0] > SELANG_SIMPAN and time.time() < batas - 600:
            simpan_status(); simpan_bertahap(db); terakhir[0] = time.time()
        return time.time() > batas or (a.maks and len(hasil) >= a.maks)
    def simpan_status(): simpan(STATUS, st)
    if st.get('tahap') == 'pantau' and st.get('djp_pembaca', 1) >= djp.PEMBACA and not a.jenis:
        pantau(db, st, habis, hasil, a.halaman)
        # sisir ulang tahun-tahun lalu: menangkap peraturan yang diunggah ke JDIH setelah penyisiran awal selesai
        for bag in filter(None, a.sisir_ulang.split(',')):
            d1, _, d2 = bag.partition('-')
            for th in range(int(d2 or d1), int(d1) - 1, -1):
                if habis(): break
                pantau_jdih(db, habis, hasil, th, 400)
        # sisa waktu: lengkapi teks pasal yang belum ada (pajak.go.id, PDF, atau OCR untuk naskah pindaian)
        import lengkapi
        lengkapi.lengkapi(db, st, habis); simpan(STATUS, st)
        return selesai_jalan(st, hasil)
    if not a.jenis or a.jenis.lower() == 'djp':
        tarik_djp(db, st, habis, hasil); simpan(STATUS, st)
        if a.jenis.lower() == 'djp': return selesai_jalan(st, hasil)
    # Tahap 2: JDIH Kemenkeu per tahun (daftar pencarian, 10 per halaman) untuk yang tidak ada di pajak.go.id,
    # terutama kepabeanan/bea masuk. Yang tidak relevan dengan pajak/kepabeanan dilewati tanpa membuka detailnya.
    tahun_ini = dt.date.today().year
    for th in range(a.dari or tahun_ini, TAHUN_AWAL - 1, -1):
        if a.jenis and a.jenis.lower() != 'jdih': break
        s = st.setdefault('jdih', {}).setdefault(str(th), {'halaman': 1, 'selesai': False})
        if s['selesai']: continue
        print(f'JDIH {th}: halaman {s["halaman"]}', flush=True)
        while not s['selesai'] and not habis():
            try: kartu, berikut = jdih.daftar_tahun(th, s['halaman'])
            except Exception as e: print('  ! daftar gagal', th, e); time.sleep(30); break
            for slug_, teks in kartu:
                if habis(): break
                proses_jdih(db, slug_, teks, hasil)
            if habis(): break
            if berikut: s['halaman'] += 1
            else: s['selesai'] = True; print(f'JDIH {th}: selesai', flush=True)
            simpan(STATUS, st)
        simpan(STATUS, st)
        if habis(): break
    return selesai_jalan(st, hasil)

def proses_jdih(db, slug_, teks, hasil):
    if not perlu({'judul': teks}): return
    k = KODE.normalisasi(teks) or KODE.normalisasi(slug_.replace('-', ' '))
    if k and (sudah_lengkap(db, k[0], k[1], k[2]) or os.path.exists(os.path.join(INBOX, slug(k[0], k[1], k[2]), 'meta.json'))): return
    try:
        meta = jdih.baca_slug(slug_)
        if meta and perlu(meta) and not sudah_lengkap(db, meta['jenis_kode'], meta['nomor'], meta['tahun']):
            proses(meta, db, [], lampiran=False)
            f = os.path.join(INBOX, slug(meta['jenis_kode'], meta['nomor'], meta['tahun']), 'meta.json')
            m = muat(f, None)
            if m:
                m['status'] = 'setuju'; m['otomatis'] = True; m['sumber'] = 'jdih'; simpan(f, m)
                hasil.append(meta['kode']); print('  +', meta['kode'], '—', (meta.get('judul') or '')[:80], flush=True)
    except Exception as e: print('  ! gagal', slug_, e)

def selesai_jalan(st, hasil):
    tahun_ini = dt.date.today().year
    st['jumlah'] = st.get('jumlah', 0) + len(hasil); st['terakhir_jalan'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes')
    djp_ok = all(st.get('djp', {}).get(t, {}).get('selesai') for t in djp.TIPE)
    jdih_ok = all(st.get('jdih', {}).get(str(t), {}).get('selesai') for t in range(TAHUN_AWAL, tahun_ini + 1))
    st['tahap'] = 'pantau' if djp_ok and jdih_ok else 'sisir'
    st['selesai'] = False  # workflow tetap berjalan tiap 6 jam untuk memantau peraturan baru
    sisa = [t for t in djp.TIPE if not st.get('djp', {}).get(t, {}).get('selesai')] + [str(t) for t in range(TAHUN_AWAL, tahun_ini + 1) if not st.get('jdih', {}).get(str(t), {}).get('selesai')]
    simpan(STATUS, st)
    print(f'Jalan ini: {len(hasil)} peraturan diambil. Total sejauh ini: {st["jumlah"]}. ' + ('Penyisiran selesai, mode pantau.' if st.get('tahap') == 'pantau' else f'Belum selesai, masih tersisa: {", ".join(sisa[:12])}{" …" if len(sisa) > 12 else ""}'))

if __name__ == '__main__':
    main()

"""Tarik berita pajak dari sumber resmi lalu ringkas (opsional, dengan AI).

Sumber: siaran pers dan pengumuman di pajak.go.id. Untuk tiap berita baru, skrip membaca judul dan tanggal
terbit (JSON-LD NewsArticle) serta isi beritanya. Isi asli TIDAK disimpan atau diterbitkan; yang disimpan hanya
judul, tanggal, tautan sumber, dan ringkasan dengan kata-kata sendiri.

Ringkasan AI dibuat bila secret ANTHROPIC_API_KEY tersedia. Tanpa kunci, berita tetap tampil dengan judul,
tanggal, kategori (dari kata kunci), dan tautan sumber.

Hasil: data/berita.json (riwayat, maks 300) -> disalin ke dist/berita.json oleh terbitkan.py.
"""
import json, os, re, sys, time, hashlib, datetime as dt
import requests
from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'berita.json')
DB = os.path.join(ROOT, 'data', 'db_dasar.json')
UA = 'database-peraturan-pajak/1.0 (ringkasan berita; hubungi pemilik repo)'
SES = requests.Session(); SES.headers['User-Agent'] = UA
BASE = 'https://www.pajak.go.id'
SUMBER = [('DJP', 'Siaran pers', BASE + '/id/siaran-pers'), ('DJP', 'Pengumuman', BASE + '/id/pengumuman')]
MAKS_BARU = int(os.environ.get('BERITA_MAKS', '20'))      # berita baru yang diproses per jalan
SIMPAN = 300
MODEL = os.environ.get('BERITA_MODEL', 'claude-haiku-5-5')
KUNCI = os.environ.get('ANTHROPIC_API_KEY', '').strip()

KATEGORI = ('kebijakan', 'layanan', 'kegiatan')
KW_KEBIJAKAN = re.compile(r'\b(PMK|PER-?\d|PP\b|UU\b|peraturan|ketentuan|aturan|tarif|insentif|fasilitas|kebijakan|batas waktu|perpanjang|relaksasi|penghapusan sanksi|PPN|PPh|DTP)', re.I)
KW_LAYANAN = re.compile(r'\b(downtime|waktu henti|coretax|layanan|aplikasi|e-?filing|pengumuman|PENG-\d|kode billing|pemeliharaan|gangguan|whatsapp|email|libur)', re.I)


def ambil(url):
    for coba in range(3):
        try:
            r = SES.get(url, timeout=45)
            if r.status_code in (429, 502, 503, 504):
                time.sleep(10 * (coba + 1)); continue
            return r
        except requests.RequestException:
            if coba == 2: raise
            time.sleep(8)
    return r


def daftar(url):
    r = ambil(url)
    if r.status_code != 200: return []
    s = BeautifulSoup(r.text, 'html.parser')
    out = []
    for a in s.select('article.pb-card a.pb-card__link'):
        href = a.get('href') or ''
        if not href.startswith('/'): continue
        out.append((BASE + href, a.get_text(' ', strip=True)))
    return out


def detail(url):
    r = ambil(url)
    if r.status_code != 200: return None
    s = BeautifulSoup(r.text, 'html.parser')
    judul, tgl = None, None
    for sc in s.select('script[type="application/ld+json"]'):
        try: j = json.loads(sc.string or '')
        except Exception: continue
        for x in (j.get('@graph') if isinstance(j, dict) and '@graph' in j else [j]):
            if isinstance(x, dict) and x.get('@type') in ('NewsArticle', 'Article'):
                judul = judul or x.get('headline'); tgl = tgl or (x.get('datePublished') or '')[:10]
    if not judul:
        h = s.select_one('h1'); judul = h.get_text(' ', strip=True) if h else None
    b = s.select_one('.pb-detail__body') or s.select_one('.pb-content')
    isi = re.sub(r'\s+', ' ', b.get_text(' ', strip=True)) if b else ''
    return {'judul': judul, 'tanggal': tgl, 'isi': isi}


def topik_daftar():
    try: db = json.load(open(DB, encoding='utf8'))
    except Exception: return []
    return [(t['id'], t['nama']) for t in db.get('topik', []) if t.get('induk_id')]


def kategori_kw(judul, jenis):
    if KW_LAYANAN.search(judul) or jenis == 'Pengumuman': return 'layanan'
    if KW_KEBIJAKAN.search(judul): return 'kebijakan'
    return 'kegiatan'


UMUM = {'pajak', 'tambahan', 'pemberitahuan', 'barang', 'surat', 'objek', 'tarif', 'cara', 'yang', 'dari', 'atas'}


def topik_kw(judul, topik):
    j = judul.lower(); hasil = []
    for tid, nama in topik:
        kata = [w for w in re.split(r'[^a-z0-9]+', nama.lower()) if len(w) > 3 and w not in UMUM]
        if kata and any(w in j for w in kata): hasil.append(tid)
    return hasil[:2]


def ringkas_ai(judul, isi, topik):
    """Minta ringkasan dengan kata-kata sendiri. Mengembalikan dict atau None."""
    if not KUNCI or not isi: return None
    daftar_topik = '; '.join(f'{tid}={nama}' for tid, nama in topik)
    perintah = (
        'Anda membantu aplikasi database peraturan pajak Indonesia. Baca siaran resmi di bawah, lalu kembalikan HANYA JSON '
        'dengan kunci: "ringkasan" (1-2 kalimat, bahasa Indonesia, dengan kata-kata sendiri, jangan menyalin kalimat asli), '
        '"poin" (3-5 butir singkat: apa yang berubah, siapa yang terdampak, tanggal/angka penting; kosongkan bila tidak ada), '
        '"kategori" (salah satu: kebijakan, layanan, kegiatan), '
        '"topik" (maks 2 id topik yang relevan dari daftar), '
        '"peraturan" (nomor peraturan yang disebut, format seperti "PMK 15/2025" atau "PER-11/PJ/2025"; kosong bila tidak ada). '
        'Jangan menambah fakta yang tidak ada di teks.\n\n'
        f'Daftar topik: {daftar_topik}\n\nJudul: {judul}\n\nIsi:\n{isi[:9000]}'
    )
    try:
        r = requests.post('https://api.anthropic.com/v1/messages', timeout=90, headers={
            'x-api-key': KUNCI, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'},
            json={'model': MODEL, 'max_tokens': 700, 'messages': [{'role': 'user', 'content': perintah}]})
        if r.status_code != 200:
            print('  ringkasan gagal:', r.status_code, r.text[:200]); return None
        teks = ''.join(c.get('text', '') for c in r.json().get('content', []))
        m = re.search(r'\{[\s\S]*\}', teks)
        if not m: return None
        j = json.loads(m.group(0))
        ids = {tid for tid, _ in topik}
        return {
            'ringkasan': str(j.get('ringkasan') or '').strip()[:400] or None,
            'poin': [str(x).strip()[:200] for x in (j.get('poin') or []) if str(x).strip()][:5],
            'kategori': j.get('kategori') if j.get('kategori') in KATEGORI else None,
            'topik': [int(x) for x in (j.get('topik') or []) if str(x).isdigit() and int(x) in ids][:2],
            'peraturan': [str(x).strip()[:40] for x in (j.get('peraturan') or []) if str(x).strip()][:4],
        }
    except Exception as e:
        print('  ringkasan gagal:', e); return None


def main():
    lama = []
    if os.path.exists(OUT):
        try: lama = json.load(open(OUT, encoding='utf8')).get('berita', [])
        except Exception: lama = []
    ada = {b['url']: b for b in lama}
    topik = topik_daftar()
    baru = 0
    for instansi, jenis, url in SUMBER:
        try: items = daftar(url)
        except Exception as e:
            print('Gagal membaca', url, e); continue
        print(f'{jenis}: {len(items)} di halaman daftar')
        for u, judul in items:
            b = ada.get(u)
            perlu_ai = b is not None and KUNCI and not b.get('ringkasan') and baru < MAKS_BARU
            if b is not None and not perlu_ai: continue
            if baru >= MAKS_BARU: break
            try: d = detail(u)
            except Exception as e:
                print('  gagal', u, e); continue
            if not d: continue
            judul = d['judul'] or judul
            ai = ringkas_ai(judul, d['isi'], topik)
            item = b or {'id': hashlib.sha1(u.encode()).hexdigest()[:12], 'url': u, 'instansi': instansi, 'jenis': jenis}
            item.update({'judul': judul, 'tanggal': d['tanggal'] or item.get('tanggal') or dt.date.today().isoformat(),
                         'diambil': item.get('diambil') or dt.date.today().isoformat()})
            item['kategori'] = (ai or {}).get('kategori') or item.get('kategori') or kategori_kw(judul, jenis)
            item['topik'] = (ai or {}).get('topik') or item.get('topik') or topik_kw(judul, topik)
            if ai:
                item.update({'ringkasan': ai['ringkasan'], 'poin': ai['poin'], 'peraturan': ai['peraturan'], 'ai': True})
            ada[u] = item; baru += 1
            print('  +', item['tanggal'], judul[:80], '(ringkasan AI)' if ai else '')
    semua = sorted(ada.values(), key=lambda b: (b.get('tanggal') or '', b.get('diambil') or ''), reverse=True)[:SIMPAN]
    for b in semua: b.pop('isi', None)   # bersihkan teks isi dari versi sebelumnya, bila ada
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({'diperbarui': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'berita': semua},
              open(OUT, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print(f'Berita baru/diperbarui: {baru}; total {len(semua)}' + ('' if KUNCI else ' (tanpa ringkasan AI: ANTHROPIC_API_KEY belum diatur)'))


if __name__ == '__main__':
    # Tab Berita sudah diganti Sanksi: penarikan berita (dan ringkasan AI yang memakai kredit API) dimatikan.
    # Nyalakan lagi dengan variabel lingkungan BERITA_AKTIF=1 bila nanti dipakai aplikasi berita terpisah.
    try:
        if os.environ.get('BERITA_AKTIF') == '1': main()
        else: print('berita: dilewati (BERITA_AKTIF bukan 1), hanya kurs yang diperbarui')
    finally:
        # kurs pajak mingguan ikut diperbarui setiap kali berita ditarik (tiap 3 jam)
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import kurs; kurs.main()
        except Exception as e: print('kurs gagal:', e)

#!/usr/bin/env python3
"""Kurs pajak mingguan (KMK nilai kurs sebagai dasar pelunasan PPN, PPnBM, PPh, Bea Masuk, Bea Keluar).

Sumber utama: halaman resmi BKF Kemenkeu https://fiskal.kemenkeu.go.id/informasi-publik/kurs-pajak
Cadangan: KMK kurs terbaru yang sudah ada di data/db_dasar.json + data/pasal/<id>.json.
Hasil: data/kurs.json -> disalin ke dist/kurs.json oleh terbitkan.py. Dijalankan dari berita.py (tiap 3 jam).
"""
import json, os, re, sys, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'kurs.json')
URL = 'https://fiskal.kemenkeu.go.id/informasi-publik/kurs-pajak'
BULAN = {b: i + 1 for i, b in enumerate('januari februari maret april mei juni juli agustus september oktober november desember'.split())}


def angka(s):
    s = (s or '').strip().replace(' ', '')
    m = re.search(r'[-+]?[\d.]+(,\d+)?', s)
    if not m: return None
    return float(m.group(0).replace('.', '').replace(',', '.'))


def tgl(s):
    m = re.search(r'(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})', s or '')
    if not m or m.group(2).lower() not in BULAN: return None
    return dt.date(int(m.group(3)), BULAN[m.group(2).lower()], int(m.group(1))).isoformat()


def dari_fiskal():
    import requests
    from bs4 import BeautifulSoup
    r = requests.get(URL, timeout=40, headers={'User-Agent': 'database-peraturan-pajak/1.0 (kurs pajak)'})
    r.raise_for_status()
    sp = BeautifulSoup(r.text, 'html.parser')
    teks = ' '.join(sp.get_text(' ').split())
    m = re.search(r'Tanggal berlaku\s*:?\s*(\d{1,2}\s+\w+\s+\d{4})\s*[-–s/d]+\s*(\d{1,2}\s+\w+\s+\d{4})', teks)
    k = re.search(r'KMK\s+Nomor\s*:?\s*([\w./-]+)', teks)
    rows = []
    for tr in sp.find_all('tr'):
        td = tr.find_all('td')
        if len(td) < 3: continue
        nm = ' '.join(td[1].get_text(' ').split())
        kd = re.search(r'\(([A-Z]{3})\)', nm) or re.search(r'\b([A-Z]{3})\b', nm)
        nil = angka(td[2].get_text(' '))
        if not kd or nil is None: continue
        ub = angka(td[3].get_text(' ')) if len(td) > 3 else None
        if ub is not None and ub > 0 and len(td) > 3:   # tanda turun kadang hanya berupa gambar panah
            ik = ' '.join((i.get('src', '') + ' ' + i.get('alt', '') + ' ' + ' '.join(i.get('class') or [])) for i in td[3].find_all('img')).lower()
            if re.search(r'down|turun|bawah', ik) and '-' not in td[3].get_text(): ub = -ub
        nama = re.sub(r'\s*\([A-Z]{3}\).*$', '', nm).strip()
        rows.append({'kode': kd.group(1), 'nama': nama, 'nilai': nil, 'ubah': ub, 'per': 100 if kd.group(1) == 'JPY' else 1})
    if not rows or not m: raise ValueError('tabel kurs tidak terbaca')
    return {'kmk': k.group(1) if k else None, 'mulai': tgl(m.group(1)), 'akhir': tgl(m.group(2)), 'sumber': URL, 'kurs': rows}


def baris_kmk(t):
    """Dua gaya penulisan KMK: "Rp. 18.263,00 untuk dolar Amerika Serikat (USD) 1,-" dan "Rp 18.155,00 1,- dolar Amerika Serikat (USD)"."""
    rows, ada = [], set()
    for m in re.finditer(r'Rp\.?\s*([\d.]+,\d+)\s+untuk\s+([^()]+?)\s*\(([A-Z]{3})\)\s*([\d.]+)', t):
        rows.append({'kode': m.group(3), 'nama': m.group(2).strip(), 'nilai': angka(m.group(1)), 'ubah': None, 'per': int(m.group(4).replace('.', ''))})
    if not rows:
        for m in re.finditer(r'Rp\.?\s*([\d.]+,\d+)\s+([\d.]+),-\s+([^()]+?)\s*\(([A-Z]{3})\)', t):
            rows.append({'kode': m.group(4), 'nama': m.group(3).strip(), 'nilai': angka(m.group(1)), 'ubah': None, 'per': int(m.group(2).replace('.', ''))})
    return [r for r in rows if not (r['kode'] in ada or ada.add(r['kode']))]


def dari_db():
    db = json.load(open(os.path.join(ROOT, 'data', 'db_dasar.json'), encoding='utf8'))
    ks = [p for p in db['peraturan'] if re.search(r'nilai kurs', p['judul'], re.I)]
    ks.sort(key=lambda p: p.get('tgl_berlaku') or p.get('tgl_ditetapkan') or '', reverse=True)
    hasil = []
    for p in ks:
        f = os.path.join(ROOT, 'data', 'pasal', f"{p['id']}.json")
        if not os.path.exists(f): continue
        t = ' '.join(x['isi'] for x in json.load(open(f, encoding='utf8')))
        per = re.search(r'(\d{1,2}\s+\w+\s+\d{4})\s+sampai dengan\s+(\d{1,2}\s+\w+\s+\d{4})', t)
        rows = []
        rows = baris_kmk(t)
        if rows and per:
            hasil.append({'kmk': p['nomor_lengkap'], 'mulai': tgl(per.group(1)), 'akhir': tgl(per.group(2)),
                    'sumber': p.get('url_sumber'), 'peraturan_id': p['id'], 'kurs': rows})
            if len(hasil) == 2: break
    if not hasil: return None
    if len(hasil) == 2:
        pv = {r['kode']: r['nilai'] for r in hasil[1]['kurs']}
        for r in hasil[0]['kurs']:
            if r['kode'] in pv: r['ubah'] = round(r['nilai'] - pv[r['kode']], 2)
    return hasil[0]


def riwayat_db():
    db = json.load(open(os.path.join(ROOT, 'data', 'db_dasar.json'), encoding='utf8'))
    out = []
    for p in db['peraturan']:
        if not re.search(r'nilai kurs', p['judul'], re.I): continue
        f = os.path.join(ROOT, 'data', 'pasal', f"{p['id']}.json")
        if not os.path.exists(f): continue
        t = ' '.join(x['isi'] for x in json.load(open(f, encoding='utf8')))
        per = re.search(r'(\d{1,2}\s+\w+\s+\d{4})\s+sampai dengan\s+(\d{1,2}\s+\w+\s+\d{4})', t)
        rows = baris_kmk(t)
        u = next((r['nilai'] for r in rows if r['kode'] == 'USD'), None)
        if per and u and tgl(per.group(1)): out.append({'mulai': tgl(per.group(1)), 'akhir': tgl(per.group(2)), 'kmk': p['nomor_lengkap'], 'usd': u,
                                                     'k': {r['kode']: r['nilai'] for r in rows}})
    return out


def main():
    lama = {}
    if os.path.exists(OUT):
        try: lama = json.load(open(OUT, encoding='utf8'))
        except Exception: lama = {}
    baru = None
    try: baru = dari_fiskal(); print('kurs: dari fiskal.kemenkeu.go.id', baru['kmk'], baru['mulai'], baru['akhir'])
    except Exception as e: print('kurs: fiskal gagal:', e)
    if not baru:
        d = dari_db()
        if d and (not lama.get('mulai') or d['mulai'] > lama['mulai']): baru = d; print('kurs: dari KMK di database', d['kmk'])
    if not baru:
        print('kurs: tidak ada data baru'); return
    if lama.get('mulai') and baru['mulai'] < lama['mulai']:
        print('kurs: data sumber lebih lama dari yang tersimpan, dilewati'); return
    # bila sumber resmi tidak mencantumkan perubahan, hitung dari periode sebelumnya
    if lama.get('kurs') and lama.get('mulai') and lama['mulai'] < baru['mulai']:
        pv = {r['kode']: r['nilai'] for r in lama['kurs']}
        for r in baru['kurs']:
            if r['ubah'] is None and r['kode'] in pv: r['ubah'] = round(r['nilai'] - pv[r['kode']], 2)
    elif lama.get('mulai') == baru['mulai'] and lama.get('kurs'):
        pv = {r['kode']: r.get('ubah') for r in lama['kurs']}
        for r in baru['kurs']:
            if r['ubah'] is None: r['ubah'] = pv.get(r['kode'])
    riw = lama.get('riwayat', [])
    # riwayat menyimpan semua mata uang ('k'); minggu lama yang belum punya dilengkapi dari KMK di database
    try:
        rdb = {x['mulai']: x for x in riwayat_db()}
        if len(riw) < 8: riw = list(rdb.values()) + riw
        for x in riw:
            if not x.get('k') and x.get('mulai') in rdb: x['k'] = rdb[x['mulai']]['k']
    except Exception as e: print('kurs: riwayat db gagal:', e)
    riw = list({x['mulai']: x for x in riw if x.get('mulai') and x['mulai'] != baru['mulai']}.values())
    usd = next((r['nilai'] for r in baru['kurs'] if r['kode'] == 'USD'), None)
    riw = sorted(riw + [{'mulai': baru['mulai'], 'akhir': baru['akhir'], 'kmk': baru['kmk'], 'usd': usd,
                         'k': {r['kode']: r['nilai'] for r in baru['kurs']}}], key=lambda x: x['mulai'])[-26:]
    baru['riwayat'] = riw
    baru['diambil'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    if {k: v for k, v in baru.items() if k != 'diambil'} == {k: v for k, v in lama.items() if k != 'diambil'}:
        print('kurs: tidak berubah'); return
    json.dump(baru, open(OUT, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print('kurs: disimpan', len(baru['kurs']), 'mata uang')


if __name__ == '__main__':
    main()

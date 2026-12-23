#!/usr/bin/env python3
"""Tarif bunga sanksi administratif & imbalan bunga per bulan (UU KUP pasca-HPP), dari KMK bulanan di database.

Sumber: KMK "Tarif Bunga sebagai Dasar Penghitungan Sanksi Administratif berupa Bunga dan Pemberian Imbalan Bunga"
yang sudah ada di data/db_dasar.json + data/pasal/<id>.json (ditarik dari pajak.go.id / JDIH oleh workflow lain).
Hasil: data/sanksi.json -> disalin ke dist/sanksi.json oleh terbitkan.py (dipanggil dari sana, tanpa jaringan).
"""
import json, os, re, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'sanksi.json')
BULAN = {b: i + 1 for i, b in enumerate('januari februari maret april mei juni juli agustus september oktober november desember'.split())}
# kelompok pasal sebagaimana tercantum dalam KMK (urutan baris tabel)
KUNCI = [('p19', r'Pasal 19 ayat \(1\)'), ('p8_2', r'Pasal 8 ayat \(2\)'), ('p8_5', r'Pasal 8 ayat \(5\)'),
         ('p13_2', r'Pasal 13 ayat \(2\)'), ('p13_3b', r'Pasal 13 ayat \(3b\)'), ('imbalan', r'Pasal 11 ayat \(3\)')]


def tgl(s):
    m = re.search(r'(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})', s or '')
    if not m or m.group(2).lower() not in BULAN: return None
    return dt.date(int(m.group(3)), BULAN[m.group(2).lower()], int(m.group(1)))


def urai(t):
    t = ' '.join(t.split())
    per = re.search(r'(?:sejak|mulai)\s+tanggal\s+(\d{1,2}\s+\w+\s+\d{4})\s+sampai dengan(?:\s+tanggal)?\s+(\d{1,2}\s+[A-Za-z]+(?:\s+\d{4})?)', t, re.I)
    if not per: return None
    tarif = {}
    for k, pola in KUNCI:
        m = re.search(pola + r'[^%]{0,160}?(\d+,\d+)\s*%', t)
        if m: tarif[k] = float(m.group(1).replace(',', '.'))
    if 'p19' not in tarif or 'p8_2' not in tarif: return None
    a = tgl(per.group(1))
    b = tgl(per.group(2)) or (a and tgl(per.group(2) + ' ' + str(a.year)))
    return a, b, tarif


def bangun():
    db = json.load(open(os.path.join(ROOT, 'data', 'db_dasar.json'), encoding='utf8'))
    hasil = {}
    for p in db['peraturan']:
        if not re.search(r'tarif bunga', p['judul'], re.I): continue
        f = os.path.join(ROOT, 'data', 'pasal', f"{p['id']}.json")
        if not os.path.exists(f): continue
        r = urai(' '.join(x['isi'] for x in json.load(open(f, encoding='utf8'))))
        if not r or not r[0]: continue
        a, b, tarif = r
        kunci = a.strftime('%Y-%m')
        lama = hasil.get(kunci)
        if lama and (lama.get('ditetapkan') or '') > (p.get('tgl_ditetapkan') or ''): continue
        hasil[kunci] = {'bulan': kunci, 'mulai': a.isoformat(), 'akhir': b.isoformat(), 'kmk': p['nomor_lengkap'],
                        'peraturan_id': p['id'], 'ditetapkan': p.get('tgl_ditetapkan'), 'tarif': tarif}
    # bulan yang tabel tarifnya tidak ada di teks pasal: isi dari data/sanksi_tambahan.json (disalin dari pajak.go.id)
    f = os.path.join(ROOT, 'data', 'sanksi_tambahan.json')
    if os.path.exists(f):
        for x in json.load(open(f, encoding='utf8')).get('bulan', []):
            if x.get('bulan') and x['bulan'] not in hasil:
                hasil[x['bulan']] = {k: x[k] for k in ('bulan', 'mulai', 'akhir', 'kmk', 'peraturan_id', 'ditetapkan', 'tarif') if k in x}
    return [hasil[k] for k in sorted(hasil)]


def main():
    data = bangun()
    if not data:
        print('sanksi: tidak ada KMK tarif bunga yang terbaca'); return 0
    baru = {'sumber': 'KMK tarif bunga sanksi administratif (Kemenkeu)', 'bulan': data}
    lama = {}
    if os.path.exists(OUT):
        try: lama = json.load(open(OUT, encoding='utf8'))
        except Exception: pass
    if lama.get('bulan') == data:
        return len(data)
    baru['disusun'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    json.dump(baru, open(OUT, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print(f'sanksi: {len(data)} bulan, terbaru {data[-1]["bulan"]} ({data[-1]["kmk"]})')
    return len(data)


if __name__ == '__main__':
    main()

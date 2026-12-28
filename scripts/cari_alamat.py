"""Cari alamat halaman pajak.go.id untuk peraturan di database yang belum punya naskah.

Penyisiran lama (tarik_massal.py) melewati nomor yang sudah ada di database, jadi alamat pajak.go.id untuk
peraturan yang datang dari sumber lain (mis. hanya disebut sebagai yang dicabut) tidak pernah tercatat.
Skrip ini menyisir seluruh daftar pajak.go.id per jenis dan mencatat alamatnya di data/alamat_djp.json
({nomor_lengkap: href}); lengkapi.py memakainya bila url_sumber belum berupa halaman pajak.go.id.
"""
import json, os, re, sys, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import djp, kode as KD

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, 'data', 'db_dasar.json'); PASAL = os.path.join(ROOT, 'data', 'pasal')
OUT = os.path.join(ROOT, 'data', 'alamat_djp.json')

def kunci(s):
    k = KD.normalisasi(s or '')
    return (k[0], str(k[1]).split('/')[0].lower().lstrip('0'), k[2]) if k else None

def main():
    if os.environ.get('DJP_API') != '1':
        sys.exit('Memakai API pajak.go.id (dilarang robots.txt untuk akses otomatis). Jalankan dengan DJP_API=1 bila memang perlu.')
    ap = argparse.ArgumentParser(); ap.add_argument('--tipe', default=','.join(djp.TIPE)); ap.add_argument('--menit', type=float, default=150)
    a = ap.parse_args(); batas = time.time() + a.menit * 60
    db = json.load(open(DB, encoding='utf8'))
    perlu = {}
    for p in db['peraturan']:
        if os.path.exists(os.path.join(PASAL, f"{p['id']}.json")): continue
        k = kunci(p.get('nomor_lengkap'))
        if k: perlu.setdefault(k, []).append(p['nomor_lengkap'])
    print(f'{len(perlu)} nomor tanpa naskah dicari di pajak.go.id', flush=True)
    out = json.load(open(OUT, encoding='utf8')) if os.path.exists(OUT) else {}
    for tipe in [t for t in a.tipe.split(',') if t]:
        cur, n, cocok = None, 0, 0
        while time.time() < batas:
            try: items, cur = djp.daftar(tipe, cur, 50)
            except Exception as e: print('  ! daftar gagal', tipe, e); break
            for it in items:
                n += 1
                k = kunci(it.get('title', '')) or kunci((it.get('slug') or '').replace('-', ' '))
                for nl in perlu.get(k, []):
                    if nl not in out: cocok += 1
                    out[nl] = it.get('href')
            if not cur: break
        print(f'{tipe}: {n} dibaca, {cocok} alamat baru', flush=True)
        json.dump(out, open(OUT, 'w', encoding='utf8'), ensure_ascii=False, indent=1, sort_keys=True)
    print(f'Total alamat tercatat: {len(out)}')

if __name__ == '__main__':
    main()

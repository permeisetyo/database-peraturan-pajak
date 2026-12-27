"""Cek status peraturan lama yang tampil 'Berlaku' ke sumber resmi (pajak.go.id dan JDIH Kemenkeu).

Daftar id di data/cek_status_daftar.json ('ids'); hasil per id ditulis ke 'hasil' (status di sumber dan
peraturan pencabut yang disebut sumber). Bisa dijalankan berulang: id yang sudah punya hasil dilewati.
Hasil ini ditinjau dulu sebelum dimasukkan ke data/relasi_tambahan.json.
"""
import json, os, re, sys, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import djp, jdih, kode as KD
from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = os.path.join(ROOT, 'data', 'cek_status_daftar.json')

def slug_jdih(p, jk):
    s = []
    u = p.get('url_sumber') or ''
    m = re.search(r'/peraturan/[A-Za-z0-9]+-(.+)$', u)
    if m and 'pajak.go.id' in u: s.append(m.group(1))
    if 'jdih.kemenkeu.go.id/dok/' in u: s.append(u.rstrip('/').split('/dok/')[-1])
    nl = p.get('nomor_lengkap') or ''
    m = re.match(r'(\d+[a-z]?)/(KMK|PMK|KM)\.?([0-9A-Z.]*)/(\d{4})', nl)
    if m: s.append(f"{m.group(1)}-{m.group(2).lower()}-{m.group(3).lower().replace('.', '-')}-{m.group(4)}".replace('--', '-'))
    m = re.match(r'(PP|PERPRES|KEPPRES|PMK) (\d+) Tahun (\d{4})', nl)
    if m: s.append(f"{m.group(1).lower()}-{m.group(2)}-tahun-{m.group(3)}")
    v = []
    for x in s:
        v.append(x)
        v.append(re.sub(r'-0+(\d)', r'-\1', x))          # 10-kmk-01-2006 -> 10-kmk-1-2006
        v.append(re.sub(r'^0+(\d)', r'\1', x))            # 04-pmk-010-2005 -> 4-pmk-010-2005
    return list(dict.fromkeys(x for x in v if x))[:4]

DICABUT = re.compile(r'(?i)dicabut (?:dengan|oleh)\s+(' + jdih.KODE_RE + r')')

def dari_jdih(slug):
    for path in (f'/dok/{slug}/summary', f'/dok/{slug}'):
        try: r = jdih.SES.get(jdih.BASE + path, timeout=25); time.sleep(1)
        except Exception as e:
            print('  ! jdih', path, type(e).__name__, flush=True); continue
        if r.status_code != 200:
            print('  ! jdih', path, r.status_code, flush=True); continue
        import html as H
        raw = H.unescape(r.text.replace('\\u0026', '&').replace('\\"', '"'))
        t = re.sub(r'\s+', ' ', BeautifulSoup(r.text, 'html.parser').get_text(' ') + ' ' + re.sub(r'<[^>]+>', ' ', raw))
        if not re.search(r'(?i)' + re.escape(slug.split('-')[0].lstrip('0') or '0') + r'\s*/?\s*(KMK|PMK|KM)|TAHUN', t):
            print('  ? jdih tanpa isi', path, len(r.text), flush=True); continue
        st = None
        m = re.search(r'\b(Tidak Berlaku|Dicabut|Berlaku|Diubah)\b\s*(?:Fulltext|Abstrak)', t)
        if m: st = m.group(1)
        pc = [KD.normalisasi(m.group(1))[3] for m in DICABUT.finditer(t) if KD.normalisasi(m.group(1))]
        return {'url': jdih.BASE + path, 'status': st, 'dicabut_dengan': list(dict.fromkeys(pc))}
    return None

def dari_djp(url):
    t0 = time.time()
    try: r = djp.SES.get(url, timeout=25)
    except Exception as e:
        print('  ! djp', url, type(e).__name__, f'{time.time()-t0:.0f}s', flush=True); return None
    if r.status_code != 200:
        print('  ! djp', url, r.status_code, flush=True); return None
    soup = BeautifulSoup(r.text, 'html.parser')
    t = re.sub(r'\s+', ' ', soup.get_text(' '))
    m = re.search(r'Status Peraturan\s+(\w+(?: \w+)?)', t)
    pc = []
    for li in soup.select('#s-riwayat li'):
        lab = li.get_text(' ', strip=True)
        if re.search(r'(?i)dicabut', lab) and not re.search(r'(?i)sebagian', lab):
            k = KD.normalisasi(lab)
            if k: pc.append(k[3])
    return {'url': url, 'status': m.group(1) if m else None, 'dicabut_dengan': list(dict.fromkeys(pc))}

def main():
    a = argparse.ArgumentParser(); a.add_argument('--menit', type=float, default=300); a.add_argument('--uji', nargs='*'); a = a.parse_args()
    if a.uji:
        for sl in a.uji: print(sl, dari_jdih(sl)); 
        return
    batas = time.time() + a.menit * 60
    d = json.load(open(F, encoding='utf8'))
    db = json.load(open(os.path.join(ROOT, 'data', 'db_dasar.json'), encoding='utf8'))
    jk = {j['id']: j['kode'] for j in db['jenis_peraturan']}
    P = {p['id']: p for p in db['peraturan']}
    n = 0
    for i in d['ids']:
        if str(i) in d['hasil'] or i not in P: continue
        if time.time() > batas: break
        p = P[i]; h = {}
        u = p.get('url_sumber') or ''
        if 'pajak.go.id/id/peraturan/' in u and os.getenv('PAKAI_DJP'): h['djp'] = dari_djp(u)
        if jk.get(p['jenis_id']) not in ('PER', 'KEP', 'SE'):
            for s in slug_jdih(p, jk):
                x = dari_jdih(s)
                if x: h['jdih'] = x; break
        d['hasil'][str(i)] = h; n += 1
        print(i, p['nomor_lengkap'], json.dumps(h, ensure_ascii=False)[:200], flush=True)
        if n % 25 == 0:
            json.dump(d, open(F, 'w', encoding='utf8'), ensure_ascii=False); print(n, 'dicek', flush=True)
    json.dump(d, open(F, 'w', encoding='utf8'), ensure_ascii=False)
    print(f'Selesai sesi: {n} dicek, total {len(d["hasil"])}/{len(d["ids"])}')

if __name__ == '__main__':
    main()

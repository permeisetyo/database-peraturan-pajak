import sys, re, requests
from bs4 import BeautifulSoup
S = requests.Session(); S.headers['User-Agent'] = 'Mozilla/5.0 (database-peraturan-pajak; cek status)'
for u in sys.argv[1:]:
    try:
        r = S.get(u, timeout=30)
        t = re.sub(r'\s+', ' ', BeautifulSoup(r.text, 'html.parser').get_text(' '))
        i = max(t.find('Status'), 0)
        print('==', u, r.status_code, len(t), '::', t[i:i+400], flush=True)
    except Exception as e:
        print('==', u, 'ERR', type(e).__name__, e, flush=True)

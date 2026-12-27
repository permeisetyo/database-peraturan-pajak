import sys,os,time
sys.path.insert(0,'scripts'); import jdih
os.makedirs('fixture',exist_ok=True)
for s in sys.argv[1:]:
    for path in (f'/dok/{s}/summary', f'/dok/{s}'):
        try: r=jdih.SES.get(jdih.BASE+path,timeout=30); print(s,path,r.status_code,len(r.text),flush=True)
        except Exception as e: print(s,path,'ERR',type(e).__name__); continue
        open('fixture/'+s+('_summary' if path.endswith('summary') else '')+'.html','w').write(r.text); time.sleep(1)

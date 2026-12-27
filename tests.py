"""Runs the browser commands against fake local pages. LinkedIn is never contacted.

Needs Google Chrome and Playwright. Run: python tests.py
"""
import json,csv,http.server,os,subprocess,sys,tempfile,threading,urllib.parse
from concurrent.futures import ThreadPoolExecutor
O=os.path.join(os.path.dirname(os.path.abspath(__file__)),"outreach.py"); SENT={}
def prof(slug):
    name={'ann':'Ann Ames','cob':'Cob Cole','old':'Old Oak','dee':'Dee Dunn','eve':'Eve East','lim':'Lim Lark','cap':'Cap Case','non':'Non Nash'}[slug]
    comp='Elsewhere' if slug=='old' else 'Acme'; edu='Example College' if slug=='cob' else 'MIT'
    inv=f'<button aria-label="Invite {name} to connect" onclick="d.hidden=false">Connect</button>'
    if slug in SENT: inv=f'<button aria-label="Pending, click to withdraw invitation sent to {name}">Pending</button>'
    elif slug=='dee': inv='<button aria-label="More actions" onclick="m.hidden=false">More</button><div id=m hidden>'+inv+'</div>'
    elif slug=='non': inv=''
    lim='<h2>You\'ve reached the weekly invitation limit</h2>' if slug=='lim' else ''
    em='<label>Email<input></label>' if slug=='eve' else ''
    ml='maxlength=20' if slug=='cap' else ''
    return f'''<main><h1>{name}</h1>{inv}<h2>About</h2><p>hi</p><h2>Experience</h2><p>Founder</p><p>{comp}</p><h2>Education</h2><p>{edu}</p></main>
<aside><button aria-label="Invite Wrong Person to connect" onclick="fetch('/sent?s=WRONG')">Connect</button></aside>
<div role=dialog id=d hidden>{lim}{em}<button onclick="n.hidden=false">Add a note</button><button>Send without a note</button>
<div id=n hidden><textarea id=t {ml}></textarea><button aria-label="Send invitation" onclick="fetch('/sent?s={slug}&n='+encodeURIComponent(t.value)).then(()=>d.hidden=true)">Send</button></div></div>'''
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a):pass
    def do_GET(s):
        u=urllib.parse.urlparse(s.path);q=urllib.parse.parse_qs(u.query);b=''
        if u.path=='/sent': SENT[q['s'][0]]=q.get('n',[''])[0]
        elif u.path.startswith('/in/warn'): s.send_response(302);s.send_header('Location','/checkpoint/challenge');s.end_headers();return
        elif u.path.startswith('/in/'): b=prof(u.path.split('/')[2])
        elif u.path=='/messaging/': b='<main><ul><li><h3>Ann Ames</h3><p>Sure, happy to chat</p></li><li><h3>Zed</h3><p>hey</p></li></ul></main>'
        s.send_response(200);s.send_header('Content-Type','text/html; charset=utf-8');s.end_headers();s.wfile.write(('<!doctype html>'+b).encode())
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),H);threading.Thread(target=srv.serve_forever,daemon=True).start()
F=["name","company","url","status","note","sent_on","updated_on","log"]
def run(who,args,status='queued',answer='send\n'):
    d=tempfile.mkdtemp();db=d+'/p.csv'
    with open(db,'w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,F);w.writeheader()
        for i,(sl,n) in enumerate(who): w.writerow(dict(name=n,company='Acme',url='https://www.linkedin.com/in/'+sl,status=status,note=['Why sensors? Undergrad, 20 min in January?','Your valve paper surprised me: what broke first? I am an undergrad.'][i%2],sent_on='',updated_on='',log=''))
    open(d+'/s.json','w').write(json.dumps({'contact_personally':['Example College'],'blocked_words':['Acme Secret']}))
    e=dict(os.environ,OUTREACH_SETTINGS=d+'/s.json',OUTREACH_DB=db,OUTREACH_SITE=f'http://127.0.0.1:{srv.server_port}',OUTREACH_BROWSER=d+'/b',OUTREACH_HEADLESS='1',PYTHONIOENCODING='utf-8')
    r=subprocess.run([sys.executable,O]+args,env=e,capture_output=True,text=True,encoding='utf-8',input=answer,timeout=100)
    return r.stdout+r.stderr,{x['name']:x['status'] for x in csv.DictReader(open(db,encoding='utf-8-sig'))}
A=lambda *n:['send',*n]
T={
'two':([('ann','Ann Ames'),('dee','Dee Dunn')],A('Ann Ames','Dee Dunn'),'2 of 2 sent',{'Ann Ames':'sent','Dee Dunn':'sent'}),
'school':([('cob','Cob Cole')],A('Cob Cole'),'went to Example College',{'Cob Cole':'personal'}),
'oldjob':([('old','Old Oak')],A('Old Oak'),"isn't the top entry",{'Old Oak':'held'}),
'email':([('eve','Eve East')],A('Eve East'),'email address first',{'Eve East':'held'}),
'limit':([('lim','Lim Lark')],A('Lim Lark'),'showing a warning',{'Lim Lark':'queued'}),
'cut':([('cap','Cap Case')],A('Cap Case'),'cut the note short',{'Cap Case':'queued'}),
'noconnect':([('non','Non Nash')],A('Non Nash'),'no Connect button',{'Non Nash':'held'}),
'checkpoint':([('warn','War Ner')],A('War Ner'),'sign in or verify',{'War Ner':'queued'}),
'inbox':([('ann','Ann Ames')],['inbox'],'Ann Ames [queued]: Sure',{'Ann Ames':'queued'}),
'profile':([('cob','Cob Cole')],['profile','Cob Cole'],'Example College is under Education',{'Cob Cole':'queued'}),
}
def one(k):
    w,a,want,st=T[k];o,s=run(w,a);return k,want in o and s==st,o,s
bad=0
with ThreadPoolExecutor(5) as x:
    for k,ok,o,s in x.map(one,T):
        print('PASS' if ok else 'FAIL',k); bad+=not ok
        if not ok: print(o[-900:],s)
o,s=run([('ann','Ann Ames')],A('Ann Ames'),'sent'); ok='Nothing was sent' in o; print('PASS' if ok else 'FAIL','already-sent refused'); bad+=not ok
o,s=run([('ann','Ann Ames')],A('Ann Ames'),answer='no\n'); ok='Nothing was sent' in o and s=={'Ann Ames':'queued'}; print('PASS' if ok else 'FAIL','unconfirmed refused'); bad+=not ok
o,s=run([],['import',os.path.join(os.path.dirname(O),'sample.csv')]); ok=s=={'Ada Example':'held','Ben Sample':'sent'}; print('PASS' if ok else 'FAIL','csv import'); bad+=not ok
ok=set(SENT)=={'ann','dee'} and SENT['ann'].startswith('Why sensors'); print('PASS' if ok else 'FAIL','only the right people got requests',SENT); bad+=not ok
sys.exit(bool(bad))

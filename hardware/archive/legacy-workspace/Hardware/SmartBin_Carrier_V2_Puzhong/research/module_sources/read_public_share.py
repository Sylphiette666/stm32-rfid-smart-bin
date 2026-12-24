"""Read the manufacturer's public Baidu share with its published extraction code."""
import urllib.request, urllib.parse, http.cookiejar, re, json, pathlib, sys
ROOT=pathlib.Path(__file__).parent
jar=http.cookiejar.CookieJar()
op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
op.addheaders=[('User-Agent','Mozilla/5.0'),('Referer','https://pan.baidu.com/s/1Pa8Ep1xmg6uoq17O6Nwyyw')]
op.open('https://pan.baidu.com/s/1Pa8Ep1xmg6uoq17O6Nwyyw?pwd=1234',timeout=20).read()
r=json.load(op.open('https://pan.baidu.com/share/verify?surl=Pa8Ep1xmg6uoq17O6Nwyyw',data=urllib.parse.urlencode({'pwd':'1234','vcode':'','vcode_str':''}).encode(),timeout=20))
if r.get('errno')!=0: raise RuntimeError('Public share verification failed: '+str(r.get('errno')))
page=op.open('https://pan.baidu.com/s/1Pa8Ep1xmg6uoq17O6Nwyyw',timeout=20).read().decode()
params={'uk':'908756252','shareid':'30455739482','order':'name','desc':'0','showempty':'0','web':'1','page':'1','num':'100','channel':'chunlei','clienttype':'0','app_id':'250528','dir':sys.argv[1] if len(sys.argv)>1 else '/sharelink908756252-110908516832729/普中-精灵开发板资料'}
r=json.load(op.open('https://pan.baidu.com/share/list?'+urllib.parse.urlencode(params),timeout=20))
print(json.dumps([{k:f.get(k) for k in ('server_filename','fs_id','path','size')} for f in r.get('list',[])],ensure_ascii=False,indent=2))
(ROOT/'official_share_listing_latest.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
if '--preview' in sys.argv:
 for f in r.get('list',[]):
  if '核心板' not in f['server_filename']: continue
  for k in ('docpreview','picdocpreview'):
   try:
    response=op.open(f[k],timeout=20); b=response.read(); print(k,response.status,response.info().get('Content-Type'),len(b)); (ROOT/('core_'+k+'.bin')).write_bytes(b)
    if k=='picdocpreview':
     info=json.loads(b)
     for mode in ('text','pic'):
      u=info[mode+'_url']+'&page=1'
      rr=op.open(u,timeout=20); content=rr.read(); print(mode,rr.info().get('Content-Type'),len(content),content[:300] if mode=='text' else '')
      (ROOT/('core_preview.'+('json' if mode=='text' else 'png'))).write_bytes(content)
   except Exception as e:print(k,e)

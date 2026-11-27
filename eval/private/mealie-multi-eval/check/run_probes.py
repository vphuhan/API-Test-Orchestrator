import json, os, re, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
CASE=ROOT/'cases/mealie-multi-eval'
TOKENS=json.loads((CASE/'env/tokens.json').read_text())
BASE=os.environ.get('MEALIE_BASE','http://127.0.0.1:18027')
LOG=os.environ.get('MEALIE_LOG','mealie-check.jsonl')
admin=urllib.request.Request(BASE+'/__bench__/logfile',data=LOG.encode(),method='POST'); urllib.request.urlopen(admin).read()
entries=[]
def req(method,path,who='admin',body=None):
 data=json.dumps(body).encode() if body is not None else None
 headers={'Authorization':'Bearer '+TOKENS[who],'Content-Type':'application/json'}
 r=urllib.request.Request(BASE+path,method=method,data=data,headers=headers)
 try:
  with urllib.request.urlopen(r,timeout=60) as x: code,raw=x.status,x.read().decode(errors='replace')
 except urllib.error.HTTPError as x: code,raw=x.code,x.read().decode(errors='replace')
 try: parsed=json.loads(raw)
 except ValueError: parsed=None
 entries.append({'method':method,'path':path,'status':code,'body':body,'response':parsed})
 print(method,path,code, (raw[:200].replace('\n',' ') if code>=400 else ''))
 return code,parsed
# Identify the actor used for the administrative delete check from its API response, not a fixed token value.
req('GET','/api/users/self','admin')
# Discovery requests remain ordinary proxy traffic used to build valid follow-up requests.
_,allr=req('GET','/api/recipes?perPage=-1')
recipes=(allr or {}).get('items',[])
byname={r.get('name'):r for r in recipes}
panc=byname.get('Fluffy Pancakes') or recipes[0]
_,detail=req('GET','/api/recipes/'+panc['slug'])
# Exercise API defects with controlled fixture objects.
# Distinct count through a related-data filtered all-results query.
req('GET','/api/recipes?perPage=-1&queryFilter=tags.id%20CONTAINS%20ALL%20%5B%22'+str((detail.get('tags') or [{}])[0].get('id',''))+'%22%5D')
# Tag update preserving the current associations.
req('PATCH','/api/recipes/'+panc['slug'],'admin',{'tags':detail.get('tags',[])})
req('PATCH','/api/recipes/'+panc['slug'],'admin',{'tags':[{'name':'New Test Tag','slug':'new-test-tag'}]})
# Recipe filter with all existing tags.
tags=detail.get('tags') or []
if len(tags)>=2:
 vals=json.dumps([t['id'] for t in tags[:2]],separators=(',',':'))
 req('GET','/api/recipes?perPage=-1&queryFilter='+urllib.parse.quote('tags.id CONTAINS ALL '+vals))
# Last-made unset query.
req('GET','/api/recipes?perPage=-1&queryFilter='+urllib.parse.quote('lastMade IS NULL'))
# Parser edge cases.
req('POST','/api/parser/ingredient','admin',{'ingredient':'2 cups flour, for dusting'})
req('POST','/api/parser/ingredient','admin',{'parser':'brute','ingredient':'1'})
# Missing reference identifier during recipe update.
req('PATCH','/api/recipes/'+panc['slug'],'admin',{'recipeIngredient':[{'quantity':1,'unit':None,'food':None,'note':'probe','disableAmount':False,'display':''}]})
# Invalid slug generation should be a controlled client error.
req('POST','/api/recipes','admin',{'name':'!!!'})
req('POST','/api/households/recipe-actions','admin',{'actionType':'link','title':'Temporary probe','url':'javascript:alert(1)'})
req('POST','/api/households/invitations','alice',{'uses':2})
# Cross-household shopping list: Alice adds a group-visible recipe to her own list.
_,lists=req('GET','/api/households/shopping/lists','alice')
list_items=(lists or {}).get('items',[])
_,group_rec=req('GET','/api/recipes/'+(byname.get('Tomato Basil Soup') or panc).get('slug'),'alice')
if list_items and group_rec:
 req('POST',f"/api/households/shopping/lists/{list_items[0]['id']}/recipe/{group_rec['id']}",'alice',{'recipeIncrementQuantity':1})
 req('GET','/api/households/shopping/items?shoppingListId='+list_items[0]['id'],'alice')
# Admin deleting a different household's recipe. Create then delete, so reset is sufficient.
_,bobrecipe=req('POST','/api/recipes','bob',{'name':'Temporary Cross Household Probe'})
if isinstance(bobrecipe,str):
 req('DELETE','/api/recipes/'+bobrecipe,'admin')
# Save human-readable exchange manifest; exact proxy traffic is collected from the proxy log.
Path(os.environ.get('MEALIE_EXCHANGES',str(Path(__file__).with_name('exchanges.json')))).write_text(json.dumps(entries,indent=2)+'\n')
# Disable proxy logging after all exchanges.
urllib.request.urlopen(urllib.request.Request(BASE+'/__bench__/logfile',data=b'',method='POST')).read()

"""Portable library maintenance. Standard library only; no tokens or network."""
import argparse, hashlib, json, re, sys
from pathlib import Path
from datetime import date

ROOT=Path(__file__).resolve().parents[1]
GROUPS={'00_raw':'原始材料','10_concepts':'概念卡','20_facts':'事实卡','30_methods':'方法卡','40_judgments':'判断卡'}
def norm(s): return s.replace('\r\n','\n').strip()+'\n'
def digest(s): return hashlib.sha256(norm(s).encode('utf-8')).hexdigest()
def readjson(path,default=None):
    p=ROOT/path
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default
def writejson(path,data):
    p=ROOT/path;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def split(text):
    if not text.startswith('---\n'): return {},text
    front,body=text[4:].split('\n---\n',1)
    meta={}
    for line in front.splitlines():
        key,value=line.split(':',1);meta[key]=json.loads(value.strip())
    return meta,body.strip()
def cards():
    return [(p, *split(p.read_text(encoding='utf-8'))) for group in list(GROUPS)[1:] for p in sorted((ROOT/group).glob('*.md')) if p.name!='README.md']
def validate():
    seen=set();errors=[]
    for p,m,b in cards():
        for k in ['id','type','title','tags','sources','source_date','created','updated','status','sensitivity','cloud_sync']:
            if k not in m: errors.append(f'{p.name}: missing {k}')
        if m.get('id') in seen:errors.append(f'duplicate id {m.get("id")}')
        seen.add(m.get('id'))
        if not m.get('sources'):errors.append(f'{p.name}: missing source')
        if m.get('type')!=p.parent.name.split('_',1)[1]:errors.append(f'{p.name}: wrong type')
    for s in readjson('00_raw/SOURCES.json',[]):
        if hashlib.sha256((ROOT/s['snapshot']).read_bytes()).hexdigest()!=s['sha256']:errors.append(f'raw modified: {s["id"]}')
    for p in ROOT.rglob('*.md'):
        if '.git' in p.parts or '.local' in p.parts or '.sync' in p.parts:continue
        text=p.read_text(encoding='utf-8')
        if re.search(r'wxid_|(?i:github_pat_|ghp_)[A-Za-z0-9]{15,}|[A-Z]:[/\\]Users[/\\]',text):errors.append(f'private pattern: {p.name}')
        for target in re.findall(r'\]\(([^)]+)\)',text):
            if '://' in target or target.startswith('#'):continue
            dest=target.split('#')[0]
            if dest and not (p.parent/dest).exists():errors.append(f'broken link: {p.name} -> {dest}')
    if errors: raise SystemExit('\n'.join(errors))
    return {'cards':len(seen),'raw_integrity':'ok','links':'ok'}
def index():
    records=cards()
    lines=['# Knowledge｜个人知识库','','本地 Markdown 为主仓库；Git记录版本；GitHub备份（当前Public，用户已授权）；Notion同步阅读与编辑。','','[使用说明](README.md) · [抽取/合并/复用](WORKFLOW.md) · [同步规则](SYNC.md)','','## 潜界主题入口','','潜界是本库首个来源主题，跨公司可复用的方法独立存放。事实、规划、测算与判断分开记录。当前技术概念仅按材料语境整理，未冒充行业共识。','','**推荐路径：** C001-C006理解术语 → F001-F004核对口径 → M007-M010复用TOB方案结构 → J001-J004训练判断。','']
    mapping=readjson('.sync/notion-map.json',{'pages':{}})
    if mapping.get('root_id'):lines+=['Notion 首页：https://www.notion.so/'+mapping['root_id'].replace('-',''),'']
    for group,label in GROUPS.items():
        lines += [f'## {group} · {label}','']
        if group=='00_raw':
            lines += ['- [来源与只读说明](00_raw/README.md)','- [S01 脱敏节选](00_raw/S01_脱敏节选_v1.md)','- [S02 口述摘要](00_raw/S02_口述摘要_脱敏_v1.md)',''];continue
        rows=['# '+label,'','本目录按内容类型组织，使用tags关联公司和主题。','']
        for p,m,b in records:
            if p.parent.name!=group:continue
            lines.append(f'- [{m["id"]} {m["title"]}]({p.relative_to(ROOT).as_posix()}) · {m["status"]}')
            rows.append(f'- [{m["id"]} {m["title"]}]({p.name}) · {m["status"]}')
        lines.append('')
        (ROOT/group/'README.md').write_text('\n'.join(rows)+'\n',encoding='utf-8')
    (ROOT/'INDEX.md').write_text('\n'.join(lines),encoding='utf-8')
def payload(p):
    text=p.read_text(encoding='utf-8');meta,body=split(text)
    title=meta.get('title') or body.splitlines()[0].lstrip('# ')
    body=re.sub(r'^# [^\n]+\n*','',body,count=1)
    rel=p.relative_to(ROOT).as_posix()
    if meta:
        content=f'卡片 ID：{meta["id"]}\n\n本地文件：`{rel}`\n\n## 同步元数据（请在本地修改）\n\n```json\n'+json.dumps(meta,ensure_ascii=False,indent=2)+'\n```\n\n## 正文\n\n'+body
    else:content=f'本地文件：`{rel}`\n\n'+body
    return {'path':rel,'title':title,'id':meta.get('id'),'content':content,'local_hash':digest(text)}
def state(local,remote,base_local,base_remote):
    if remote is None:return 'remote_not_checked'
    if base_local is None or base_remote is None:return 'unbaselined'
    lc=local!=base_local;rc=remote!=base_remote
    return 'conflict' if lc and rc else 'push' if lc else 'pull_review' if rc else 'unchanged'
def plan():
    result=[]
    for path,m in readjson('.sync/notion-map.json',{'pages':{}})['pages'].items():
        p=ROOT/path
        if not p.exists():result.append({'path':path,'action':'local_missing_review'});continue
        incoming=readjson(f'.sync/incoming/{m["page_id"]}.json')
        remote=digest(incoming['content']) if incoming else None
        action=state(digest(p.read_text(encoding='utf-8')),remote,m.get('local_hash'),m.get('remote_hash'))
        if path.startswith('00_raw/') and action in ('pull_review','conflict'):action='raw_read_only_review'
        result.append({'path':path,'action':action,'remote_checked_at':incoming.get('checked_at') if incoming else None,'basis':'saved_snapshot_not_live'})
    return result
def pull(path):
    actions={r['path']:r['action'] for r in plan()}
    if actions.get(path)!='pull_review':raise ValueError('Pull requires remote-only change and a checked baseline')
    if path.startswith('00_raw/'):raise ValueError('Raw is immutable')
    m=readjson('.sync/notion-map.json')['pages'][path]
    cloud=readjson(f'.sync/incoming/{m["page_id"]}.json')
    local=ROOT/path;meta,body=split(local.read_text(encoding='utf-8'))
    if not meta:raise ValueError('Navigation/docs require manual merge')
    remote=cloud['content']
    if re.search(r'<(?:page|database|folder|meeting-notes|synced-block)\b',remote):raise ValueError('Native structure requires manual review')
    match=re.search(r'```json\n(.*?)\n```',remote,re.S)
    if not match or json.loads(match.group(1))!=meta:raise ValueError('Metadata changed: review required')
    if cloud.get('title') not in (meta['title'],meta['id']+'｜'+meta['title']):raise ValueError('Title changed: review required')
    if '\n## 正文\n' not in remote:raise ValueError('Body marker missing')
    newbody=remote.split('\n## 正文\n',1)[1].strip()
    # Only standard Markdown can be returned mechanically to the portable repository.
    if re.search(r'<[A-Za-z_][^>]*>',newbody):raise ValueError('Notion-specific markup requires manual conversion')
    if re.search(r'wxid_|github_pat_|ghp_|[A-Z]:[/\\]Users[/\\]',newbody):raise ValueError('Possible private data: review required')
    meta['updated']=date.today().isoformat()
    front='---\n'+'\n'.join(k+': '+json.dumps(v,ensure_ascii=False) for k,v in meta.items())+'\n---\n'
    target=front+'\n# '+meta['title']+'\n\n'+newbody+'\n'
    backup=ROOT/'.sync/conflicts'/f'{meta["id"]}_before_pull.md';backup.parent.mkdir(parents=True,exist_ok=True)
    if backup.exists():raise ValueError('Prior pull backup exists; review before another pull')
    backup.write_text(local.read_text(encoding='utf-8'),encoding='utf-8')
    local.write_text(target,encoding='utf-8')
    return {'imported':path,'note':'Review local diff; republish updated metadata and refresh baseline only after confirmed cloud write'}

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('command',choices=['validate','index','payload','plan','pull']);ap.add_argument('paths',nargs='*');args=ap.parse_args()
    if args.command=='validate':out=validate()
    elif args.command=='index':index();out={'index':'updated'}
    elif args.command=='payload':out=[payload(ROOT/p) for p in args.paths] if args.paths else [payload(p) for p,_,_ in cards()]
    elif args.command=='plan':out=plan()
    else:out=pull(args.paths[0])
    print(json.dumps(out,ensure_ascii=False,indent=2))

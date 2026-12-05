# Copyright (C) 2026 LotteWS. GNU GPL v3; see LICENSE.
"""Immutable raw cloud backups with a separate, explicitly editable file tree."""
import re
import shutil
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from .backup import verify
from .common import ToolError,read_json,write_json,safe_file,sha,canonical


def safe_name(value):
    name=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',str(value)).strip(' .')[:100]
    if not name or name.upper().split('.')[0] in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:name='file_'+name
    return name


def create(root):
    root=Path(root).resolve();backup=verify(root)
    entries=[]
    for i,container in enumerate(backup['containers']):
        files=[]
        for j,atom in enumerate(container['atoms']):
            relative=f"editable/{i:04d}-{safe_name(container['container'].get('displayName') or container['container']['fileName'])}/{j:04d}-{safe_name(atom['name'])}"
            dest=safe_file(root,relative);dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('xb') as f:f.write(safe_file(root,atom['path']).read_bytes())
            files.append({'name':atom['name'],'path':relative})
        entries.append({'name':container['container']['fileName'],'files':files})
    workspace={'schema':1,'backup_sha256':sha((root/'backup.json').read_bytes()),'target':backup['target'],'containers':entries}
    write_json(root/'workspace.json',workspace,exclusive=True)
    return workspace


def load(root):
    root=Path(root).resolve();backup=verify(root)
    workspace=read_json(root/'workspace.json')
    if workspace.get('schema')!=1 or workspace.get('target')!=backup['target'] or workspace.get('backup_sha256')!=sha((root/'backup.json').read_bytes()):
        raise ToolError('Workspace does not match its original backup')
    original={c['container']['fileName']:c for c in backup['containers']}
    if len(workspace['containers'])!=len(original) or {c['name'] for c in workspace['containers']}!=set(original):raise ToolError('Workspace container set differs from backup')
    paths=set()
    for container in workspace['containers']:
        atoms={a['name']:a for a in original[container['name']]['atoms']}
        files=container['files']
        if len(files)!=len(atoms) or {f['name'] for f in files}!=set(atoms):raise ToolError('Workspace file set differs from backup')
        for f in files:
            if not f['path'].startswith('editable/') or f['path'] in paths:raise ToolError('Invalid or duplicate editable file path')
            p=safe_file(root,f['path']);paths.add(f['path'])
            if not p.is_file():raise ToolError('An editable file is missing: '+f['name'])
    return workspace,backup


def describe(root):
    workspace,backup=load(root);root=Path(root)
    original={c['container']['fileName']:c for c in backup['containers']}
    result=[]
    for container in workspace['containers']:
        c=original[container['name']];atoms={a['name']:a for a in c['atoms']};files=[]
        for f in container['files']:
            p=safe_file(root,f['path']);raw=p.read_bytes();a=atoms[f['name']]
            files.append({**f,'size':len(raw),'originalSize':a['size'],'changed':sha(raw)!=a['sha256']})
        result.append({'name':container['name'],'displayName':c['container'].get('displayName',container['name']),
                       'savedAt':c['container'].get('clientFileTime'),'files':files,'changed':sum(f['changed'] for f in files)})
    return result


def export_zip(root,destination):
    root=Path(root).resolve();load(root)
    b=verify(root);w=read_json(root/'workspace.json')
    members={'backup.json','workspace.json',*b['files'],*(f['path'] for c in w['containers'] for f in c['files'])}
    with ZipFile(destination,'x',ZIP_DEFLATED) as z:
        for name in sorted(members):z.write(safe_file(root,name),name)
    with ZipFile(destination) as z:
        if z.testzip():raise ToolError('Exported archive failed CRC validation')
        for name in members:
            if sha(z.read(name))!=sha(safe_file(root,name).read_bytes()):raise ToolError('Local files changed while exporting; export again')
    return Path(destination)


def copy_workspace(root,destination):
    root=Path(root).resolve();destination=Path(destination).resolve();b=verify(root)
    members={'backup.json',*b['files']}
    if (root/'workspace.json').exists():
        w,_=load(root);members.add('workspace.json');members.update(f['path'] for c in w['containers'] for f in c['files'])
    destination.mkdir(parents=True,exist_ok=False)
    for name in members:
        target=safe_file(destination,name);target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(safe_file(root,name),target)
    if not (destination/'workspace.json').exists():create(destination)
    load(destination)
    return destination


def import_zip(path,destination):
    destination=Path(destination).resolve();destination.mkdir(parents=True,exist_ok=False)
    with ZipFile(path) as z:
        members=z.infolist()
        if len(members)>200000 or sum(p.file_size for p in members)>16*1024**3:raise ToolError('Backup archive is too large')
        names=[p.filename for p in members]
        if len(names)!=len(set(names)):raise ToolError('Duplicate archive entries')
        for p in members:
            if '\\' in p.filename or ':' in p.filename or (p.external_attr>>16)&0o170000==0o120000:raise ToolError('Invalid archive member')
            safe_file(destination,p.filename)
        for p in members:
            if p.is_dir():continue
            target=safe_file(destination,p.filename);target.parent.mkdir(parents=True,exist_ok=True)
            with z.open(p) as source,target.open('xb') as out:shutil.copyfileobj(source,out)
    candidates=list(destination.rglob('backup.json'))
    if len(candidates)!=1:raise ToolError('Select a backup containing exactly one backup.json')
    root=candidates[0].parent
    if not (root/'workspace.json').exists():create(root)
    load(root)
    return root

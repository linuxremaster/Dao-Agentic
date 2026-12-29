#!/usr/bin/env python3
"""Optional reproducible reference-tokenizer provisioning; never invoked on chat."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request

ROOT=Path(__file__).resolve().parent
PINS={'o200k_base':'446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d',
      'cl100k_base':'223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7'}
VERSION='0.12.0'
MANIFEST='manifest.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def url(encoding):
    return 'https://openaipublic.blob.core.windows.net/encodings/'+encoding+'.tiktoken'


def cache_name(encoding):
    return hashlib.sha1(url(encoding).encode()).hexdigest()


def locations(root):
    return root/'evidence/tokenizer',root/'state/tokenizer-deps'


def validate(source):
    if not source.is_dir() or source.is_symlink():
        raise ValueError('tokenizer evidence directory missing or linked')
    manifest=source/MANIFEST
    data=json.loads(manifest.read_text(encoding='utf-8'))
    if (set(data)!={'schema','encoding','version','files'} or data['schema']!='tracer-tokenizer/v1'
            or data['version']!=VERSION or data['encoding'] not in PINS or not isinstance(data['files'],dict)):
        raise ValueError('invalid tokenizer manifest')
    encoding=data['encoding']; vocab='vocab/'+cache_name(encoding)
    if data['files'].get(vocab)!=PINS[encoding]:
        raise ValueError('vocabulary is not pinned')
    wheels=[]
    for name,sha in data['files'].items():
        p=source/name
        if not isinstance(name,str) or not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(source.resolve()) or digest(p)!=sha:
            raise ValueError('tokenizer artifact mismatch')
        if name==vocab: continue
        if len(Path(name).parts)!=2 or Path(name).parts[0]!='wheelhouse' or p.suffix!='.whl':
            raise ValueError('unexpected tokenizer artifact')
        wheels.append(p)
    if len([w for w in wheels if w.name.startswith('tiktoken-'+VERSION+'-')])!=1:
        raise ValueError('exact tokenizer wheel required')
    actual={p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file()}
    if actual != set(data['files'])|{MANIFEST}:
        raise ValueError('tokenizer evidence inventory differs')
    return data,sorted(wheels)


def prepare(source,wheelhouse,vocabulary,encoding):
    if encoding not in PINS or digest(vocabulary)!=PINS[encoding]:
        raise ValueError('vocabulary hash mismatch')
    (source/'wheelhouse').mkdir(parents=True)
    (source/'vocab').mkdir()
    for p in sorted(wheelhouse.glob('*.whl')):
        if p.is_symlink() or not p.is_file():raise ValueError('invalid wheel')
        shutil.copy2(p,source/'wheelhouse'/p.name)
    shutil.copy2(vocabulary,source/'vocab'/cache_name(encoding))
    inv={p.relative_to(source).as_posix():digest(p) for p in source.rglob('*') if p.is_file()}
    (source/MANIFEST).write_text(json.dumps({'schema':'tracer-tokenizer/v1','encoding':encoding,
                                             'version':VERSION,'files':inv},indent=2)+'\n',encoding='utf-8')
    validate(source)


def rebuild(root, source):
    data,wheels=validate(source)
    _,target=locations(root)
    if not target.parent.is_dir():raise ValueError('install Tracer before tokenizer setup')
    if target.exists():raise ValueError('managed dependency directory already exists; use a fresh installation or explicitly remove derived dependencies')
    with tempfile.TemporaryDirectory(dir=target.parent) as d:
        build=Path(d)/'deps'
        # Exact verified local wheels only; no resolver, network, or source builds.
        subprocess.run([sys.executable,'-m','pip','install','--disable-pip-version-check',
                        '--no-index','--no-deps','--no-compile','--target',str(build),
                        *map(str,wheels)],check=True,capture_output=True,text=True)
        env={**os.environ,'PYTHONPATH':str(build),'TIKTOKEN_CACHE_DIR':str(source/'vocab'),
             'PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1'}
        code=("import tiktoken; from importlib.metadata import version; "
              "assert version('tiktoken')=='0.12.0'; "
              "assert len(tiktoken.get_encoding("+repr(data['encoding'])+").encode_ordinary('Hello world'))==2")
        subprocess.run([sys.executable,'-B','-c',code],check=True,env=env,capture_output=True,text=True)
        (build/'tracer-tokenizer-manifest.sha256').write_text(digest(source/MANIFEST)+'\n')
        build.rename(target)
    return {'status':'TOKENIZER_READY','encoding':data['encoding'],'version':VERSION}


def setup(root, *, restore=False, wheelhouse=None, vocabulary=None, encoding='o200k_base'):
    root=Path(root).resolve(); source,target=locations(root)
    if restore:
        return rebuild(root,source)
    if source.exists() or target.exists():raise ValueError('existing tokenizer setup; do not overwrite evidence')
    if wheelhouse is None or vocabulary is None:raise ValueError('supply wheels and pinned vocabulary')
    if not source.parent.is_dir():raise ValueError('install Tracer before tokenizer setup')
    with tempfile.TemporaryDirectory(dir=source.parent) as d:
        stage=Path(d)/'tokenizer'
        prepare(stage,Path(wheelhouse),Path(vocabulary),encoding)
        result=rebuild(root,stage)
        # Source publication comes after successful local installation.
        try: stage.rename(source)
        except BaseException:
            shutil.rmtree(target)
            raise
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--restore',action='store_true')
    p.add_argument('--wheelhouse',type=Path)
    p.add_argument('--vocabulary',type=Path)
    p.add_argument('--encoding',choices=sorted(PINS),default='o200k_base')
    p.add_argument('--download',action='store_true',help='explicitly fetch public wheels/vocabulary; ordinary capture never fetches')
    a=p.parse_args()
    try:
        os.umask(0o077)
        if a.download:
            if a.restore or a.wheelhouse or a.vocabulary:raise ValueError('choose exactly one setup mode')
            with tempfile.TemporaryDirectory() as d:
                folder=Path(d)/'wheelhouse';folder.mkdir()
                subprocess.run([sys.executable,'-m','pip','download','--disable-pip-version-check',
                                '--only-binary=:all:','--dest',str(folder),'tiktoken=='+VERSION],check=True,stdout=sys.stderr)
                vocab=Path(d)/'vocabulary'
                with urllib.request.urlopen(url(a.encoding),timeout=30) as r: vocab.write_bytes(r.read())
                result=setup(ROOT,wheelhouse=folder,vocabulary=vocab,encoding=a.encoding)
        else:
            result=setup(ROOT,restore=a.restore,wheelhouse=a.wheelhouse,vocabulary=a.vocabulary,encoding=a.encoding)
        print(json.dumps(result))
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
        p.exit(1,'Tokenizer setup unavailable: '+type(e).__name__+'\n')


if __name__=='__main__':main()

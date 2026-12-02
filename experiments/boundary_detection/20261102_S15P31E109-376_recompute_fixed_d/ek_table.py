import csv, json, sys, urllib.request, pathlib
D = pathlib.Path(sys.argv[1]); out = pathlib.Path(sys.argv[2])
URL_55='https://data.bris.ac.uk/datasets/3h91syskeag572hl6tvuovwv4d'; URL_100='https://data.bris.ac.uk/datasets/2g1n6qdydwa9u22shpxqzp0t8m'
split55={r['video_id']:r['split'] for r in csv.DictReader((D/'epic_55_splits.csv').open())}
md5={r['file_remote_path']:r['md5'] for r in csv.DictReader((D/'md5.csv').open())}
info={r['video_id']:r for r in csv.DictReader((D/'EPIC_100_video_info.csv').open())}
full=sys.argv[3].split(','); clips=sys.argv[4].split(',')
rows=[]
for kind,ids in (('full',full),('clip',clips)):
    for cid in ids:
        vid=cid.split('_s')[0] if kind=='clip' else cid
        p=vid.split('_')[0]
        if len(vid.split('_')[1])==3: remote=f'{p}/videos/{vid}.MP4'; url=f'{URL_100}/{remote}'
        else: remote=f'videos/{split55[vid]}/{p}/{vid}.MP4'; url=f'{URL_55}/{remote}'
        req=urllib.request.Request(url,headers={'Range':'bytes=0-0'})
        with urllib.request.urlopen(req,timeout=60) as r: size=int(r.headers['Content-Range'].split('/')[1])
        rows.append(dict(kind=kind,id=cid,video_id=vid,url=url,bytes=size,md5=md5.get(remote),duration=float(info[vid]['duration']),fps=float(info[vid]['fps'])))
        print(kind,cid,round(size/1e9,2),'GB',info[vid]['duration'],flush=True)
out.write_text(json.dumps(rows,indent=1))
print('full GB',round(sum(r['bytes'] for r in rows if r['kind']=='full')/1e9,1),'clip-src GB',round(sum(r['bytes'] for r in rows if r['kind']=='clip')/1e9,1))

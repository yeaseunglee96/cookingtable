'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {fileURLToPath, pathToFileURL} = require('node:url');
const root = path.resolve(__dirname, '../..');
const mappings = JSON.parse(fs.readFileSync(path.join(root, 'tools/dataset/legacy_paths.json'), 'utf8'));
const assetIndex = path.join(root, 'research/asset_index.json');
const metadata = fs.existsSync(assetIndex) ? JSON.parse(fs.readFileSync(assetIndex, 'utf8')) : {};
const normalize = value => value.replace(/\\/g, '/').replace(/\/$/, '');
const prefixes = [root, metadata.original_repository, metadata.original_workspace].filter(Boolean).map(normalize).sort((a,b)=>b.length-a.length);
const entries = Object.entries(mappings).sort((a,b)=>b[0].length-a[0].length);
function resolvePath(value) {
 let raw = value, uri = false;
 if (raw.startsWith('file:')) {try {raw=fileURLToPath(raw);uri=true;}catch{return value;}}
 const normalized = normalize(raw);
 let relative = normalized, absolute = false;
 for (const prefix of prefixes) if(normalized===prefix||normalized.startsWith(prefix+'/')) {relative=normalized.slice(prefix.length).replace(/^\//,'');absolute=true;break;}
 if(relative.startsWith('S15P31E109/'))relative=relative.slice('S15P31E109/'.length);
 for(const [old,newPath] of entries)if(relative===old||relative.startsWith(old+'/')) {
   const target=path.join(root,newPath+relative.slice(old.length));return uri?pathToFileURL(target).href:target;
 }
 if(absolute){const target=path.join(root,relative);return uri?pathToFileURL(target).href:target;}
 return value;
}
function rebase(value) {
 if(Array.isArray(value))return value.map(rebase);
 if(value&&typeof value==='object')return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,rebase(v)]));
 return typeof value==='string'?resolvePath(value):value;
}
module.exports={resolvePath,rebase,root};

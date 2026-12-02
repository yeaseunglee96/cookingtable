const fs=require('fs'),crypto=require('crypto');
const map=JSON.parse(fs.readFileSync('/w-99f0/android/app/build/intermediates/sourcemaps/react/release/index.android.bundle.packager.map','utf8'));
const names=['src/lib/recruitmentMode.ts','src/app/(tabs)/settings.tsx','src/app/card.tsx','src/app/analyze.tsx','src/lib/appsvc.ts','src/lib/delivery.ts','src/lib/upload.ts','src/components/RewardApply.tsx','src/lib/rewardParticipation.ts','src/lib/evaluationGuard.ts','src/app/email-action.tsx'];
const entries=[];
for(const name of names){let found=[];for(const section of map.sections||[]){const m=section.map;for(let i=0;i<(m.sources||[]).length;i++)if(m.sources[i].endsWith('/'+name)){const bytes=Buffer.from(m.sourcesContent[i]||'');found.push(crypto.createHash('sha256').update(bytes).digest('hex'));}}const actual=crypto.createHash('sha256').update(fs.readFileSync('/w-99f0/'+name)).digest('hex');entries.push({path:name,source_sha256:actual,map_hashes:found,match:found.length>0&&found.every(x=>x===actual)});}
console.log(JSON.stringify({entries},null,2));if(entries.some(x=>!x.match))process.exitCode=1;

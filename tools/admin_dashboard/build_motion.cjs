'use strict';
// 공통 런타임으로 생성합니다. 생성 파일을 직접 고치지 마세요.
const fs=require('node:fs'),path=require('node:path');
const motion=require('../reports/md_report/motion.js');
fs.writeFileSync(path.join(__dirname,'motion.generated.js'),'/* 공통 motion.js에서 생성. build_motion.cjs로 갱신하세요. */\n'+motion.runtime);
fs.writeFileSync(path.join(__dirname,'motion.generated.css'),'/* 공통 motion.js에서 생성. build_motion.cjs로 갱신하세요. */\n'+motion.css);
console.log('공통 움직임 런타임을 대시보드 자산으로 생성했습니다.');

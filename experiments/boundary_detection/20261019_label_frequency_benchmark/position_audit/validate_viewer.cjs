// Execute generated viewer logic against a minimal DOM, without browser access.
const fs=require('fs');
const vm=require('vm');
const path=require('path');
const out=path.join(__dirname,'output');
const html=fs.readFileSync(path.join(out,'viewer.html'),'utf8');
const script=html.match(/<script>([\s\S]*)<\/script>/)[1];
const elements={};
for(const id of ['video','budget','start','end','full','info','chart','table']){
  elements[id]={value:id==='budget'?'6':id==='start'?'0':'',innerHTML:'',textContent:'',options:[],
    append(option){this.options.push(option);if(!this.value)this.value=option.value;}};
}
const document={getElementById:id=>elements[id],createElement:()=>({value:'',textContent:''})};
const context=vm.createContext({document});
vm.runInContext(script,context);
let checks=0;
for(const option of elements.video.options){
  elements.video.value=option.value;
  elements.video.onchange();
  for(const budget of ['1','3','6','12']){
    elements.budget.value=budget;
    elements.budget.onchange();
    const chart=elements.chart.innerHTML;
    if(!chart.startsWith('<svg')||chart.includes('NaN')||!elements.table.innerHTML.includes('hsv_full'))throw Error(option.value+':'+budget);
    checks++;
  }
  elements.start.value='10';elements.end.value='20';elements.end.onchange();
  if(!elements.info.textContent.includes('10.0–20.0'))throw Error('zoom failed');
  checks++;
}
const result={status:'passed',videos:elements.video.options.length,render_and_zoom_checks:checks,
  method:'generated JS executed in Node VM with minimal DOM; browser visual rendering not tested by this script'};
fs.writeFileSync(path.join(out,'viewer_validation.json'),JSON.stringify(result,null,2));
console.log(JSON.stringify(result));

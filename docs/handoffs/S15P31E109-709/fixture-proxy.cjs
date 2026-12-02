const http=require('http'),fs=require('fs'),path=require('path');
const root=path.resolve(__dirname,'../../../apps/participant-guide-preview'), log=[]; let current='a';
http.createServer((req,res)=>{
  if(req.url==='/fixture-log'){res.writeHead(200,{'content-type':'application/json'});return res.end(JSON.stringify(log));}
  if(req.url==='/fixture/account-a' || req.url==='/fixture/account-b'){current=req.url.endsWith('-b')?'b':'a';res.writeHead(200,{'content-type':'text/plain; charset=utf-8'});return res.end(`합성 계정 ${current} 선택`);}
  if(req.url==='/api/auth/token/refresh'){res.writeHead(200,{'content-type':'application/json'});return res.end(JSON.stringify({access_token:'synthetic-'+current,expires_in:3600}));}
  if(req.url.startsWith('/api/app/v1/')){
    const owner=req.headers.authorization==='Bearer synthetic-b'?'participation-fixture-b':'participation-fixture';
    const headers={...req.headers,host:'127.0.0.1:19312','x-owner-id':owner};
    const proxy=http.request({hostname:'127.0.0.1',port:19312,path:req.url,method:req.method,headers},up=>{log.push({method:req.method,path:req.url,status:up.statusCode});res.writeHead(up.statusCode,up.headers);up.pipe(res);});
    proxy.on('error',()=>{res.writeHead(502);res.end();});return req.pipe(proxy);
  }
  if(req.url.startsWith('/api/')){res.writeHead(503);return res.end();}
  let file; try {file=path.resolve(root,'.'+decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname));} catch {res.writeHead(400);return res.end();}
  if(!file.startsWith(root+path.sep)){res.writeHead(404);return res.end();}
  const types={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.svg':'image/svg+xml','.ttf':'font/ttf','.jpg':'image/jpeg','.png':'image/png'};
  fs.readFile(file,(err,data)=>{if(err){res.writeHead(404);return res.end();}res.writeHead(200,{'content-type':types[path.extname(file)]||'application/octet-stream'});res.end(data);});
}).listen(19311,'127.0.0.1',()=>console.log('PARTICIPATION_PROXY_READY'));

const http = require('http');
const log = [];
const jwt = ['e30', Buffer.from(JSON.stringify({iss:'fixture-issuer',sub:'consent-fixture'})).toString('base64url'),'sig'].join('.');
const cfg = JSON.stringify({enabled:true,base:'http://localhost:18974/api/app/v1',ownerId:'',nickname:'합성 시험',registered:true,accountBinding:JSON.stringify(['fixture-issuer','consent-fixture'])});
http.createServer((req,res)=>{
  if(req.url==='/fixture'){res.writeHead(200,{'content-type':'text/html; charset=utf-8'});return res.end(`<script>localStorage.setItem('recipick-onboarded','1');localStorage.setItem('recipick-web-login','1');localStorage.setItem('cooking-app-service',${JSON.stringify(cfg)});location.href='/settings';</script>`)}
  if(req.url==='/fixture-log'){res.writeHead(200,{'content-type':'application/json'});return res.end(JSON.stringify(log))}
  if(req.url==='/api/auth/token/refresh'){res.writeHead(200,{'content-type':'application/json'});return res.end(JSON.stringify({access_token:jwt,expires_in:3600}))}
  if(req.url.startsWith('/api/app/v1/rewards/paper-test-policy')){log.push({method:req.method,path:req.url,fixture:true,status:200});res.writeHead(200,{'content-type':'application/json'});return res.end(JSON.stringify({active:true,campaign_id:'paper-fixture',consent_evidence_basis:'paper_recruitment',effective_consents:true,individual_confirmation:'unknown',training_export:false,retention:'indefinite',ends_at:'2099-01-01T00:00:00Z'}))}
  if(req.url.startsWith('/api/')&&!req.url.startsWith('/api/app/v1/')){log.push({method:req.method,path:req.url,status:503});res.writeHead(503);return res.end()}
  const api=req.url.startsWith('/api/app/v1/');const headers={...req.headers,host:api?'127.0.0.1:18975':'localhost:19076'};if(api)headers['x-owner-id']='review-fixture';
  const p=http.request({hostname:api?'127.0.0.1':'localhost',port:api?18975:19076,path:req.url,method:req.method,headers},r=>{if(api)log.push({method:req.method,path:req.url,status:r.statusCode});res.writeHead(r.statusCode,r.headers);r.pipe(res)});p.on('error',()=>{res.writeHead(502);res.end()});req.pipe(p);
}).listen(18974,'127.0.0.1',()=>console.log('PAPER_FIXTURE_PROXY_READY'));
